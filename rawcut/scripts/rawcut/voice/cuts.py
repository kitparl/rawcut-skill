"""Plan cuts for a voiceover from its word timings.

pause   gap > PAUSE_MAX_S shortened to PAUSE_KEEP_S                      (auto)
filler  pure filler sounds (umm, uh, hmm, aa…; never "matlab"/"like")    (auto)
repeat  the same >= 3 words said again within REPEAT_WINDOW_S: the first attempt is cut   (pending: user decides)
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from ..explainer.words import Word, norm

PAUSE_MAX_S, PAUSE_KEEP_S = 0.6, 0.25
FILLER_PAD_S = 0.1
REPEAT_MIN_WORDS, REPEAT_WINDOW_S = 3, 8.0
MERGE_GAP_S = 0.05
FILLERS = {"um", "umm", "uh", "uhh", "uhm", "erm", "er", "hmm", "hm", "mm", "ah", "aa", "aaa",
           "अं", "उम्म", "हम्म", "अ", "आ", "अअ"}
NEVER_CUT = {"matlab", "basically", "like", "so", "toh", "means", "actually"}


@dataclass
class Cut:
    id: int
    kind: str          # pause | filler | repeat
    start: float
    end: float
    status: str        # auto | pending | approved | rejected | restored
    note: str = ""

    @property
    def key(self) -> str:
        return f"{self.kind}@{self.start:.2f}"

    def to_dict(self) -> dict:
        return dict(asdict(self), key=self.key)


def is_filler(w: Word) -> bool:
    n = {norm(w.text), w.norm, re.sub(r"(.)\1+$", r"\1\1", w.norm)}
    return not (n & NEVER_CUT) and bool(n & FILLERS)


def _repeats(words: list[Word]) -> list[Cut]:
    toks = [(w, w.norm) for w in words if not is_filler(w) and w.norm]
    ws, ns = [t[0] for t in toks], [t[1] for t in toks]
    out: list[Cut] = []
    taken_until = -1.0
    for i in range(len(ns)):
        if ws[i].start < taken_until:
            continue
        best = None
        for j in range(i + REPEAT_MIN_WORDS, len(ns)):
            if ws[j].start - ws[i].start > REPEAT_WINDOW_S:
                break
            k = 0
            while i + k < j and j + k < len(ns) and ns[i + k] == ns[j + k]:
                k += 1
            if k >= REPEAT_MIN_WORDS and (best is None or k > best[1]):
                best = (j, k)
        if best:
            j, k = best
            first = " ".join(w.roman for w in ws[i:j])
            again = " ".join(w.roman for w in ws[j:j + k])
            out.append(Cut(0, "repeat", round(ws[i].start, 3), round(ws[j].start, 3), "pending",
                           f'said twice: "{first}" → "{again}" (cut the first?)'))
            taken_until = ws[j].start
    return out


def plan_cuts(words: list[Word], duration: float) -> list[Cut]:
    cuts: list[Cut] = []
    half = PAUSE_KEEP_S / 2
    for a, b in zip(words, words[1:]):
        if b.start - a.end > PAUSE_MAX_S:
            cuts.append(Cut(0, "pause", round(a.end + half, 3), round(b.start - half, 3), "auto",
                            f"{b.start - a.end:.2f}s pause → {PAUSE_KEEP_S}s"))
    for k, w in enumerate(words):
        if not is_filler(w):
            continue
        prev_end = words[k - 1].end if k > 0 else 0.0
        next_start = words[k + 1].start if k + 1 < len(words) else duration
        a = max(prev_end, w.start - FILLER_PAD_S)
        b = min(next_start, w.end + FILLER_PAD_S)
        cuts.append(Cut(0, "filler", round(a, 3), round(b, 3), "auto", norm(w.text) or w.text))
    cuts += _repeats(words)
    cuts.sort(key=lambda c: (c.start, c.kind))
    for n, c in enumerate(cuts, 1):
        c.id = n
    return cuts


def active(cuts: list[Cut]) -> list[tuple[float, float]]:
    """Merged time ranges actually removed: auto + approved cuts."""
    rng = sorted((c.start, c.end) for c in cuts if c.status in ("auto", "approved") and c.end > c.start)
    merged: list[list[float]] = []
    for a, b in rng:
        if merged and a - merged[-1][1] < MERGE_GAP_S:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return [(round(a, 3), round(b, 3)) for a, b in merged]
