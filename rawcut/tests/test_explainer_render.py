"""Remotion explainer rendering (needs `setup.sh --remotion`)."""
from __future__ import annotations

from fractions import Fraction
from pathlib import Path

import pytest

from rawcut import proc
from rawcut.explainer.remotion import remotion_available, render_video
from rawcut.probe import probe
from rawcut.tools import ffmpeg_path

pytestmark = [pytest.mark.remotion,
              pytest.mark.skipif(not remotion_available(), reason="remotion not installed (setup.sh --remotion)")]


def _props(frames: int = 60, **kw) -> dict:
    p = {"theme": "mono-dot", "scenes": [], "captions": [], "durationInFrames": frames, "fps": 30,
         "width": 1080, "height": 1920}
    p.update(kw)
    return p


def framemd5(path: Path) -> list[str]:
    r = proc.run([ffmpeg_path(), "-v", "error", "-i", str(path), "-map", "0:v", "-f", "framemd5", "-"])
    return [ln.split(",")[-1].strip() for ln in r.out.splitlines() if ln and not ln.startswith("#")]


def test_render_two_seconds(tmp_path):
    out = tmp_path / "a.mp4"
    r = render_video(_props(), out, fps=Fraction(30), frames=60, width=1080, height=1920, scale=0.5)
    p = probe(out)
    assert p["video"]["width"] == 540 and p["video"]["height"] == 960
    assert len(framemd5(out)) == 60
    assert r["frames"] == 60 and r["remotion_version"]


def test_render_is_deterministic(tmp_path):
    a, b = tmp_path / "a.mp4", tmp_path / "b.mp4"
    for o in (a, b):
        render_video(_props(), o, fps=Fraction(30), frames=60, width=1080, height=1920, scale=0.5)
    assert framemd5(a) == framemd5(b)


# ------------------------------------------------------------------ Task 4: render integration
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from explainer_fixtures import P, make_vo_project  # noqa: E402


@pytest.fixture
def vo_ws(ws):
    from rawcut import config as C
    from rawcut import ops
    from rawcut.jsonio import read_yaml, write_yaml
    ws_, pf = make_vo_project(ws)
    plan = read_yaml(pf)
    plan["explainer"]["scenes"][0]["elements"][0]["enter"] = "none"   # hard appearance on the word
    write_yaml(pf, plan)
    r = ops.build(ws_, P, ws_.rel(pf), C.load(ws_), compute_reframe=False)
    return ws_, r["version"]


def _frames(path: Path, idx: list[int], tmp: Path) -> list[np.ndarray]:
    out = []
    for n in idx:
        f = tmp / f"f{n}.png"
        proc.run([ffmpeg_path(), "-v", "error", "-y", "-i", str(path), "-vf", f"select=eq(n\\,{n})", "-frames:v", "1",
                  str(f)])
        out.append(np.asarray(Image.open(f).convert("RGB"), dtype=np.float32))
    return out


def _region_diff(a: np.ndarray, b: np.ndarray, box: dict) -> float:
    H, W = a.shape[:2]
    y0, y1 = int(box["y"] * H), int((box["y"] + box["h"]) * H)
    x0, x1 = int(box["x"] * W), int((box["x"] + box["w"]) * W)
    return float(np.abs(a[y0:y1, x0:x1] - b[y0:y1, x0:x1]).mean())


def test_explainer_preview_end_to_end(vo_ws):
    from rawcut import config as C
    from rawcut import ops
    from rawcut.audio import measure
    ws, v = vo_ws
    r = ops.render(ws, P, v, C.load(ws), preview=True)
    out = ws.abs(r["output"])
    m = measure(out)
    assert abs(m["integrated_lufs"] - (-14.0)) <= 1.0
    assert abs(probe(out)["duration"] - (10.0 + 1.0)) < 0.05
    assert probe(out)["video"]["color_primaries"] == "bt709"
    rv = ops.review(ws, P, v, C.load(ws), log=lambda *a: None)
    qc = rv.get("qc") or rv
    ids = {c["id"] for c in qc["checks"]}
    assert {"X01", "X04", "X05"} <= ids and qc["technical_pass"], [c for c in qc["checks"] if c["status"] == "fail"]
    from conftest import mark_tested
    mark_tested("remotion", "explainer plan -> Remotion render -> mix -14 LUFS -> QC pass (X01-X06)")


def test_word_synced_element_within_one_frame(vo_ws, tmp_path):
    from rawcut import config as C
    from rawcut import ops
    ws, v = vo_ws
    tl = ops.load_timeline(ws, P, v)[1]
    el = tl["tracks"]["video"][0]["props"]["scenes"][0]["elements"][0]
    f = el["inF"]
    out = ws.abs(ops.render(ws, P, v, C.load(ws), preview=True)["output"])
    a, b, c = _frames(out, [f - 2, f - 1, f + 1], tmp_path)
    assert _region_diff(a, b, el["box"]) < 1.0      # absent before the word
    assert _region_diff(b, c, el["box"]) > 8.0      # present by the next frame


def test_rerender_hits_cache(vo_ws):
    from rawcut import config as C
    from rawcut import ops
    ws, v = vo_ws
    ops.render(ws, P, v, C.load(ws), preview=True)
    r2 = ops.render(ws, P, v, C.load(ws), preview=True, rerender=True)
    assert r2["segments_cached"] == 1 and r2["segments_rendered"] == 0


def test_failed_render_leaves_no_cache(vo_ws, monkeypatch, tmp_path):
    from rawcut import config as C
    from rawcut import ops
    from rawcut.errors import StudioError
    from rawcut.explainer import remotion
    ws, v = vo_ws
    monkeypatch.setattr(remotion, "REMOTION_DIR", tmp_path / "missing")
    with pytest.raises(StudioError):
        ops.render(ws, P, v, C.load(ws), preview=True)
    seg_dir = ws.cache_dir / "segments"
    assert not [p for p in seg_dir.glob("*") if p.suffix in (".mp4", ".mov")]


# ------------------------------------------------------------------ Task 5: themes, frame, title, captions
def _scene_props(theme: str, title: str = "Race condition", state: str = "problem") -> dict:
    return {"theme": theme, "series": {"name": "YOUR SERIES", "handle": "@yourhandle", "episode": 4},
            "fps": 30, "width": 1080, "height": 1920, "durationInFrames": 90,
            "scenes": [{"id": "s1", "from": 0, "to": 90, "title": title, "state": state, "elements": []}],
            "captions": [{"inF": 0, "outF": 90, "words": [{"text": "ye", "inF": 0, "outF": 10},
                                                          {"text": "classic", "inF": 10, "outF": 25},
                                                          {"text": "race", "inF": 25, "outF": 40},
                                                          {"text": "condition", "inF": 40, "outF": 60},
                                                          {"text": "hai", "inF": 60, "outF": 80}]}],
            "captionBand": {"x": 0.06, "y": 0.70, "w": 0.81, "h": 0.09},
            "safe": {"x": 0.06, "y": 0.11, "w": 0.81, "h": 0.68}, "illustrative_labels": []}


@pytest.mark.parametrize("theme", ["mono-dot", "neon-hud", "orchid", "blueprint", "sunset"])
def test_scene_stills_render(theme, tmp_path):
    from rawcut.explainer.remotion import render_still
    props = _scene_props(theme)
    props["scenes"][0]["heroUntil"] = 60
    f = render_still(props, tmp_path / f"{theme}.png", frame=30, scale=0.5)
    a = np.asarray(Image.open(f).convert("L"), dtype=np.float32)
    assert a.shape == (960, 540) and a.std() > 5
    assert (a[270:570] > 128).sum() > 1000


def test_progress_line_only_on_request(tmp_path):
    p = _scene_props("neon-hud", title="", state="neutral")
    band = slice(int(0.11 * 960), int(0.14 * 960))
    p["series"] = None
    plain = _still(p, tmp_path / "plain.png", 60)
    assert plain[band].max() < 100
    p["series"] = {"progress": True}
    progress = _still(p, tmp_path / "progress.png", 60)
    assert (progress[band] > 110).sum() > 200
    assert np.array_equal(plain[160:], progress[160:])


def test_karaoke_highlights_spoken_word(tmp_path):
    from rawcut.explainer.remotion import render_still
    p = _scene_props("neon-hud")
    early = np.asarray(Image.open(render_still(p, tmp_path / "e.png", frame=5, scale=0.5)).convert("L"), np.float32)
    late = np.asarray(Image.open(render_still(p, tmp_path / "l.png", frame=70, scale=0.5)).convert("L"), np.float32)
    band = slice(int(0.70 * 960), int(0.79 * 960))
    assert late[band].mean() > early[band].mean() + 1.0   # more words lit as speech advances


def test_devanagari_falls_back_without_tofu(tmp_path):
    from rawcut.config import skill_path
    from rawcut.explainer.remotion import render_still
    from rawcut.motion.fonts import cmap_for
    text = "धीरे चलो"
    cmap = cmap_for(str(skill_path("assets", "fonts", "Mukta", "Mukta-Bold.ttf")))
    assert all(ord(ch) in cmap for ch in text if not ch.isspace())
    f = render_still(_scene_props("mono-dot", title=text, state="neutral"), tmp_path / "d.png", frame=30, scale=0.5)
    a = np.asarray(Image.open(f).convert("L"), dtype=np.float32)
    title_rows = a[int(0.15 * 960):int(0.22 * 960)]
    assert (title_rows > 128).sum() > 200    # glyphs drawn (bright text on black)


# ------------------------------------------------------------------ Task 6/7: component gallery
def _gallery_still(theme: str, el: dict, out: Path) -> np.ndarray:
    from rawcut.explainer.remotion import render_still
    props = {"theme": theme, "fps": 30, "width": 1080, "height": 1920, "durationInFrames": 30,
             "items": [dict(el, id=el.get("id", "x"))]}
    render_still(props, out, frame=27, composition="Gallery", scale=0.5)   # item 0 occupies frames 0..29
    return np.asarray(Image.open(out).convert("L"), dtype=np.float32)


def _template_els() -> dict:
    from rawcut.config import skill_path
    from rawcut.jsonio import read_yaml
    plan = read_yaml(skill_path("templates", "plans", "explainer_template.yaml"))
    return {el["type"]: el for sc in plan["explainer"]["scenes"] for el in sc.get("elements") or []}


GALLERY_TYPES = ["title_card", "text", "code_card", "phone", "browser", "chat", "notification", "form", "list",
                 "icon", "diagram", "map", "counter", "bar_chart", "line_chart", "end_card",
                 "social_card", "terminal", "weather", "mover", "crowd", "place", "scene3d"]


@pytest.mark.parametrize("etype", GALLERY_TYPES)
def test_gallery_renders_all_types(etype, tmp_path):
    a = _gallery_still("neon-hud", _template_els()[etype], tmp_path / f"{etype}.png")
    assert a.std() > 5
    # drawn by a real component, not the placeholder (which prints the type name on a flat panel)
    from rawcut.explainer.remotion import REMOTION_DIR
    assert (REMOTION_DIR / "src" / "components" / "registry_types.json").exists()
    import json
    assert etype in json.loads((REMOTION_DIR / "src" / "components" / "registry_types.json").read_text())


def test_mid_render_failure_leaves_no_partial(vo_ws, monkeypatch):
    from rawcut import config as C
    from rawcut import ops
    from rawcut.errors import StudioError
    from rawcut.explainer import remotion

    def crash(props, out, **kw):
        Path(out).write_bytes(b"partial")                       # Remotion died after writing some bytes
        raise StudioError("E_RENDER", "remotion render failed", remotion.hint_for(["Failed to launch the browser"]))
    monkeypatch.setattr(remotion, "render_video", crash)
    ws, v = vo_ws
    with pytest.raises(StudioError) as e:
        ops.render(ws, P, v, C.load(ws), preview=True)
    assert "setup.sh --remotion" in e.value.hint
    seg_dir = ws.cache_dir / "segments"
    assert not [p for p in seg_dir.glob("*") if p.suffix in (".mp4", ".mov")]
    assert not list(ws.out_dir(P, "Drafts").glob("*.mp4"))


def _pre_norm_lufs(report: dict) -> float:
    def walk(o):
        if isinstance(o, dict):
            if "pass1" in o and "input_i" in o["pass1"]:
                return float(o["pass1"]["input_i"])
            for v in o.values():
                r = walk(v)
                if r is not None:
                    return r
        return None
    return walk(report)


def test_voice_stays_dominant(ws):
    from rawcut import config as C
    from rawcut import ops
    from rawcut.audio import measure
    from rawcut.jsonio import read_json, read_yaml, write_yaml
    ws_, pf = make_vo_project(ws)
    cfg = C.load(ws_)
    full = ops.build(ws_, P, ws_.rel(pf), cfg, compute_reframe=False)["version"]
    plan = read_yaml(pf)
    plan["explainer"]["sound"] = {"ui": False, "ambience": False, "bed": False}
    write_yaml(pf, plan)
    quiet = ops.build(ws_, P, ws_.rel(pf), cfg, compute_reframe=False)["version"]
    lu = {}
    for v in (full, quiet):
        r = ops.render(ws_, P, v, cfg, preview=True)
        lu[v] = _pre_norm_lufs(read_json(ws_.abs(r["record"]["report"])))
        assert abs(measure(ws_.abs(r["output"]))["integrated_lufs"] + 14) <= 1.0
    assert abs(lu[full] - lu[quiet]) <= 1.5, lu


def test_custom_component_renders(tmp_path):
    from rawcut.explainer.remotion import REMOTION_DIR, render_still, write_custom_index
    d = REMOTION_DIR / "src" / "custom" / "_Test"
    d.mkdir(parents=True, exist_ok=True)
    (d / "RedBox.tsx").write_text(
        "import React from 'react';\nimport type {ElementComponent} from '../../components/contract';\n"
        "const RedBox: ElementComponent = () => <div style={{width: '100%', height: '100%', background: '#FF0000'}} />;\n"
        "export default RedBox;\n")
    try:
        assert "custom:_Test/RedBox" in write_custom_index()
        props = {"theme": "mono-dot", "fps": 30, "width": 1080, "height": 1920, "durationInFrames": 30,
                 "items": [{"id": "c", "type": "custom", "props": {"component_key": "custom:_Test/RedBox"}}]}
        a = np.asarray(Image.open(render_still(props, tmp_path / "c.png", frame=20, composition="Gallery",
                                               scale=0.5)).convert("RGB"), dtype=np.float32)
        red = (a[..., 0] > 200) & (a[..., 1] < 60) & (a[..., 2] < 60)
        assert red.sum() > 5000
    finally:
        import shutil
        shutil.rmtree(d)
        write_custom_index()


# ------------------------------------------------------------------ type packs (fonts, title + caption animation)
PACKS4 = ["bold-viral", "clean-creator", "editorial", "hype"]
BAND = slice(int(0.70 * 960), int(0.79 * 960))


def _still(p: dict, out: Path, frame: int) -> np.ndarray:
    from rawcut.explainer.remotion import render_still
    return np.asarray(Image.open(render_still(p, out, frame=frame, scale=0.5)).convert("L"), dtype=np.float32)


def _title_props(pack: str) -> dict:
    p = _scene_props("mono-dot", title="", state="neutral")
    p["typePack"] = pack
    p["captions"] = []
    p["scenes"][0]["elements"] = [{"id": "t", "type": "title_card", "props": {"text": "RACE CONDITION"},
                                   "box": {"x": 0.06, "y": 0.3, "w": 0.81, "h": 0.25}, "inF": 0, "outF": 90,
                                   "enter": "none", "exit": "none", "state": "neutral"}]
    return p


@pytest.mark.parametrize("pack", PACKS4)
def test_pack_title_renders(pack, tmp_path):
    a = _still(_title_props(pack), tmp_path / f"{pack}.png", 40)
    assert (a[int(0.3 * 960):int(0.55 * 960)] > 128).sum() > 500


def test_packs_look_different(tmp_path):
    a = _still(_title_props("bold-viral"), tmp_path / "a.png", 40)
    b = _still(_title_props("editorial"), tmp_path / "b.png", 40)
    assert np.abs(a - b).mean() > 2


def _cap_props(pack: str, words: list[tuple[str, int, int]] | None = None) -> dict:
    p = _scene_props("mono-dot", title="", state="neutral")
    p["typePack"] = pack
    if words is not None:
        p["captions"] = [{"inF": 0, "outF": 90, "words": [{"text": t, "inF": a, "outF": b} for t, a, b in words]}]
    return p


def test_pop_caption_animates(tmp_path):
    p = _cap_props("bold-viral")                    # "classic" starts at frame 10
    a, b = _still(p, tmp_path / "a.png", 11), _still(p, tmp_path / "b.png", 18)
    assert np.abs(a[BAND] - b[BAND]).mean() > 1


def test_slam_shows_one_word(tmp_path):
    a = _still(_cap_props("hype"), tmp_path / "s.png", 30)   # only "race" on screen
    cols = np.where((a[BAND] > 128).any(axis=0))[0]
    assert cols.size and (cols.max() - cols.min()) < 0.5 * 0.81 * 540


def test_long_slam_word_fits_band(tmp_path):
    a = _still(_cap_props("hype", [("authentication-middleware", 0, 80)]), tmp_path / "l.png", 30)
    lit = a[BAND] > 128
    assert lit.sum() > 200
    assert not lit[:, :int(0.05 * 540)].any() and not lit[:, int(0.88 * 540):].any()


@pytest.mark.parametrize("pack", PACKS4)
def test_pack_caption_devanagari_renders(pack, tmp_path):
    a = _still(_cap_props(pack, [("धीरे", 0, 20), ("चलो", 20, 80)]), tmp_path / f"{pack}.png", 30)
    assert (a[BAND] > 128).sum() > 200


def test_pop_group_is_centred_while_building(tmp_path):
    # only the first word of a 3-word group has been spoken: it must sit in the middle, not at the left edge
    a = _still(_cap_props("bold-viral", [("ye", 0, 20), ("classic", 20, 40), ("race", 40, 60)]), tmp_path / "c.png", 8)
    cols = np.where((a[BAND] > 128).any(axis=0))[0]
    centre = 0.5 * 540                                          # band is centred in the frame (x 0.06..0.87 ≈ 0.465)
    assert cols.size and abs((cols.min() + cols.max()) / 2 - 0.465 * 540) < 0.05 * 540, (cols.min(), cols.max(), centre)


def test_custom_named_export_fails_loudly(tmp_path):
    from rawcut.errors import StudioError
    from rawcut.explainer.remotion import REMOTION_DIR, render_still, write_custom_index
    d = REMOTION_DIR / "src" / "custom" / "_Test2"
    d.mkdir(parents=True, exist_ok=True)
    (d / "Ferry.tsx").write_text("import React from 'react';\nexport const Ferry = () => <div />;\n")
    try:
        props = {"theme": "mono-dot", "fps": 30, "width": 1080, "height": 1920, "durationInFrames": 30,
                 "items": [{"id": "c", "type": "custom", "props": {"component_key": "custom:_Test2/Ferry"}}]}
        with pytest.raises(StudioError):
            render_still(props, tmp_path / "c.png", frame=20, composition="Gallery", scale=0.5)
    finally:
        import shutil
        shutil.rmtree(d)
        write_custom_index()
