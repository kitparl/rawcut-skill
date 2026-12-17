"""Type packs: font pairing + caption/title animation style, chosen per video from its content.

Mirrors remotion/src/typepacks.ts (the animation side). Here: the font files (for glyph QC), pack selection,
and which caption word gets the keyword highlight.
"""
from __future__ import annotations

import re

# fonts: paths under assets/fonts; the LAST entry is the pack's Devanagari face
PACKS: dict[str, dict] = {
    "bold-viral": {"fonts": ["Montserrat/Montserrat[wght].ttf", "Poppins/Poppins-Bold.ttf"]},
    "clean-creator": {"fonts": ["Poppins/Poppins-SemiBold.ttf"]},
    "editorial": {"fonts": ["Inter/Inter[opsz,wght].ttf", "InstrumentSerif/InstrumentSerif-Italic.ttf",
                            "NotoSerifDevanagari/NotoSerifDevanagari[wdth,wght].ttf"]},
    "hype": {"fonts": ["Anton/Anton-Regular.ttf", "Inter/Inter[opsz,wght].ttf", "Baloo2/Baloo2[wght].ttf"]},
}
PACK_NAMES: tuple[str, ...] = tuple(PACKS)
DEFAULT_PACK = "clean-creator"

# content keywords per tone, matched as whole lower-case tokens; any token with ₹ or % counts for bold-viral.
# A pack wins only with ≥ 2 hits and strictly more than every other pack; otherwise the default stays.
_TONE: dict[str, frozenset[str]] = {
    "hype": frozenset({"breaking", "shocking", "news", "banned", "record", "viral", "war", "scam", "exposed",
                       "khatarnak", "sach"}),
    "bold-viral": frozenset({"money", "paisa", "crore", "lakh", "rich", "salary", "habit", "success", "mindset",
                             "income"}),
    "editorial": frozenset({"story", "history", "kahani", "journey", "once", "itihas", "legend"}),
}
MIN_HITS = 2
_TOKEN = re.compile(r"[\w₹%]+")
_MONEY = re.compile(r"^(₹[\d.,]*\w*|\d[\d.,]*%)$")   # ₹500, ₹2lakh, 50%, 12.5% (not "%d" / "%s")
_NUMERIC = re.compile(r"[\d₹%]")
_STRIP = re.compile(r"^[^\w\u0900-\u097F₹%]+|[^\w\u0900-\u097F₹%]+$")
NO_TONE_TYPES = frozenset({"code_card", "terminal"})   # code is not the video's tone


def choose_pack(section: dict, series: dict, texts: list[str]) -> str:
    """Plan's `type_pack` → series' `type_pack` → content heuristic → clean-creator."""
    for src in (section, series):
        if src.get("type_pack"):
            return str(src["type_pack"])
    hits = dict.fromkeys(_TONE, 0)
    for tok in _TOKEN.findall(" ".join(texts).lower()):
        if _MONEY.match(tok):
            hits["bold-viral"] += 1
        for name, kws in _TONE.items():
            if tok in kws:
                hits[name] += 1
    ranked = sorted(hits.items(), key=lambda kv: -kv[1])
    (best, n), (_, runner) = ranked[0], ranked[1]
    return best if n >= MIN_HITS and n > runner else DEFAULT_PACK


def word_key(t: str) -> str:
    """Lower-case word without surrounding punctuation (Devanagari marks kept)."""
    return _STRIP.sub("", t).lower()


def mark_emphasis(cues: list[dict], explicit: list[str] | None, title_words: set[str]) -> list[dict]:
    """Set `em: True` on at most one word per cue. An explicit list replaces the automatic rules."""
    want = {word_key(w) for w in explicit} if explicit else None
    for c in cues:
        words = c["words"]
        if want is not None:
            pick = next((w for w in words if word_key(w["text"]) in want), None)
        else:
            pick = (next((w for w in words if _NUMERIC.search(w["text"])), None)
                    or next((w for w in words if word_key(w["text"]) in title_words), None))
        if pick is not None:
            pick["em"] = True
    return cues
