"""Fast unit tests (no rendering)."""
from __future__ import annotations

import os
from fractions import Fraction
from pathlib import Path

import pytest

from rawcut.errors import StudioError


# ------------------------------------------------------------------ paths & safety
def test_workspace_layout(ws):
    for d in ("01_RAW_CLIPS", "02_REFERENCE_VIDEOS", "03_MISC_ASSETS", "04_OUTPUT", ".studio/knowledge"):
        assert (ws.root / d).is_dir()
    assert (ws.root / "03_MISC_ASSETS" / "Music").is_dir()


def test_path_traversal_rejected(ws):
    with pytest.raises(StudioError) as e:
        ws.safe_path("01_RAW_CLIPS/../../etc/passwd")
    assert e.value.code == "E_PATH_UNSAFE"
    with pytest.raises(StudioError) as e:
        ws.safe_path("/etc/passwd")
    assert e.value.code == "E_PATH_UNSAFE"


def test_symlink_escape_skipped(ws, tmp_path):
    from rawcut.ops import new_project
    new_project(ws, "P")
    outside = tmp_path / "secret.mp4"
    outside.write_bytes(b"x")
    os.symlink(outside, ws.raw_dir("P") / "link.mp4")
    files, warns = ws.walk_files(ws.raw_dir("P"))
    assert not files and warns and warns[0]["code"] == "E_PATH_UNSAFE"


def test_unicode_project_names_and_resolution(ws):
    from rawcut.ops import new_project
    new_project(ws, "सुबह Project")
    new_project(ws, "Project_A")
    assert ws.resolve_project("सुबह project") == "सुबह Project"
    assert ws.resolve_project("project a") == "Project_A"
    new_project(ws, "Project_AB")
    with pytest.raises(StudioError) as e:
        ws.resolve_project("Project")
    assert e.value.code == "E_PROJECT_AMBIGUOUS"
    for bad in ("../x", ".hidden", "a/b", "Music"):
        with pytest.raises(StudioError):
            new_project(ws, bad)


# ------------------------------------------------------------------ easing
def test_easings_endpoints():
    from rawcut.motion import easing as E
    for name, f in E.EASINGS.items():
        assert abs(f(0.0)) < 1e-6, name
        assert abs(f(1.0) - 1.0) < 1e-6, name
    assert E.get("cubic-bezier(0.2,0.8,0.2,1)")(0.5) > 0.5
    assert max(E.get("spring")(p / 100) for p in range(100)) > 1.0  # overshoot


# ------------------------------------------------------------------ text shaping
def test_grapheme_clusters_keep_conjuncts():
    from rawcut.motion.text import clusters
    cl = clusters("क्षत्रिय हिंदी")
    assert "क्ष" in cl and "त्रि" in cl
    assert all(not c.startswith("्") for c in cl)  # virama never starts a cluster


def test_fallback_font_covers_missing_glyph():
    from rawcut.motion.text import TextStyle, layout_text
    lay = layout_text("Reel ✓ बनाओ", TextStyle(family="Mukta", size=48))
    fams = {r.family for w in lay.words for r in w.runs}
    assert len(fams) >= 2 or not lay.missing  # ✓ came from a fallback font
    assert not lay.missing, lay.missing


def test_devanagari_shaping_engine():
    from rawcut.tools import raqm_available
    assert raqm_available(), "raqm (HarfBuzz) shaping unavailable — Devanagari would render broken"


def test_line_balance_and_fit():
    from rawcut.motion.text import TextStyle, fit_text, layout_text
    st = TextStyle(family="Inter", size=80)
    lay = layout_text("The quiet art of the morning ritual", st, max_width=700)
    assert len(lay.lines) >= 2
    w = lay.line_widths
    assert max(w) - min(w) < 0.5 * max(w)  # balanced, no orphan
    f = fit_text("Supercalifragilistic", st, max_width=300, min_size=20)
    assert f.width <= 300.5 or f.style.size <= 20.5


# ------------------------------------------------------------------ captions
def test_cue_building_sentence_aware_and_srt_roundtrip():
    from rawcut.captions import build_cues, check_cues, parse_srt, to_srt
    text = "This is a short synthetic test of the editing system. Every morning starts with one small ritual."
    words, t = [], 0.0
    for w in text.split():
        words.append({"w": w, "s": t, "e": t + 0.3})
        t += 0.35
    cues = build_cues(words, max_chars=24, max_lines=2)
    assert cues[0]["text"].endswith("system.")
    assert not check_cues(cues, 25)
    back = parse_srt(to_srt(cues))
    assert [c["text"] for c in back] == [" ".join(c["lines"]) for c in cues]
    assert abs(back[0]["start"] - cues[0]["start"]) < 0.002


def test_filler_dropped_from_captions():
    from rawcut.captions import build_cues
    ws_ = [{"w": "So", "s": 0, "e": .2}, {"w": "um", "s": .25, "e": .4, "filler": True}, {"w": "yes.", "s": .45, "e": .7}]
    assert build_cues(ws_)[0]["text"] == "So yes."


# ------------------------------------------------------------------ timeline math
def test_frame_math_is_exact():
    from rawcut.timeline import sec_to_frames
    fps = Fraction(30000, 1001)
    assert sec_to_frames(1001 / 30000 * 300, fps) == 300
    assert sec_to_frames(10.0, Fraction(25)) == 250


def test_piecewise_expr():
    from rawcut.reframe import piecewise_expr
    e = piecewise_expr([[0, 0.2], [1, 0.8]])
    assert "if(lt(t,1.0000)" in e


# ------------------------------------------------------------------ learning
def test_learning_scope_promotion_rollback_reset(ws):
    from rawcut.learn import Knowledge
    kn = Knowledge(ws, {"learning": {"promote_min_evidence": 2, "promote_min_projects": 2}})
    a = kn.add(kind="explicit_preference", category="editing", rule="No whip transitions in luxury",
               scope={"brand": "Lux", "genre": "luxury"}, evidence=["project=P1"], confirmed=True)
    assert a["status"] == "approved"
    c = kn.add(kind="inferred_preference", category="motion", rule="Hold titles 2s", evidence=["project=P1"])
    assert c["status"] == "candidate"
    assert [r["id"] for r in kn.retrieve({"brand": "Lux", "genre": "luxury"})] == [a["id"]]
    assert kn.retrieve({"genre": "music_video"}) == []                       # scoped: not global
    assert c["id"] in [r["id"] for r in kn.retrieve({}, include_candidates=True)]
    kn.add_evidence(c["id"], "project=P2")
    assert c["id"] in kn.review_candidates()["promoted"]                     # 2 evidence, 2 projects
    kn.add_evidence(c["id"], "project=P3,rejected", counter=True)
    kn.add_evidence(c["id"], "project=P4,rejected", counter=True)
    assert kn.get(c["id"])["status"] == "needs_review"
    kn.rollback(c["id"])
    assert len(kn.get(c["id"])["counterexamples"]) == 1
    backup = kn.reset()
    assert backup.exists() and not kn.all()                                  # reversible reset


def test_project_constraint_requires_project_scope(ws):
    from rawcut.learn import Knowledge
    with pytest.raises(StudioError):
        Knowledge(ws).add(kind="project_constraint", category="project", rule="x", scope={})


# ------------------------------------------------------------------ state
def test_versions_are_immutable_and_approval_locks(ws):
    from rawcut.ops import new_project
    from rawcut.state import ProjectState, Versions
    new_project(ws, "P")
    plan = ws.project_state_dir("P") / "plans" / "plan_v001.yaml"
    tl = ws.project_state_dir("P") / "timelines" / "timeline_v001.json"
    plan.write_text("x")
    tl.write_text("{}")
    vs = Versions(ws, "P")
    vs.register(1, plan=ws.rel(plan), timeline=ws.rel(tl), parent=None, instruction=None)
    with pytest.raises(StudioError):
        vs.register(1, plan="a", timeline="b", parent=None, instruction=None)
    vs.approve(1, "user said: approved")
    assert vs.is_protected(1)
    with pytest.raises(PermissionError):
        plan.write_text("overwrite")
    st = ProjectState(ws, "P")
    st.set("INVENTORY", "failed", error="E_X")
    assert st.next_action()["stage"] == "INVENTORY"


def test_capability_report_is_honest():
    from rawcut.tools import capability_report
    rep = capability_report()
    caps = rep["capabilities"]
    assert caps["cloud_generation"]["available"] is False
    assert caps["davinci_resolve_api"]["available"] is False
    for c in caps.values():
        assert set(c) >= {"available", "limitations", "tested", "local"}
