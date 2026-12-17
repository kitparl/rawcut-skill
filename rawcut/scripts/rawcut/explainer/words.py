"""Roman-script word list for a voiceover transcript (Hinglish captions + word anchors).

Pipeline per word: glossary (Devanagari form) -> ITRANS transliteration -> casual-Hinglish simplification,
then stored user corrections. Corrections match by (old normalized text, nearest start within 0.5 s), never by
index, so they survive re-transcription.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from ..config import skill_path
from ..errors import E_NOT_FOUND, E_VALIDATION, StudioError
from ..jsonio import read_yaml, write_yaml
from ..transcribe import all_words, load_transcript

DEVANAGARI = re.compile(r"[ऀ-ॿ]")
CORRECTION_WINDOW_S = 0.5


@dataclass
class Word:
    i: int
    text: str
    roman: str
    norm: str
    start: float
    end: float
    prob: float


def norm(s: str) -> str:
    # strip punctuation/symbols by Unicode category: Devanagari vowel signs and virama are marks, not punctuation
    s = unicodedata.normalize("NFC", s).lower()
    return "".join(ch for ch in s if unicodedata.category(ch)[0] not in "PS").strip()


def _itrans_casual(core: str) -> str:
    from indic_transliteration import sanscript
    t = sanscript.transliterate(core, sanscript.DEVANAGARI, sanscript.ITRANS)
    # drop the inherent final schwa ("kara" -> "kar"); a long final A stays
    if len(t) > 2 and t.endswith("a") and t[-2] not in "aeiouAEIOU":
        t = t[:-1]
    for a, b in (("~N", "n"), (".N", "n"), ("M", "n"), (".h", ""), (".n", "n"), ("~n", "n")):
        t = t.replace(a, b)
    t = t.lower()
    for a, b in (("aa", "a"), ("ii", "i"), ("uu", "u"), ("ee", "e")):
        t = t.replace(a, b)
    return t


def _is_punct(ch: str) -> bool:
    # Devanagari vowel signs are combining marks (\W to `re`), so classify by Unicode category instead
    return unicodedata.category(ch)[0] in "PSZ"


def _split_punct(token: str) -> tuple[str, str, str]:
    a, b = 0, len(token)
    while a < b and _is_punct(token[a]):
        a += 1
    while b > a and _is_punct(token[b - 1]):
        b -= 1
    return token[:a], token[a:b], token[b:]


def to_roman(token: str, glossary: dict[str, str]) -> str:
    if not DEVANAGARI.search(token):
        return token
    lead, core, trail = _split_punct(token)
    if core in glossary:
        return f"{lead}{glossary[core]}{trail}"
    return f"{lead}{_itrans_casual(core)}{trail}"


def load_glossary(ws) -> dict:
    g = dict(read_yaml(skill_path("config", "hinglish_glossary.yaml"), {}) or {})
    g.update(read_yaml(ws.root / "03_MISC_ASSETS" / "glossary.yaml", {}) or {})
    return {str(k): str(v) for k, v in g.items()}


def _fixes_path(ws, project: str):
    return ws.project_state_dir(project) / "explainer" / "word_fixes.yaml"


def _raw_words(ws, project: str, asset_id: str) -> list[Word]:
    tr = load_transcript(ws, project, asset_id)
    if not tr:
        raise StudioError(E_NOT_FOUND, f"no transcript for {asset_id} in {project}",
                          f"run: rawcut analyze -p {project} --transcribe (language hi, model >= small)")
    g = load_glossary(ws)
    out = []
    for i, w in enumerate(all_words(tr)):
        text = str(w["w"]).strip()
        roman = to_roman(text, g)
        out.append(Word(i=i, text=text, roman=roman, norm=norm(roman), start=float(w["s"]), end=float(w["e"]),
                        prob=float(w.get("p", 1.0))))
    return out


FUZZY_MIN = 0.6


def _nearest(words: list[Word], old_norm: str, at: float, *, fuzzy: bool = False) -> Word | None:
    near = [w for w in words if abs(w.start - at) <= CORRECTION_WINDOW_S]
    exact = [w for w in near if w.norm == old_norm]
    if exact:
        return min(exact, key=lambda w: abs(w.start - at))
    if not fuzzy:
        return None
    # a re-transcription may spell the same word differently: accept the most similar word in the window
    import difflib
    scored = [(difflib.SequenceMatcher(None, w.norm, old_norm).ratio(), -abs(w.start - at), w) for w in near]
    scored = [x for x in scored if x[0] >= FUZZY_MIN]
    return max(scored, key=lambda x: (x[0], x[1]))[2] if scored else None


def _apply(words: list[Word], fixes: list[dict], asset_id: str) -> list[dict]:
    unapplied = []
    for fx in fixes:
        if fx.get("asset") != asset_id:
            continue
        w = _nearest(words, fx["old_norm"], float(fx["at"]), fuzzy=True)
        if w:
            w.roman, w.norm = fx["new"], norm(fx["new"])
        else:
            unapplied.append(fx)
    return unapplied


def word_list(ws, project: str, asset_id: str) -> list[Word]:
    words = _raw_words(ws, project, asset_id)
    _apply(words, read_yaml(_fixes_path(ws, project), []) or [], asset_id)
    return words


def unapplied_corrections(ws, project: str, asset_id: str) -> list[dict]:
    """Stored corrections that no longer find their word (reported, never silently dropped)."""
    try:
        words = _raw_words(ws, project, asset_id)
    except StudioError:
        return []
    return _apply(words, read_yaml(_fixes_path(ws, project), []) or [], asset_id)


def add_correction(ws, project: str, asset_id: str, old: str, at: float, new: str) -> None:
    if " " in new.strip():
        raise StudioError(E_VALIDATION, f"correction {new!r} has a space", "one word per correction (anchors match words)")
    words = word_list(ws, project, asset_id)
    w = _nearest(words, norm(old), at)
    if not w:
        raise StudioError(E_VALIDATION, f"no word {old!r} within {CORRECTION_WINDOW_S}s of {at:.2f}s",
                          f"see `rawcut words -p {project}` for exact words and times")
    p = _fixes_path(ws, project)
    fixes = [f for f in (read_yaml(p, []) or []) if not (f.get("asset") == asset_id and f["old_norm"] == norm(old)
                                                          and abs(float(f["at"]) - w.start) < 1e-6)]
    fixes.append({"asset": asset_id, "old_norm": norm(old), "at": round(w.start, 3), "new": new})
    p.parent.mkdir(parents=True, exist_ok=True)
    write_yaml(p, fixes)
