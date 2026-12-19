"""Explainer engine unit tests (no rendering)."""
from __future__ import annotations

import pytest

from rawcut.errors import StudioError
from rawcut.jsonio import write_json

P, A = "Expl", "a_vo"


def _write_transcript(ws, words: list[tuple[str, float, float, float]], model: str = "small") -> None:
    from rawcut.ops import new_project
    if not ws.project_state_dir(P).exists():
        new_project(ws, P)
    segs = [{"id": 0, "start": words[0][1], "end": words[-1][2], "text": " ".join(w[0] for w in words),
             "words": [{"w": w, "s": s, "e": e, "p": p} for w, s, e, p in words]}]
    write_json(ws.project_state_dir(P) / "transcripts" / f"{A}.{model}.json",
               {"schema": "rawcut.transcript/1", "asset_id": A, "language": "hi", "segments": segs})


# ------------------------------------------------------------------ Task 2: Roman word list
G = {"डेटाबेस": "database", "सर्वर": "server"}


def test_roman_basic():
    from rawcut.explainer.words import to_roman
    assert to_roman("है", G) == "hai"
    assert to_roman("ये", G) == "ye"
    assert to_roman("नहीं", G) == "nahin"
    assert to_roman("डेटाबेस", G) == "database"
    assert to_roman("API", G) == "API"


def test_roman_drops_final_inherent_vowel():
    from rawcut.explainer.words import to_roman
    assert to_roman("कर", {}) == "kar"
    assert to_roman("बनाना", {}) == "banana"


def test_roman_keeps_punctuation_around_devanagari():
    from rawcut.explainer.words import to_roman
    assert to_roman("है,", G) == "hai,"


def test_norm():
    from rawcut.explainer.words import norm
    assert norm("Database,") == "database"
    assert norm("“race”") == "race"


def test_word_list_uses_glossary_and_flags(ws):
    from rawcut.explainer.words import word_list
    _write_transcript(ws, [("ये", 0.5, 0.7, 0.9), ("डेटाबेस", 1.0, 1.5, 0.4), ("है", 1.6, 1.8, 0.95)])
    ws_ = word_list(ws, P, A)
    assert [w.roman for w in ws_] == ["ye", "database", "hai"]
    assert [w.i for w in ws_] == [0, 1, 2]
    assert ws_[1].norm == "database" and ws_[1].start == 1.0 and ws_[1].prob == 0.4


def test_corrections_survive_reindexing(ws):
    from rawcut.explainer.words import add_correction, word_list
    _write_transcript(ws, [("ये", 0.5, 0.7, 0.9), ("कुबरनेटिस", 2.10, 2.6, 0.3)])
    assert word_list(ws, P, A)[1].roman == "kubaranetis"
    add_correction(ws, P, A, old="kubaranetis", at=2.10, new="kubernetes")
    # re-transcription inserts an extra word before it: indices shift by 1, time shifts 0.08 s
    _write_transcript(ws, [("ये", 0.5, 0.7, 0.9), ("तो", 1.0, 1.2, 0.9), ("कुबरनेटिस", 2.18, 2.7, 0.3)],
                      model="medium")
    assert [w.roman for w in word_list(ws, P, A) if abs(w.start - 2.18) < 0.01] == ["kubernetes"]


def test_correction_needs_a_matching_word(ws):
    from rawcut.explainer.words import add_correction
    _write_transcript(ws, [("ये", 0.5, 0.7, 0.9)])
    with pytest.raises(StudioError):
        add_correction(ws, P, A, old="database", at=5.0, new="x")


def test_missing_transcript_is_an_error(ws):
    from rawcut.explainer.words import word_list
    from rawcut.ops import new_project
    new_project(ws, P)
    with pytest.raises(StudioError) as e:
        word_list(ws, P, A)
    assert "transcribe" in (e.value.hint or "")


def test_words_cli_lists_low_confidence_and_applies_fix(ws, capsys):
    from rawcut.cli import main
    _write_transcript(ws, [("ये", 0.5, 0.7, 0.9), ("कुबरनेटिस", 2.10, 2.6, 0.3)])
    assert main(["--workspace", str(ws.root), "words", "-p", P]) == 0
    out = capsys.readouterr().out
    assert "kubaranetis" in out and "LOW" in out
    assert main(["--workspace", str(ws.root), "--json", "words", "-p", P, "--fix", "kubaranetis@2.1=kubernetes"]) == 0
    import json
    d = json.loads(capsys.readouterr().out)
    assert d["asset"] == A and [w["roman"] for w in d["words"]] == ["ye", "kubernetes"]
    assert d["low_confidence"] == [1]


# ------------------------------------------------------------------ Task 3: anchors + compile
from fractions import Fraction  # noqa: E402

F30 = Fraction(30)


from explainer_fixtures import BRAND, WORDS, _W, _section, make_vo_project  # noqa: E402


def test_word_anchor_frame():
    from rawcut.explainer.anchors import resolve
    assert resolve("word:database", words=WORDS, fps=F30, known={}) == round(2.18 * 30)


def test_phrase_anchor():
    from rawcut.explainer.anchors import resolve
    assert resolve("word:race condition", words=WORDS, fps=F30, known={}) == 30


def test_ambiguous_word_anchor_lists_occurrences():
    from rawcut.explainer.anchors import resolve
    with pytest.raises(StudioError) as e:
        resolve("word:cache", words=WORDS, fps=F30, known={})
    assert "#1 @ 00:03.000" in e.value.message and "#2 @ 00:07.500" in e.value.message


def test_nth_occurrence():
    from rawcut.explainer.anchors import resolve
    assert resolve("word:cache#2", words=WORDS, fps=F30, known={}) == 225


def test_missing_word_suggests():
    from rawcut.explainer.anchors import resolve
    with pytest.raises(StudioError) as e:
        resolve("word:databse", words=WORDS, fps=F30, known={})
    assert "database" in e.value.message


def test_seconds_and_id_anchors():
    from rawcut.explainer.anchors import resolve
    assert resolve(2.5, words=WORDS, fps=F30, known={}) == 75
    assert resolve("00:01.000", words=WORDS, fps=F30, known={}) == 30
    assert resolve("s1.end-0.5", words=WORDS, fps=F30, known={"s1": (0, 246)}) == 231
    assert resolve("db.start+0.2", words=WORDS, fps=F30, known={"db": (65, 100)}) == 71


def test_out_before_in_and_past_end_rejected():
    from rawcut.explainer.compile import compile_explainer
    bad = _section()
    bad["scenes"][0]["elements"][0]["out"] = "word:race condition"   # before its in (database)
    with pytest.raises(StudioError) as e:
        compile_explainer(bad, WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300)
    assert "db" in e.value.message
    late = _section()
    late["scenes"][0]["elements"][0]["in"] = 20.0                    # after the scene (and the video) ends
    with pytest.raises(StudioError) as e:
        compile_explainer(late, WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300)
    assert "db" in e.value.message


def test_scene_bounds_and_defaults():
    from rawcut.explainer.compile import compile_explainer
    p = compile_explainer(_section(), WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300)
    s1, s2 = p["scenes"]
    assert s1["from"] == 0 and s1["to"] == s2["from"] == round(8.2 * 30)
    assert p["durationInFrames"] == 300 + 30 and s2["to"] == 330
    assert p["series"] is None
    assert (s1["transition"], s2["transition"]) == ("cut", "push")
    assert p["theme"] == "neon-hud" and (p["fps"], p["width"], p["height"]) == (30, 1080, 1920)
    db = s1["elements"][0]
    assert s1["heroUntil"] == db["inF"] and "heroUntil" not in s2
    assert (db["inF"], db["outF"]) == (65, s1["to"]) and db["enter"] and db["exit"]
    assert s2["elements"][0]["inF"] == s2["from"]
    b = db["box"]
    assert 0 < b["x"] and b["x"] + b["w"] <= 1 and 0 < b["y"] and b["y"] + b["h"] <= 1


def test_center_slot_stays_above_caption_band():
    from rawcut.explainer.compile import compile_explainer
    p = compile_explainer(_section(), WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300)
    band = p["captionBand"]
    b = p["scenes"][0]["elements"][0]["box"]
    assert b["y"] + b["h"] <= band["y"]


def test_captions_roman_karaoke():
    from rawcut.explainer.compile import compile_explainer
    p = compile_explainer(_section(), WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300)
    flat = [w for c in p["captions"] for w in c["words"]]
    assert [w["text"] for w in flat] == [w.roman for w in WORDS]
    assert flat[4]["inF"] == round(2.18 * 30)
    assert all(c["inF"] <= c["words"][0]["inF"] for c in p["captions"])


def test_theme_override_and_no_captions():
    from rawcut.explainer.compile import compile_explainer
    p = compile_explainer(_section(theme="mono-dot", captions={"style": "none"}), WORDS, fps=F30, W=1080, H=1920,
                          brand=BRAND, voice_frames=300)
    assert p["theme"] == "mono-dot" and p["captions"] == [] and p["captionBand"] is None


def test_data_component_requires_source_or_illustrative():
    from rawcut.explainer.compile import compile_explainer
    s = _section()
    s["scenes"][0]["elements"].append({"id": "n", "type": "counter", "props": {"from": 0, "to": 10000}})
    with pytest.raises(StudioError) as e:
        compile_explainer(s, WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300)
    assert "n" in e.value.message and "source" in e.value.message


def test_unknown_component_rejected_by_schema():
    from rawcut.explainer.compile import compile_explainer
    s = _section()
    s["scenes"][0]["elements"][0]["type"] = "hologram"
    with pytest.raises(StudioError):
        compile_explainer(s, WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300)


def test_load_brand_placeholders(ws):
    from rawcut.explainer.brand import load_brand
    b = load_brand(ws)
    assert b["handle"] == "@yourhandle" and b["series"]["default"]["name"] == "YOUR SERIES"


@pytest.fixture
def vo_project(ws):
    return make_vo_project(ws)


def test_plan_with_explainer_builds_timeline(vo_project):
    from rawcut import config as C
    from rawcut import ops
    ws, pf = vo_project
    r = ops.build(ws, P, ws.rel(pf), C.load(ws), compute_reframe=False)
    tl = ops.load_timeline(ws, P, r["version"])[1]
    v1 = tl["tracks"]["video"]
    assert [c["type"] for c in v1] == ["explainer"]
    assert v1[0]["tl_out"] == tl["format"]["duration_frames"] == 300 + 30
    assert v1[0]["props"]["scenes"][0]["elements"][0]["inF"] == 65
    assert [a["role"] for a in tl["tracks"]["audio"]].count("voiceover") == 1   # + automatic sfx/bed tracks
    assert tl["captions"]["burn_in"] is False and tl["captions"]["cues"]
    assert not tl["validation"]["errors"]


def test_plan_rejects_video_and_explainer_together(vo_project):
    from rawcut import config as C
    from rawcut import ops
    from rawcut.jsonio import read_yaml, write_yaml
    ws, pf = vo_project
    plan = read_yaml(pf)
    plan["video"] = [{"color": "#000", "duration": 2}]
    write_yaml(pf, plan)
    with pytest.raises(StudioError):
        ops.build(ws, P, ws.rel(pf), C.load(ws), compute_reframe=False)


# ------------------------------------------------------------------ Task 6: component props + template
TASK6_TYPES = ["title_card", "text", "code_card", "phone", "browser", "chat", "notification", "form", "list",
               "social_card", "terminal"]


def _template_elements() -> dict[str, dict]:
    from rawcut.config import skill_path
    from rawcut.jsonio import read_yaml
    plan = read_yaml(skill_path("templates", "plans", "explainer_template.yaml"))
    return {el["type"]: el for sc in plan["explainer"]["scenes"] for el in sc.get("elements") or []}


def test_component_examples_validate():
    from rawcut.explainer.compile import validate_section
    els = _template_elements()
    missing = [t for t in TASK6_TYPES if t not in els]
    assert not missing, f"template lacks examples for {missing}"
    for t in TASK6_TYPES:
        sec = {"voice": "v", "scenes": [{"id": "s", "elements": [els[t]]}]}
        assert validate_section(sec) == [], t


@pytest.mark.parametrize("el", [
    {"id": "c", "type": "code_card", "props": {"lang": "sql"}},                       # no code
    {"id": "t", "type": "title_card", "props": {}},                                   # no text
    {"id": "f", "type": "form", "props": {"fields": "user"}},                         # fields not a list
    {"id": "m", "type": "chat", "props": {"messages": [{"from": "bot", "text": "x"}]}},  # bad speaker
])
def test_bad_component_props_rejected(el):
    from rawcut.explainer.compile import validate_section
    assert validate_section({"voice": "v", "scenes": [{"id": "s", "elements": [el]}]})


# ------------------------------------------------------------------ Task 7: diagrams, data, nested anchors
ALL_TYPES = TASK6_TYPES + ["icon", "diagram", "map", "counter", "bar_chart", "line_chart", "end_card",
                          "weather", "mover", "crowd", "place", "scene3d"]
ICONS = ["router", "laptop", "phone", "server", "database", "cloud", "user", "lock", "globe", "firewall", "cache",
         "queue", "api", "mail", "bell", "cart"]


def test_template_covers_every_component_type():
    from rawcut.explainer.compile import validate_section
    from rawcut.config import skill_path
    from rawcut.jsonio import read_json
    enum = read_json(skill_path("schemas", "explainer.schema.json"))["$defs"]["element"]["properties"]["type"]["enum"]
    assert sorted(set(enum) - {"custom"}) == sorted(ALL_TYPES)   # custom = per-project file, no template example
    els = _template_elements()
    assert not [t for t in ALL_TYPES if t not in els]
    for t in ALL_TYPES:
        assert validate_section({"voice": "v", "scenes": [{"id": "s", "elements": [els[t]]}]}) == [], t


def test_nested_anchors_resolve():
    from rawcut.explainer.compile import compile_explainer
    s = _section()
    s["scenes"][0]["elements"] = [
        {"id": "d", "type": "diagram", "props": {
            "nodes": [{"id": "app", "label": "App", "at": [0, 1]},
                      {"id": "db", "icon": "database", "label": "DB", "at": [2, 1], "in": "word:database"}],
            "edges": [{"from": "app", "to": "db", "in": "word:orders"}]}},
        {"id": "c", "type": "chat", "props": {"messages": [{"from": "me", "text": "hi", "at": "word:pe"}]}}]
    p = compile_explainer(s, WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300)
    d, c = p["scenes"][0]["elements"]
    assert d["props"]["nodes"][1]["inF"] == round(2.18 * 30)
    assert "inF" not in d["props"]["nodes"][0]
    assert d["props"]["edges"][0]["inF"] == round(4.3 * 30)
    assert c["props"]["messages"][0]["inF"] == round(3.4 * 30)


def test_nested_anchor_outside_element_rejected():
    from rawcut.explainer.compile import compile_explainer
    s = _section()
    s["scenes"][0]["elements"] = [{"id": "d", "type": "diagram", "in": "word:orders", "props": {
        "nodes": [{"id": "a", "label": "A", "at": [0, 0], "in": "word:race"}], "edges": []}}]   # before element in
    with pytest.raises(StudioError) as e:
        compile_explainer(s, WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300)
    assert "d" in e.value.message


def test_diagram_edge_must_reference_nodes():
    from rawcut.explainer.compile import compile_explainer
    s = _section()
    s["scenes"][0]["elements"] = [{"id": "d", "type": "diagram", "props": {
        "nodes": [{"id": "a", "label": "A", "at": [0, 0]}], "edges": [{"from": "a", "to": "zz"}]}}]
    with pytest.raises(StudioError) as e:
        compile_explainer(s, WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300)
    assert "zz" in e.value.message


def test_illustrative_label_added():
    from rawcut.explainer.compile import compile_explainer
    s = _section()
    s["scenes"][0]["elements"].append({"id": "n", "type": "counter", "props": {"from": 0, "to": 10000},
                                       "illustrative": True})
    p = compile_explainer(s, WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300)
    assert p["illustrative_labels"] == ["n"]


def test_branding_has_independent_switches_and_no_placeholder_text():
    from rawcut.explainer.compile import compile_explainer, validate_section
    brand = {"handle": "@creator", "series": {"default": {"name": "Code", "branding": {"name": True}}}}

    def build(flags, config=brand):
        return compile_explainer(_section(branding=flags), WORDS, fps=F30, W=1080, H=1920,
                                 brand=config, voice_frames=300)

    plain = build({"name": False})
    assert plain["series"] is None
    assert build({})["series"] == {"name": "Code"}
    assert build({"name": False, "progress": True})["series"] == {"progress": True}
    assert build({"name": True, "handle": True}, BRAND)["series"] is None
    full = build({"handle": True, "episode": True, "progress": True})
    assert full["series"] == {"name": "Code", "episode": 3, "handle": "@creator", "progress": True}
    assert full["scenes"][0]["headingY"] > plain["scenes"][0]["headingY"] == plain["safe"]["y"]
    assert plain["scenes"][1]["elements"][0]["box"]["h"] > full["scenes"][1]["elements"][0]["box"]["h"]
    assert validate_section(_section(branding={"progress": "yes"}))
    with pytest.raises(StudioError, match="brand.yaml"):
        build({}, {"series": {"default": {"branding": True}}})


def test_end_card_handle_opt_in_and_explicit_override():
    from rawcut.explainer.compile import compile_explainer
    s = _section()
    s["scenes"][1]["elements"] = [{"id": "e", "type": "end_card", "props": {"line": "Follow for more"}}]

    def handle():
        p = compile_explainer(s, WORDS, fps=F30, W=1080, H=1920, brand={**BRAND, "handle": "@code"}, voice_frames=300)
        return p["scenes"][1]["elements"][0]["props"].get("handle")

    assert handle() is None
    s["branding"] = {"handle": True}
    assert handle() == "@code"
    s["scenes"][1]["elements"][0]["props"]["handle"] = "@guest"
    assert handle() == "@guest"


@pytest.mark.parametrize("w,h,axis,extent", [(1080, 1920, "y", "h"), (1920, 1080, "x", "w")])
def test_auto_layout_reuses_lanes_and_preserves_manual_boxes(w, h, axis, extent):
    from rawcut.explainer.compile import compile_explainer
    manual = {"x": 0.1, "y": 0.3, "w": 0.2, "h": 0.1}
    s = _section()
    s["scenes"][0]["elements"] = [
        {"id": "a", "type": "text", "props": {"text": "One"}, "out": 4},
        {"id": "b", "type": "text", "props": {"text": "Two"}, "out": 6},
        {"id": "c", "type": "text", "props": {"text": "Three"}, "in": 4, "out": 6},
        {"id": "d", "type": "text", "props": {"text": "Inset"}, "slot": manual, "out": 6},
        {"id": "solo", "type": "title_card", "props": {"text": "Reveal"}, "in": 6}]
    s["scenes"][1]["transition"] = "cut"
    p = compile_explainer(s, WORDS, fps=F30, W=w, H=h, brand=BRAND, voice_frames=300)
    a, b, c, d, solo = [e["box"] for e in p["scenes"][0]["elements"]]
    assert a[axis] + a[extent] < b[axis]
    assert a == c and d == manual
    assert solo[extent] > a[extent]
    assert p["scenes"][1]["transition"] == "cut"
    assert p["scenes"][1]["from"] == round(8.2 * 30)

    second = s["scenes"][1]
    second.update(state="problem", transition="auto")
    for kind, props, motion in [("notification", {"title": "New"}, "slide"), ("place", {"kind": "city"}, "pull")]:
        second["elements"] = [{"id": "next", "type": kind, "props": props}]
        new = compile_explainer(s, WORDS, fps=F30, W=w, H=h, brand=BRAND, voice_frames=300)
        assert new["scenes"][1]["transition"] == motion


def test_only_decorative_layers_can_bleed_under_captions():
    from rawcut import config as C
    from rawcut.explainer.qc import explainer_checks
    scenes = _section()["scenes"]
    scenes[0]["elements"] = [
        {"id": "rain", "type": "weather", "props": {"kind": "rain"}},
        {"id": "city", "type": "place", "props": {"kind": "city"}, "slot": "full"},
        {"id": "city2", "type": "place", "props": {"kind": "city", "label": "Mumbai"}}]
    p = _qc_props(scenes=scenes)
    rain, city, labelled = p["scenes"][0]["elements"]
    assert rain["background"] and city["background"]
    assert rain["box"] == city["box"] == {"x": 0, "y": 0, "w": 1, "h": 1}
    assert not labelled.get("background") and labelled["box"]["y"] > 0
    checks = explainer_checks(p, C.load(None))
    assert all(_status(checks, cid)["status"] == "pass" for cid in ("X01", "X04"))


def test_icon_set_complete():
    from rawcut.explainer.remotion import REMOTION_DIR
    import json
    icons = json.loads((REMOTION_DIR / "src" / "icons" / "icons.json").read_text())
    for name in ICONS:
        assert icons.get(name) and "<" in icons[name], name


def test_world_dots_generated():
    from rawcut.explainer.remotion import REMOTION_DIR
    import json
    dots = json.loads((REMOTION_DIR / "src" / "data" / "worldDots.json").read_text())
    assert dots["step"] > 0 and len(dots["dots"]) > 500
    # India (approx 78E, 22N) is land; mid-Pacific (-150, 0) is not
    s = dots["step"]
    near = lambda lon, lat: any(abs(x - lon) <= s / 2 and abs(y - lat) <= s / 2 for x, y in dots["dots"])  # noqa: E731
    assert near(78, 22) and not near(-150, 0)


# ------------------------------------------------------------------ Task 8: explainer QC, sync, preview, revise
def _qc_props(**kw):
    from rawcut.explainer.compile import compile_explainer
    p = compile_explainer(_section(**kw), WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300)
    return p


def _status(checks, cid):
    return next(c for c in checks if c["id"] == cid)


def test_qc_clean_plan_passes():
    from rawcut.explainer.qc import explainer_checks
    from rawcut import config as C
    checks = explainer_checks(_qc_props(), C.load(None))
    assert {c["id"] for c in checks} >= {"X01", "X02", "X03", "X04", "X05", "X06"}
    bad = [c for c in checks if c["status"] == "fail"]
    assert not bad, bad


def test_qc_flags_box_outside_safe_area():
    from rawcut.explainer.qc import explainer_checks
    from rawcut import config as C
    s = _section()
    s["scenes"][0]["elements"][0]["slot"] = {"x": 0.0, "y": 0.02, "w": 0.5, "h": 0.1}   # under the status bar
    from rawcut.explainer.compile import compile_explainer
    p = compile_explainer(s, WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300)
    assert _status(explainer_checks(p, C.load(None)), "X01")["status"] == "fail"


def test_qc_hold_time():
    from rawcut.explainer.qc import explainer_checks
    from rawcut import config as C
    from rawcut.explainer.compile import compile_explainer
    s = _section()
    s["scenes"][0]["elements"][0].update({"props": {"text": "a long sentence with many words to read here now"},
                                           "type": "text", "in": "word:database", "out": "word:cache#1"})
    p = compile_explainer(s, WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300)   # 0.8 s on screen
    c = _status(explainer_checks(p, C.load(None)), "X03")
    assert c["status"] == "fail" and "db" in str(c["measured"])


def test_qc_caption_overlap():
    from rawcut.explainer.qc import explainer_checks
    from rawcut import config as C
    from rawcut.explainer.compile import compile_explainer
    s = _section()
    s["scenes"][0]["elements"][0]["slot"] = {"x": 0.1, "y": 0.66, "w": 0.7, "h": 0.1}
    p = compile_explainer(s, WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300)
    assert _status(explainer_checks(p, C.load(None)), "X04")["status"] == "fail"


def test_qc_text_size_flags_tiny_title():
    from rawcut.explainer.qc import explainer_checks
    from rawcut import config as C
    from rawcut.explainer.compile import compile_explainer
    s = _section()
    s["scenes"][0]["elements"][0].update({"slot": {"x": 0.1, "y": 0.3, "w": 0.2, "h": 0.02},
                                           "props": {"text": "a very long title that cannot fit"}})
    p = compile_explainer(s, WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300)
    assert _status(explainer_checks(p, C.load(None)), "X02")["status"] == "fail"


def test_qc_missing_glyph_flagged():
    from rawcut.explainer.qc import explainer_checks
    from rawcut import config as C
    p = _qc_props()
    p["scenes"][0]["elements"][0]["props"]["text"] = "DB 中"      # CJK: no bundled font covers it
    c = _status(explainer_checks(p, C.load(None)), "X05")
    assert c["status"] == "fail" and "中" in str(c["measured"])


def test_qc_font_tokens_cover_every_component():
    from rawcut.explainer.qc import FONT_TOKENS
    from rawcut.explainer.remotion import REMOTION_DIR
    import json
    types = json.loads((REMOTION_DIR / "src" / "components" / "registry_types.json").read_text())
    assert sorted(FONT_TOKENS) == sorted(types)


def test_studio_preview_dry_run_writes_props(vo_project, capsys):
    from rawcut import config as C
    from rawcut import ops
    from rawcut.cli import main
    import json
    ws, pf = vo_project
    ops.build(ws, P, ws.rel(pf), C.load(ws), compute_reframe=False)
    assert main(["--workspace", str(ws.root), "--json", "studio-preview", "-p", P, "--dry-run"]) == 0
    d = json.loads(capsys.readouterr().out)
    from pathlib import Path
    props = json.loads(Path(d["props_file"]).read_text())
    assert props["durationInFrames"] == 330 and "studio" in d["command"]


def test_revise_explainer_roundtrip(vo_project):
    from rawcut import config as C
    from rawcut import ops
    from rawcut.jsonio import read_yaml, write_yaml
    ws, pf = vo_project
    cfg = C.load(ws)
    v1 = ops.build(ws, P, ws.rel(pf), cfg, compute_reframe=False)["version"]
    r = ops.revise(ws, P, v1, "db earlier")
    draft = ws.abs(r["draft"])
    plan = read_yaml(draft)
    assert "explainer" in plan
    plan["explainer"]["scenes"][0]["elements"][0]["in"] = "word:race condition"
    write_yaml(draft, plan)
    b = ops.build(ws, P, r["draft"], cfg, compute_reframe=False)
    assert b["version"] == v1 + 1 and b["parent"] == v1
    assert "props" in b["diff"]["tracks"]["video"]["changed"]["explainer"] if isinstance(
        b["diff"]["tracks"]["video"]["changed"], dict) else b["diff"]["tracks"]["video"]["changed"] == 1


def _placed_speech(tmp_path, words_at: list[tuple[str, float]]):
    """VO with each word spoken (macOS say) starting exactly at a known time (leading silence trimmed)."""
    from rawcut import proc
    from rawcut.fixtures import speech
    from rawcut.tools import ffmpeg_path
    parts = []
    for k, (w, t) in enumerate(words_at):
        raw = speech(tmp_path / f"w{k}.wav", w)
        if raw is None:
            pytest.skip("macOS say unavailable")
        trimmed = tmp_path / f"t{k}.wav"
        proc.run([ffmpeg_path(), "-v", "error", "-y", "-i", str(raw), "-af",
                  "silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0", str(trimmed)])
        parts.append((trimmed, t))
    out = tmp_path / "vo.wav"
    ins = [a for p, _ in parts for a in ("-i", str(p))]
    chains = ";".join(f"[{i}:a]adelay={int(t * 1000)}:all=1[a{i}]" for i, (_, t) in enumerate(parts))
    mix = "".join(f"[a{i}]" for i in range(len(parts))) + f"amix=inputs={len(parts)}:normalize=0:duration=longest[o]"
    proc.run([ffmpeg_path(), "-v", "error", "-y", *ins, "-filter_complex", f"{chains};{mix}", "-map", "[o]",
              "-ar", "48000", "-ac", "1", str(out)])
    return out


def test_measure_sync_on_fixture(tmp_path):
    from rawcut.explainer.sync import measure_sync
    spec = [("database", 0.5), ("server", 1.7), ("cache", 2.9), ("queue", 4.1), ("request", 5.3), ("response", 6.5)]
    vo = _placed_speech(tmp_path, spec)
    exact = measure_sync(vo, _W(spec))
    assert exact["n"] >= 5 and exact["median_ms"] < 25
    shifted = measure_sync(vo, _W([(w, t + 0.12) for w, t in spec]))   # transcript 120 ms late
    assert 90 <= shifted["median_ms"] <= 150 and shifted["bias_ms"] < 0


def test_sync_check_cli_records_result(vo_project, capsys):
    from rawcut.cli import main
    import json
    ws, _ = vo_project
    assert main(["--workspace", str(ws.root), "--json", "sync-check", "-p", P]) == 0
    d = json.loads(capsys.readouterr().out)
    assert set(d) >= {"n", "missed", "median_ms", "p90_ms", "verdict"}
    assert list((ws.project_state_dir(P) / "explainer").glob("sync_*.json"))


# ------------------------------------------------------------------ final-review fix pass
def test_yaml_on_key_is_scene_start(vo_project):
    """YAML 1.1 reads a bare `on:` key as boolean True; scene starts must still work from a real plan file."""
    from rawcut import config as C
    from rawcut import ops
    ws, pf = vo_project
    text = pf.read_text().replace("'on':", "on:").replace('"on":', "on:")
    assert "\n      on: word:solution" in text or "on: word:solution" in text
    pf.write_text(text)
    r = ops.build(ws, P, ws.rel(pf), C.load(ws), compute_reframe=False)
    tl = ops.load_timeline(ws, P, r["version"])[1]
    assert tl["tracks"]["video"][0]["props"]["scenes"][1]["from"] == round(8.2 * 30)


def test_caption_cues_fit_two_lines():
    from rawcut.explainer.compile import MAX_CHARS, compile_explainer
    long = _W([(w, 0.3 * i) for i, w in enumerate(
        "The app reads the stock, sees one, and both requests update the database right now".split())])
    s = _section(scenes=[{"id": "s1"}])
    p = compile_explainer(s, long, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300)
    for c in p["captions"]:
        assert len(" ".join(w["text"] for w in c["words"])) <= 2 * MAX_CHARS
    assert MAX_CHARS <= 26


def test_too_short_element_rejected():
    from rawcut.explainer.compile import compile_explainer
    s = _section()
    s["scenes"][0]["elements"][0].update({"in": "word:race", "out": "word:condition"})   # 10 frames
    with pytest.raises(StudioError) as e:
        compile_explainer(s, WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300)
    assert "db" in e.value.message and "short" in e.value.message


def test_vo_trim_limits_picture_and_words(vo_project):
    from rawcut import config as C
    from rawcut import ops
    from rawcut.jsonio import read_yaml, write_yaml
    ws, pf = vo_project
    plan = read_yaml(pf)
    plan["audio"]["voiceover"][0]["out"] = 5.0
    plan["explainer"]["scenes"] = plan["explainer"]["scenes"][:1]
    write_yaml(pf, plan)
    r = ops.build(ws, P, ws.rel(pf), C.load(ws), compute_reframe=False)
    tl = ops.load_timeline(ws, P, r["version"])[1]
    assert tl["format"]["duration_frames"] == 150 + 30
    words = [w["text"] for c in tl["tracks"]["video"][0]["props"]["captions"] for w in c["words"]]
    assert "phir" not in words and "solution" not in words           # spoken after 5.0 s: trimmed away
    plan["explainer"]["scenes"][0]["elements"][0]["in"] = "word:phir"
    write_yaml(pf, plan)
    with pytest.raises(StudioError):
        ops.build(ws, P, ws.rel(pf), C.load(ws), compute_reframe=False)


def test_correction_survives_spelling_change(ws):
    from rawcut.explainer.words import add_correction, unapplied_corrections, word_list
    _write_transcript(ws, [("ये", 0.5, 0.7, 0.9), ("कुबरनेटिस", 2.10, 2.6, 0.3)])
    add_correction(ws, P, A, old="kubaranetis", at=2.10, new="kubernetes")
    _write_transcript(ws, [("ये", 0.5, 0.7, 0.9), ("कुबेरनेटिस", 2.15, 2.7, 0.4)], model="medium")  # new spelling
    assert [w.roman for w in word_list(ws, P, A)] == ["ye", "kubernetes"]
    assert unapplied_corrections(ws, P, A) == []


def test_unapplied_correction_reported(ws):
    from rawcut.explainer.words import add_correction, unapplied_corrections
    _write_transcript(ws, [("ये", 0.5, 0.7, 0.9), ("कुबरनेटिस", 2.10, 2.6, 0.3)])
    add_correction(ws, P, A, old="kubaranetis", at=2.10, new="kubernetes")
    _write_transcript(ws, [("ये", 0.5, 0.7, 0.9), ("हाँ", 4.0, 4.3, 0.9)], model="medium")   # word gone
    assert [u["new"] for u in unapplied_corrections(ws, P, A)] == ["kubernetes"]


def test_template_diagram_and_icon_pass_text_size():
    from rawcut.explainer.qc import _primary_px
    els = _template_elements()
    for t in ("diagram", "icon"):
        el = dict(els[t], box={"x": 0.06, "y": 0.2, "w": 0.81, "h": 0.5})
        assert _primary_px(el, 1080, 1920) >= 0.026 * 1080, t


def test_icon_without_label_has_no_text():
    from rawcut.explainer.qc import _primary_px
    assert _primary_px({"type": "icon", "props": {"name": "router"}, "box": {"x": 0, "y": 0, "w": .3, "h": .1}},
                       1080, 1920) is None


def test_missing_fonts_gives_setup_hint(monkeypatch, tmp_path):
    from rawcut.explainer import remotion
    monkeypatch.setattr(remotion, "FONT_PROBE", tmp_path / "nope.ttf")
    with pytest.raises(StudioError) as e:
        remotion._require()
    assert "setup.sh --remotion" in (e.value.hint or "")


def test_render_failure_hint_mapping():
    from rawcut.explainer.remotion import hint_for
    assert "setup.sh --remotion" in hint_for(["Error: Failed to launch the browser process!"])
    assert "setup.sh --remotion" in hint_for(["NetworkError: A network error occurred.", "fonts/Mukta"])
    assert "details" in hint_for(["TypeError: x is undefined"])


def test_nearest_onset_preferred():
    from rawcut.explainer.sync import nearest_onset
    # onsets (frames) at 95 (previous word) and 112 (this word); transcript start 110 → 112, not 95
    assert nearest_onset([95, 112], 110, 25) == 112
    assert nearest_onset([60], 110, 25) is None


def test_sync_verdict_needs_enough_words():
    from rawcut.explainer.sync import verdict
    assert verdict({"n": 3, "missed": 0, "p90_ms": 10}, fps=30).startswith("too few")
    assert verdict({"n": 40, "missed": 2, "p90_ms": 50}, fps=30).startswith("ok")
    assert verdict({"n": 40, "missed": 2, "p90_ms": 120}, fps=30).startswith("drift")


def test_norm_keeps_devanagari_marks():
    from rawcut.explainer.words import norm
    assert norm("उम्म,") == "उम्म" and norm("नहीं!") == "नहीं"


# ------------------------------------------------------------------ scene kit + sound: cues
def _el(eid, etype, inF, outF, props=None, **kw):
    return dict({"id": eid, "type": etype, "props": props or {}, "inF": inF, "outF": outF, "enter": "rise",
                 "exit": "fade", "box": {"x": .1, "y": .3, "w": .8, "h": .4}}, **kw)


def _sprops(scenes, **kw):
    return dict({"fps": 30, "width": 1080, "height": 1920, "durationInFrames": 600, "scenes": scenes}, **kw)


def test_ui_cue_on_entrance_frame():
    from rawcut.explainer.sound import sound_cues
    p = _sprops([{"id": "s", "from": 0, "to": 600, "state": "neutral", "elements": [
        _el("t", "title_card", 40, 200), _el("c", "code_card", 90, 300), _el("n", "notification", 120, 300)]}])
    cues = {c["id"]: c for c in sound_cues(p, {"bed": False})}
    assert (cues["t"]["name"], cues["t"]["inF"]) == ("boom", 40)
    assert (cues["c"]["name"], cues["c"]["inF"]) == ("whoosh", 90)
    assert (cues["n"]["name"], cues["n"]["inF"]) == ("ding", 120)
    assert all(c["kind"] == "ui" and c["gain_db"] == -18 for c in cues.values())


def test_terminal_types_and_diagram_edges_zip():
    from rawcut.explainer.sound import sound_cues
    d = _el("d", "diagram", 100, 400, {"nodes": [{"id": "a"}, {"id": "b"}, {"id": "c"}],
                                      "edges": [{"from": "a", "to": "b", "inF": 150}, {"from": "b", "to": "c"}]})
    t = _el("term", "terminal", 200, 300, enter="type")
    cues = sound_cues(_sprops([{"id": "s", "from": 0, "to": 600, "state": "neutral", "elements": [d, t]}]),
                      {"bed": False})
    typing = next(c for c in cues if c["name"] == "typing")
    assert typing["inF"] == 200 and typing["outF"] == 200 + round(100 * 0.7)
    assert sorted(c["inF"] for c in cues if c["name"] == "zip") == [126, 150]   # default: max(node appear)+6


def test_ambience_spans_visibility():
    from rawcut.explainer.sound import sound_cues
    p = _sprops([{"id": "s", "from": 0, "to": 600, "state": "neutral", "elements": [
        _el("r", "weather", 30, 330, {"kind": "rain"}), _el("tr", "mover", 60, 240, {"vehicle": "train"}),
        _el("city", "place", 0, 600, {"kind": "city"}), _el("f", "weather", 0, 100, {"kind": "fog"})]}])
    cues = {c["id"]: c for c in sound_cues(p, {"bed": False, "ui": False})}
    assert (cues["r"]["name"], cues["r"]["inF"], cues["r"]["outF"], cues["r"]["kind"]) == ("rain", 30, 330, "ambience")
    assert (cues["tr"]["name"], cues["tr"]["inF"], cues["tr"]["outF"]) == ("train", 60, 150)   # arrives after 3 s
    assert cues["city"]["name"] == "traffic" and "f" not in cues
    assert cues["r"]["gain_db"] == -24


def test_bed_follows_scene_state():
    from rawcut.explainer.sound import sound_cues
    p = _sprops([{"id": "a", "from": 0, "to": 200, "state": "problem", "elements": []},
                 {"id": "b", "from": 200, "to": 600, "state": "solution", "elements": []}])
    beds = [c for c in sound_cues(p, {}) if c["kind"] == "bed"]
    assert [(c["name"], c["inF"], c["outF"], c["gain_db"]) for c in beds] == [
        ("bed_problem", 0, 215, -19), ("bed_solution", 200, 600, -19)]       # 0.5 s crossfade overlap


def test_simultaneous_cues_collapse():
    from rawcut.explainer.sound import sound_cues
    els = [_el(f"c{k}", "code_card", 100 + k, 300) for k in range(5)]
    cues = sound_cues(_sprops([{"id": "s", "from": 0, "to": 600, "state": "neutral", "elements": els}]),
                      {"bed": False})
    assert len([c for c in cues if c["name"] == "whoosh"]) == 1


def test_overrides_disable_cues():
    from rawcut.explainer.sound import sound_cues
    els = [_el("t", "title_card", 40, 200, sfx="off"), _el("c", "code_card", 90, 300, sfx="pop"),
           _el("r", "weather", 30, 330, {"kind": "rain"})]
    p = _sprops([{"id": "s", "from": 0, "to": 600, "state": "problem", "elements": els}])
    names = {c["id"]: c["name"] for c in sound_cues(p, {})}
    assert "t" not in names and names["c"] == "pop"
    assert sound_cues(p, {"ui": False, "ambience": False, "bed": False}) == []
    loud = sound_cues(p, {"level": 3})
    assert all(c["gain_db"] in (-15, -21, -16) for c in loud)


def test_compile_carries_sound_settings():
    from rawcut.explainer.compile import compile_explainer
    s = _section(sound={"bed": False, "level": -2})
    s["scenes"][0]["elements"][0]["sfx"] = "off"
    p = compile_explainer(s, WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300)
    assert p["sound"] == {"bed": False, "level": -2} and p["scenes"][0]["elements"][0]["sfx"] == "off"
    bad = _section()
    bad["scenes"][0]["elements"][0]["sfx"] = "kazoo"
    with pytest.raises(StudioError):
        compile_explainer(bad, WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300)


def test_timeline_has_sound_tracks_on_frames(vo_project):
    from rawcut import config as C
    from rawcut import ops
    ws, pf = vo_project
    r = ops.build(ws, P, ws.rel(pf), C.load(ws), compute_reframe=False)
    tl = ops.load_timeline(ws, P, r["version"])[1]
    aud = tl["tracks"]["audio"]
    sfx = [a for a in aud if a["role"] == "sfx"]
    beds = [a for a in aud if a["role"] == "music"]
    assert any(a["tl_in"] == 65 and "boom" in a["path"] for a in sfx)          # title_card "db" on 'database'
    assert [(b["tl_in"], b["tl_out"]) for b in beds] == [(0, round(8.2 * 30) + 15), (round(8.2 * 30), 330)]
    assert all(a["path"].startswith("03_MISC_ASSETS/SFX/_generated/") for a in sfx + beds)
    assert all(not a["duck"] for a in sfx) and all(b["duck"] for b in beds)


def test_sound_off_builds_without_tracks(vo_project):
    from rawcut import config as C
    from rawcut import ops
    from rawcut.jsonio import read_yaml, write_yaml
    ws, pf = vo_project
    plan = read_yaml(pf)
    plan["explainer"]["sound"] = {"ui": False, "ambience": False, "bed": False}
    write_yaml(pf, plan)
    r = ops.build(ws, P, ws.rel(pf), C.load(ws), compute_reframe=False)
    assert [a["role"] for a in ops.load_timeline(ws, P, r["version"])[1]["tracks"]["audio"]] == ["voiceover"]


def test_kit_icons_present():
    from rawcut.explainer.remotion import REMOTION_DIR
    import json
    icons = json.loads((REMOTION_DIR / "src" / "icons" / "icons.json").read_text())
    for n in ["train", "car", "bike", "bus", "truck", "plane", "walker", "city", "office", "shop", "home", "station",
              "school", "factory", "hospital"]:
        assert icons.get(n), n


def test_weather_without_label_has_no_text_and_mover_label_readable():
    from rawcut.explainer.qc import _primary_px
    box = {"x": 0.06, "y": 0.2, "w": 0.81, "h": 0.5}
    assert _primary_px({"type": "weather", "props": {"kind": "rain"}, "box": box}, 1080, 1920) is None
    assert _primary_px({"type": "mover", "props": {"vehicle": "car", "label": "Aman"}, "box": box}, 1080, 1920) >= 28


def test_custom_component_missing_rejected():
    from rawcut.explainer.compile import compile_explainer
    s = _section()
    s["scenes"][0]["elements"][0] = {"id": "x", "type": "custom", "props": {"component": "NoSuchThing"}}
    with pytest.raises(StudioError) as e:
        compile_explainer(s, WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300, project="Expl")
    assert "custom/Expl/NoSuchThing.tsx" in e.value.message


def test_custom_component_key_compiled(tmp_path, monkeypatch):
    from rawcut.explainer import compile as CM
    from rawcut.explainer.compile import compile_explainer
    root = tmp_path / "custom"
    (root / "Expl").mkdir(parents=True)
    (root / "Expl" / "Ferry.tsx").write_text("export default () => null;\n")
    monkeypatch.setattr(CM, "CUSTOM_DIR", root)
    s = _section()
    s["scenes"][0]["elements"][0] = {"id": "x", "type": "custom", "props": {"component": "Ferry", "color": "red"}}
    p = compile_explainer(s, WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300, project="Expl")
    el = p["scenes"][0]["elements"][0]
    assert el["props"]["component_key"] == "custom:Expl/Ferry" and el["props"]["color"] == "red"


# ------------------------------------------------------------------ scene-kit/sound final-review fix pass
def test_custom_component_exact_name_required(tmp_path, monkeypatch):
    """macOS is case-insensitive: ferry.tsx must not satisfy component: Ferry (it would register a different key)."""
    from rawcut.explainer import compile as CM
    from rawcut.explainer.compile import compile_explainer
    (tmp_path / "custom" / "Expl").mkdir(parents=True)
    (tmp_path / "custom" / "Expl" / "ferry.tsx").write_text("export default () => null;\n")
    monkeypatch.setattr(CM, "CUSTOM_DIR", tmp_path / "custom")
    s = _section()
    s["scenes"][0]["elements"][0] = {"id": "x", "type": "custom", "props": {"component": "Ferry"}}
    with pytest.raises(StudioError) as e:
        compile_explainer(s, WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300, project="Expl")
    assert "Ferry.tsx" in e.value.message


def test_custom_index_imports_only_needed_and_quotes_safely(tmp_path, monkeypatch):
    from rawcut.explainer import remotion as RM
    root = tmp_path / "src" / "custom"
    for proj, name, body in (("Rahul's Reel", "Boat", "export default () => null;\n"),
                             ("Other", "Broken", "export default ( => ;\n")):
        (root / proj).mkdir(parents=True)
        (root / proj / f"{name}.tsx").write_text(body)
    monkeypatch.setattr(RM, "REMOTION_DIR", tmp_path)
    keys = RM.write_custom_index({"custom:Rahul's Reel/Boat"})
    idx = (root / "index.ts").read_text()
    assert keys == ["custom:Rahul's Reel/Boat"] and "Broken" not in idx
    assert "\"./Rahul's Reel/Boat\"" in idx and "\"custom:Rahul's Reel/Boat\"" in idx


def test_sound_settings_kept_out_of_picture_props(vo_project):
    from rawcut import config as C
    from rawcut import ops
    from rawcut.jsonio import read_yaml, write_yaml
    ws, pf = vo_project
    a = ops.build(ws, P, ws.rel(pf), C.load(ws), compute_reframe=False)["version"]
    plan = read_yaml(pf)
    plan["explainer"]["sound"] = {"level": -2}
    plan["explainer"]["scenes"][0]["elements"][0]["sfx"] = "off"
    write_yaml(pf, plan)
    b = ops.build(ws, P, ws.rel(pf), C.load(ws), compute_reframe=False)["version"]
    pa = ops.load_timeline(ws, P, a)[1]["tracks"]["video"][0]["props"]
    pb = ops.load_timeline(ws, P, b)[1]["tracks"]["video"][0]["props"]
    assert pa == pb                      # picture identical -> cached video segment reused


def test_bed_crossfades_and_same_state_scenes_merge():
    from rawcut.explainer.sound import sound_cues
    p = _sprops([{"id": "a", "from": 0, "to": 100, "state": "neutral", "elements": []},
                 {"id": "b", "from": 100, "to": 200, "state": "neutral", "elements": []},
                 {"id": "c", "from": 200, "to": 600, "state": "solution", "elements": []}])
    beds = [(c["name"], c["inF"], c["outF"]) for c in sound_cues(p, {}) if c["kind"] == "bed"]
    assert beds == [("bed_neutral", 0, 215), ("bed_solution", 200, 600)]   # overlap 0.5 s = crossfade


def test_continuous_ambience_across_scenes_is_one_cue():
    from rawcut.explainer.sound import sound_cues
    p = _sprops([{"id": "a", "from": 0, "to": 200, "state": "neutral",
                  "elements": [_el("r1", "weather", 0, 200, {"kind": "rain"})]},
                 {"id": "b", "from": 200, "to": 600, "state": "neutral",
                  "elements": [_el("r2", "weather", 200, 600, {"kind": "rain"})]}])
    rain = [(c["inF"], c["outF"]) for c in sound_cues(p, {"bed": False}) if c["name"] == "rain"]
    assert rain == [(0, 600)]


def test_mover_sound_stops_when_vehicle_stops():
    from rawcut.explainer.sound import sound_cues
    p = _sprops([{"id": "s", "from": 0, "to": 600, "state": "neutral", "elements": [
        _el("t", "mover", 60, 400, {"vehicle": "train", "speed": 1}),
        _el("t2", "mover", 60, 400, {"vehicle": "car", "speed": 2}),
        _el("t3", "mover", 60, 400, {"vehicle": "plane", "loop": True})]}])
    c = {x["id"]: (x["inF"], x["outF"]) for x in sound_cues(p, {"bed": False})}
    assert c["t"] == (60, 150) and c["t2"] == (60, 105) and c["t3"] == (60, 400)
