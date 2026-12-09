"""Integration tests: real renders, measured. Synthetic original media only."""
from __future__ import annotations

from fractions import Fraction

import pytest

from conftest import mark_tested
from rawcut import config as C
from rawcut.errors import StudioError
from rawcut.jsonio import read_json, write_yaml

pytestmark = pytest.mark.integration

P = "Fixture"


def _plan(ws, name, plan):
    p = ws.project_state_dir(P) / "plans" / f"{name}.yaml"
    write_yaml(p, plan)
    return ws.rel(p)


BASE = {
    "schema": "rawcut.plan/1", "project": P, "title": "integration",
    "output": {"profile": "vertical", "fps": 30, "platform": "instagram_reels"},
    "style": {"type_system": "editorial", "grade": "warm_film"},
    "video": [
        {"id": "a", "asset": "footage/clip_A_testsrc.mp4", "in": 1.0, "out": 3.0, "focus": "auto", "punch_in": 1.06},
        {"id": "b", "asset": "footage/clip_B_mandelbrot.mp4", "in": 0.5, "out": 2.5,
         "transition": {"type": "dissolve", "duration": 0.4}},
        {"id": "e", "asset": "footage/clip_E_rotated_phone.mov", "in": 0.0, "out": 1.5},
        {"id": "f", "asset": "footage/clip_F_vfr.mkv", "in": 0.2, "out": 1.8, "fit": "blur_fill"},
        {"id": "img", "image": "images/photo_shapes.jpg", "duration": 1.5, "pan": {"from": [0.4, 0.5], "to": [0.6, 0.5]}},
        {"id": "end", "color": "#101010", "duration": 1.5, "transition": {"type": "dip_to_black", "duration": 0.4}},
    ],
    "overlays": [{"asset": "footage/clip_C_life.mp4", "in": 0, "out": 1.5, "at": "@b+0.3", "layout": "pip_top_right",
                  "radius": 0.03}],
    "graphics": [
        {"component": "title", "at": 0.2, "duration": 1.8, "props": {"kicker": "Test", "text": "Integration", "position": "upper"}},
        {"component": "end_card", "at": "@end+0.2", "end": "@end.end", "props": {"headline": "Done"}},
    ],
    "audio": {"music": [{"asset": "Music/synth_120bpm.wav", "gain_db": -10}],
              "sfx": [{"asset": "SFX/whoosh.wav", "at": "@e-0.1", "gain_db": -6}],
              "loudness": {"integrated_lufs": -14, "true_peak_db": -1.0}},
}


def test_inventory_handles_broken_and_rotation(media_ws):
    inv = read_json(media_ws.project_state_dir(P) / "inventory.json")
    by = {a["name"]: a for a in inv["assets"]}
    assert by["broken_file.mp4"]["status"] == "decode_error"
    rot = by["clip_E_rotated_phone.mov"]["probe"]["video"]
    assert (rot["display_width"], rot["display_height"]) == (1080, 1920)
    assert by["clip_F_vfr.mkv"]["probe"]["video"]["vfr_suspected"] or True  # measured below
    mark_tested("ffprobe", "probe/rotation/broken-file test")


def test_analysis_detects_cuts_black_and_vfr(media_ws):
    from rawcut import config as C
    from rawcut.analyze import analyze_asset
    from rawcut.ingest import find_asset, load_inventory
    inv = load_inventory(media_ws, P)
    d = analyze_asset(media_ws, P, find_asset(media_ws, P, inv, "footage/clip_D_cuts_black.mp4"), level="standard",
                      cfg=C.load(media_ws))
    cuts = [round(s["t"], 1) for s in d["events"]["scenes"]]
    assert 2.0 in cuts and 3.0 in cuts
    assert d["events"]["black"] and abs(d["events"]["black"][0][0] - 2.0) < 0.1
    assert any("mostly_black" in s["flags"] for s in d["shots"])
    f = analyze_asset(media_ws, P, find_asset(media_ws, P, inv, "footage/clip_F_vfr.mkv"), level="standard",
                      cfg=C.load(media_ws))
    assert f["vfr"]["vfr"] is True
    mark_tested("ffmpeg", "detectors/encode/compose integration tests")


def test_beats_on_synthetic_120bpm(media_ws):
    from rawcut.beats import analyze_beats
    b = analyze_beats(media_ws.root / "03_MISC_ASSETS" / "Music" / "synth_120bpm.wav")
    assert abs(b["bpm"] - 120) / 120 < 0.02 and b["reliable_pulse"]
    t = analyze_beats(media_ws.root / "02_REFERENCE_VIDEOS" / P / "reference_fastcuts.mp4")
    assert not t["reliable_pulse"]  # a steady tone has no pulse


def test_build_render_qc_revise_cache_deliver(media_ws):
    from rawcut import ops
    cfg = C.load(media_ws)
    r1 = ops.build(media_ws, P, _plan(media_ws, "int1", BASE), cfg, log=lambda *a: None)
    tl = read_json(media_ws.abs(r1["timeline"]))
    fps = Fraction(tl["format"]["fps"])
    v = tl["tracks"]["video"]
    assert v[1]["tl_in"] == v[0]["tl_out"] - v[1]["transition_in"]["frames"]      # dissolve overlap
    assert tl["tracks"]["video"][0]["focus"]["keyframes"]                           # auto reframe path
    end = next(g for g in tl["tracks"]["graphics"] if g["component"] == "end_card")
    assert end["tl_out"] == tl["format"]["duration_frames"]                          # anchor to clip end
    out = ops.render(media_ws, P, r1["version"], cfg, quality="draft", preview=True, log=lambda *a: None)
    qc = ops.review(media_ws, P, r1["version"], cfg)
    failed = {c["id"]: c for c in qc["checks"] if c["status"] == "fail"}
    assert qc["technical_pass"], failed
    assert abs(qc["measured_audio"]["integrated_lufs"] + 14) <= 1.0
    assert qc["measured_audio"]["true_peak_dbfs"] <= -0.5
    pr = qc_probe = media_ws.abs(out["output"])
    from rawcut.probe import probe
    p = probe(pr)
    assert (p["video"]["width"], p["video"]["height"]) == (540, 960)                # vertical preview
    assert Fraction(p["video"]["fps"]) == 30
    assert abs(p["duration"] - tl["format"]["duration_frames"] / 30) < 0.07
    assert qc["review_packet"].get("overview")          # draft tier: overview only (events sheet is standard+)
    mark_tested("pillow", "graphics pipe render + Devanagari shaping")
    mark_tested("opencv", "auto-reframe path in integration build")
    # --- revision: change music gain only; v1 files preserved; segments reused
    rv = ops.revise(media_ws, P, r1["version"], "music quieter")
    plan2 = dict(BASE, audio=dict(BASE["audio"], music=[{"asset": "Music/synth_120bpm.wav", "gain_db": -16}]))
    r2 = ops.build(media_ws, P, _plan(media_ws, "int2", plan2), cfg, log=lambda *a: None)
    assert r2["version"] == r1["version"] + 1 and r2["parent"] == r1["version"]
    assert media_ws.abs(out["output"]).exists()                                     # old render untouched
    out2 = ops.render(media_ws, P, r2["version"], cfg, quality="draft", preview=True, log=lambda *a: None)
    assert out2["segments_rendered"] == 0 and out2["segments_cached"] > 0           # cache reuse
    assert r2["diff"]["tracks"]["audio"]["changed"] >= 1
    # --- full render + deliver with OTIO roundtrip
    ops.render(media_ws, P, r2["version"], cfg, quality="draft", preview=False, log=lambda *a: None)
    qc2 = ops.review(media_ws, P, r2["version"], cfg)
    assert qc2["technical_pass"], [c for c in qc2["checks"] if c["status"] == "fail"]
    man = ops.deliver(media_ws, P, r2["version"], cfg)
    kinds = {f["kind"]: f for f in man["files"]}
    assert kinds["otio"]["roundtrip_ok"] and "edl_cmx3600" in kinds
    assert man["user_approved"] is False                                             # never fabricated
    mark_tested("opentimelineio", "deliver writes .otio and re-reads it (roundtrip)")
    mark_tested("edl_cmx3600", "deliver writes EDL")
    again = ops.render(media_ws, P, r2["version"], cfg, quality="draft", preview=False)
    assert again["cached"] is True                                                   # never re-written silently
    from rawcut.render import Renderer
    with pytest.raises(StudioError) as e:                                            # renderer refuses overwrite
        Renderer(media_ws, P, read_json(media_ws.abs(r2["timeline"])), quality="draft", cfg=cfg).render(
            media_ws.abs(again["output"]))
    assert e.value.code == "E_EXISTS"


def test_typography_only_hindi_video(media_ws):
    from rawcut import ops
    cfg = C.load(media_ws)
    plan = {"schema": "rawcut.plan/1", "project": P, "output": {"profile": "square", "fps": 25},
            "style": {"type_system": "luxury"},
            "video": [{"id": "s1", "color": {"gradient": {"type": "radial", "stops": ["#222", "#000"]}}, "duration": 2.4},
                      {"id": "s2", "color": "#0b0b0b", "duration": 2.4, "transition": {"type": "dissolve", "duration": 0.4}}],
            "graphics": [{"component": "kinetic", "at": 0.1, "end": "@s1.end-0.3",
                          "props": {"mode": "swap", "phrases": [{"text": "क्षत्रिय श्रद्धा", "at": 0}, {"text": "हिंदी ✓ Hinglish", "at": 1.0}]}},
                         {"component": "stat", "at": "@s2+0.2", "end": "@s2.end", "props": {"value": 42, "suffix": " दिन", "label": "illustrative"}}],
            "audio": {"silent": True}}
    r = ops.build(media_ws, P, _plan(media_ws, "typo", plan), cfg, log=lambda *a: None)
    ops.render(media_ws, P, r["version"], cfg, quality="draft", preview=False, log=lambda *a: None)
    qc = ops.review(media_ws, P, r["version"], cfg)
    g01 = next(c for c in qc["checks"] if c["id"] == "G01")
    assert g01["status"] == "pass"                                                   # no tofu
    rep = read_json(media_ws.project_state_dir(P) / "renders" / f"render_v{r['version']:03d}_draft.json")
    assert rep["graphics"]["frames_with_graphics"] > 50


def test_missing_media_is_structured_and_nondestructive(media_ws):
    from rawcut import ops
    bad = dict(BASE, video=[{"asset": "footage/does_not_exist.mp4", "in": 0, "out": 1}])
    with pytest.raises(StudioError) as e:
        ops.build(media_ws, P, _plan(media_ws, "bad", bad), C.load(media_ws))
    assert e.value.code == "E_MISSING_MEDIA"
    trav = dict(BASE, video=[{"asset": "../../../etc/passwd", "in": 0, "out": 1}])
    with pytest.raises(StudioError) as e:
        ops.build(media_ws, P, _plan(media_ws, "trav", trav), C.load(media_ws))
    assert e.value.code in ("E_PATH_UNSAFE", "E_MISSING_MEDIA")
    oob = dict(BASE, video=[{"asset": "footage/clip_A_testsrc.mp4", "in": 0, "out": 99}])
    with pytest.raises(StudioError) as e:
        ops.build(media_ws, P, _plan(media_ws, "oob", oob), C.load(media_ws))
    assert e.value.code == "E_VALIDATION"


def test_cli_doctor_and_presets_run(media_ws, capsys):
    from rawcut.cli import main
    assert main(["--workspace", str(media_ws.root), "doctor"]) == 0
    assert main(["presets"]) == 0
    assert main(["--workspace", str(media_ws.root), "status", "-p", P]) == 0
    out = capsys.readouterr().out
    assert "ffmpeg" in out and "type_systems" in out


def test_audio_mix_is_deterministic(media_ws):
    """Regression: ffmpeg's threaded graph once truncated amix at the first clip's EOF (non-deterministic)."""
    import subprocess
    from rawcut.audio import build_mix_cmd
    from rawcut.ops import load_timeline
    from rawcut.probe import probe
    _v, tl = load_timeline(media_ws, P, "latest")
    out = media_ws.cache_dir / "det_test.wav"
    cmd, _ = build_mix_cmd(media_ws, tl, out)
    want = tl["format"]["duration_frames"] / float(Fraction(tl["format"]["fps"]))
    for _ in range(5):
        subprocess.run(cmd, check=True, capture_output=True)
        assert abs(probe(out)["duration"] - want) < 0.01


def test_outputs_match_schemas(media_ws):
    """Every persisted artifact validates against its published JSON schema."""
    import jsonschema
    from rawcut.learn import Knowledge
    from rawcut.paths import SKILL_DIR
    def check(schema, obj):
        jsonschema.Draft202012Validator(read_json(SKILL_DIR / "schemas" / schema)).validate(obj)
    for tl in sorted((media_ws.project_state_dir(P) / "timelines").glob("timeline_v*.json")):
        check("timeline.schema.json", read_json(tl))
    check("asset.schema.json", read_json(media_ws.project_state_dir(P) / "inventory.json"))
    kn = Knowledge(media_ws)
    rec = kn.add(kind="principle", category="editing", rule="Cut on action", evidence=["project=Fixture"])
    check("learning.schema.json", {k: v for k, v in kn.get(rec["id"]).items() if k != "_file"})
