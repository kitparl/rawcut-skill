"""Type packs: font registry, pack selection, caption keyword emphasis (no rendering)."""
from __future__ import annotations

import pytest

from explainer_fixtures import BRAND, F30, WORDS, _section

PACKS4 = ["bold-viral", "clean-creator", "editorial", "hype"]


# ------------------------------------------------------------------ Task 1: fonts + QC coverage
def test_pack_names():
    from rawcut.explainer.typepacks import DEFAULT_PACK, PACK_NAMES
    assert PACK_NAMES == tuple(PACKS4) and DEFAULT_PACK == "clean-creator"


def test_pack_font_files_exist():
    from rawcut.config import skill_path
    from rawcut.explainer.typepacks import PACKS
    for name, p in PACKS.items():
        assert p["fonts"], name
        for f in p["fonts"]:
            assert skill_path("assets", "fonts", *f.split("/")).exists(), (name, f)


@pytest.mark.parametrize("pack", PACKS4)
def test_every_pack_covers_devanagari(pack):
    from rawcut.explainer.qc import _cmap
    from rawcut.explainer.typepacks import PACKS
    from rawcut.config import skill_path
    from rawcut.motion.fonts import cmap_for
    deva = PACKS[pack]["fonts"][-1]                    # last font of a pack is its Devanagari face
    cmap = cmap_for(str(skill_path("assets", "fonts", *deva.split("/"))))
    assert all(ord(c) in cmap for c in "धीरे चलो डेटाबेस" if not c.isspace())
    assert ord("₹") in _cmap("mono-dot", pack)


def test_qc_cmap_is_the_rendered_fonts():
    # the pack replaces the theme's display/body faces: their glyphs must not count (Inter has →, Poppins doesn't)
    from rawcut.config import skill_path
    from rawcut.explainer.qc import _cmap
    from rawcut.motion.fonts import cmap_for
    assert 0x2192 not in cmap_for(str(skill_path("assets", "fonts", "Poppins", "Poppins-SemiBold.ttf")))
    assert 0x2192 not in _cmap("mono-dot", "clean-creator")
    assert ord("A") in _cmap("mono-dot", "clean-creator") and ord("क") in _cmap("mono-dot", "clean-creator")


def test_qc_flags_glyph_missing_from_pack_font():
    from rawcut.explainer.qc import explainer_checks
    from rawcut import config as C
    from rawcut.explainer.compile import compile_explainer
    s = _section()
    s["scenes"][0]["elements"][0]["props"]["text"] = "Client → Server"
    p = compile_explainer(s, WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300)
    x05 = next(c for c in explainer_checks(p, C.load(None)) if c["id"] == "X05")
    assert x05["status"] == "fail" and "→" in str(x05["measured"])


# ------------------------------------------------------------------ Task 2: selection + emphasis
def test_pack_explicit_wins():
    from rawcut.explainer.typepacks import choose_pack
    assert choose_pack({"type_pack": "hype"}, {"type_pack": "editorial"}, ["money"]) == "hype"


def test_pack_series_fallback():
    from rawcut.explainer.typepacks import choose_pack
    assert choose_pack({}, {"type_pack": "editorial"}, ["money"]) == "editorial"


def test_pack_heuristic():
    from rawcut.explainer.typepacks import choose_pack
    assert choose_pack({}, {}, ["Salary ka 50% kahan jaata hai"]) == "bold-viral"
    assert choose_pack({}, {}, ["BREAKING: shocking scam exposed"]) == "hype"
    assert choose_pack({}, {}, ["Ek kahani — history of the zero"]) == "editorial"


def test_pack_defaults_to_clean_creator():
    from rawcut.explainer.typepacks import choose_pack
    assert choose_pack({}, {}, ["race condition in Go"]) == "clean-creator"


@pytest.mark.parametrize("text", ["Software vs Hardware", "Database records explained", "How DNS works: concepts",
                                  "Python f-strings: %d and %s formatting", "Sachin ki kahani", "enrich the antiviral"])
def test_pack_heuristic_ignores_substrings_and_single_hits(text):
    from rawcut.explainer.typepacks import choose_pack
    assert choose_pack({}, {}, [text]) == "clean-creator"


def test_pack_heuristic_skips_code():
    from rawcut.explainer.compile import compile_explainer
    s = _section()
    s["scenes"][0]["elements"][0] = {"id": "db", "type": "code_card", "slot": "center", "in": "word:database",
                                     "props": {"lang": "text", "code": 'printf("50%% news war record scam");'}}
    p = compile_explainer(s, WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300)
    assert p["typePack"] == "clean-creator"


def _cue(*words):
    return [{"inF": 0, "outF": 99, "words": [{"text": w, "inF": i * 5, "outF": i * 5 + 5} for i, w in enumerate(words)]}]


def _ems(cues):
    return [w["text"] for c in cues for w in c["words"] if w.get("em")]


def test_emphasis_marks_number_once():
    from rawcut.explainer.typepacks import mark_emphasis
    assert _ems(mark_emphasis(_cue("90%", "log", "1", "galti"), None, set())) == ["90%"]


def test_emphasis_uses_title_words():
    from rawcut.explainer.typepacks import mark_emphasis
    assert _ems(mark_emphasis(_cue("ye", "Cache", "hai"), None, {"cache"})) == ["Cache"]


def test_emphasis_none_when_no_candidates():
    from rawcut.explainer.typepacks import mark_emphasis
    out = mark_emphasis(_cue("ye", "kya", "hai"), None, {"cache"})
    assert _ems(out) == [] and all("em" not in w for w in out[0]["words"])


def test_explicit_emphasis():
    from rawcut.explainer.typepacks import mark_emphasis
    assert _ems(mark_emphasis(_cue("90%", "log", "Galti"), ["galti"], set())) == ["Galti"]


def test_explicit_emphasis_unknown_word_ignored():
    from rawcut.explainer.typepacks import mark_emphasis
    assert _ems(mark_emphasis(_cue("90%", "log"), ["xyz"], set())) == []


def test_compile_sets_type_pack_and_emphasis():
    from rawcut.explainer.compile import compile_explainer
    p = compile_explainer(_section(type_pack="hype", captions={"style": "karaoke", "emphasis": ["database"]}),
                          WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300)
    assert p["typePack"] == "hype"
    assert [w["text"] for c in p["captions"] for w in c["words"] if w.get("em")] == ["database"]


def test_compile_default_pack():
    from rawcut.explainer.compile import compile_explainer
    p = compile_explainer(_section(), WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300)
    assert p["typePack"] == "clean-creator"


def test_schema_rejects_unknown_pack():
    from rawcut.explainer.compile import validate_section
    assert validate_section(_section(type_pack="comic"))
    assert not validate_section(_section(type_pack="editorial"))


def test_title_word_with_punctuation_is_emphasised():
    from rawcut.explainer.compile import compile_explainer
    s = _section()
    s["scenes"][0]["elements"][0]["props"]["text"] = "What is Cache?"
    p = compile_explainer(s, WORDS, fps=F30, W=1080, H=1920, brand=BRAND, voice_frames=300)
    assert "cache" in [w["text"] for c in p["captions"] for w in c["words"] if w.get("em")]
