"""Timing anchors for explainer scenes/elements -> frame numbers.

Forms: "word:<text>", "word:<multi word phrase>", "word:<text>#<n>" (1-based occurrence), seconds
(number or "mm:ss.ms"), "<id>.start|.end[+/-sec]" for already-resolved scene/element ids.
Ambiguity is an error (never a silent pick); unknown words suggest the closest spoken words.
"""
from __future__ import annotations

import difflib
import re
from fractions import Fraction

from ..errors import E_VALIDATION, StudioError
from ..plan import parse_time
from .words import Word, norm

_ID = re.compile(r"^([\w\-]+)\.(start|end)\s*([+-]\s*[\d.]+)?$")
_NTH = re.compile(r"^(.*?)#(\d+)$")


def _mmss(t: float) -> str:
    m, s = divmod(t, 60)
    return f"{int(m):02d}:{s:06.3f}"


def frame_of(t: float, fps: Fraction) -> int:
    return int(round(t * float(fps)))


def phrase_matches(phrase: str, words: list[Word]) -> list[Word]:
    toks = [norm(t) for t in phrase.split() if norm(t)]
    if not toks:
        return []
    hits = []
    for k in range(len(words) - len(toks) + 1):
        if all(words[k + j].norm == toks[j] for j in range(len(toks))):
            hits.append(words[k])
    return hits


def resolve(spec, *, words: list[Word], fps: Fraction, known: dict[str, tuple[int, int]]) -> int:
    if isinstance(spec, (int, float)) and not isinstance(spec, bool):
        return frame_of(float(spec), fps)
    s = str(spec).strip()
    if s.startswith("word:"):
        phrase = s[5:].strip()
        nth = None
        m = _NTH.match(phrase)
        if m:
            phrase, nth = m.group(1).strip(), int(m.group(2))
        hits = phrase_matches(phrase, words)
        if not hits:
            vocab = sorted({w.norm for w in words})
            close = difflib.get_close_matches(norm(phrase.split()[0]) if phrase.split() else "", vocab, n=3)
            raise StudioError(E_VALIDATION, f"anchor {s!r}: {phrase!r} is not spoken in the voiceover"
                              + (f"; closest: {', '.join(close)}" if close else ""),
                              "check `rawcut words -p <project>` (fix a misheard word with --fix)")
        if nth is None and len(hits) > 1:
            occ = ", ".join(f"#{k + 1} @ {_mmss(w.start)}" for k, w in enumerate(hits))
            raise StudioError(E_VALIDATION, f"anchor {s!r} is ambiguous: {phrase!r} is said {len(hits)} times ({occ})",
                              f"use word:{phrase}#<n>")
        if nth is not None and not 1 <= nth <= len(hits):
            raise StudioError(E_VALIDATION, f"anchor {s!r}: only {len(hits)} occurrence(s) of {phrase!r}")
        return frame_of(hits[(nth or 1) - 1].start, fps)
    m = _ID.match(s)
    if m:
        if m.group(1) not in known:
            raise StudioError(E_VALIDATION, f"anchor {s!r}: unknown id {m.group(1)!r}",
                              f"ids resolved so far: {sorted(known)} (an element can only refer to earlier ones)")
        a, b = known[m.group(1)]
        base = b if m.group(2) == "end" else a
        off = float(m.group(3).replace(" ", "")) if m.group(3) else 0.0
        return base + frame_of(off, fps)
    return frame_of(parse_time(s, "anchor"), fps)
