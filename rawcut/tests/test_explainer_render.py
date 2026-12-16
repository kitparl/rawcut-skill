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


@pytest.mark.parametrize("theme", ["mono-dot", "neon-hud"])
def test_scene_stills_render(theme, tmp_path):
    from rawcut.explainer.remotion import render_still
    f = render_still(_scene_props(theme), tmp_path / f"{theme}.png", frame=30, scale=0.5)
    a = np.asarray(Image.open(f).convert("L"), dtype=np.float32)
    assert a.shape == (960, 540) and a.std() > 5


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
                 "social_card", "terminal"]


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
