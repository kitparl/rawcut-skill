"""Captions: cue building from word timestamps, reading-speed rules, SRT/VTT IO.

Distinguishes:
- accessible captions (faithful to speech; clean-verbatim: um/uh removed by default)
- editorial on-screen text (graphics components; can be shortened — never confuse the two)
"""
from __future__ import annotations

import re

from .motion.fonts import has_devanagari

SENT_END = re.compile(r"[.!?।॥…]$")
CLAUSE_END = re.compile(r"[.!?।॥…,;:—–]$")


def _join(ws: list[dict]) -> str:
    return " ".join(w["w"].strip() for w in ws if w["w"].strip())


def build_cues(words: list[dict], *, max_chars: int = 32, max_lines: int = 2, min_dur: float = 0.8,
               max_dur: float = 5.0, pause_split: float = 0.55, drop_fillers: bool = True) -> list[dict]:
    """words: [{w, s, e, p?, filler?}] in timeline seconds (sorted). Returns cues with seconds."""
    ws = [w for w in words if w["w"].strip() and not (drop_fillers and w.get("filler"))]
    cues: list[list[dict]] = []
    cur: list[dict] = []
    limit = max_chars * max_lines
    for w in ws:
        if cur:
            gap = w["s"] - cur[-1]["e"]
            n = len(_join(cur + [w]))
            dur = w["e"] - cur[0]["s"]
            sentence_break = SENT_END.search(cur[-1]["w"].strip()) and len(_join(cur)) >= max_chars * 0.5
            if gap >= pause_split or sentence_break:
                cues.append(cur)
                cur = []
            elif (n > limit or dur > max_dur) and not (SENT_END.search(w["w"].strip()) and n <= limit * 1.15
                                                       and dur <= max_dur * 1.2):
                # (a sentence-final word may slightly overflow rather than orphan the sentence end)
                # overflow: prefer the last clause boundary (punctuation) over a mid-phrase cut
                k = max((i for i, x in enumerate(cur[:-1]) if CLAUSE_END.search(x["w"].strip())
                         and len(_join(cur[:i + 1])) >= limit * 0.35), default=None)
                if k is not None:
                    cues.append(cur[:k + 1])
                    cur = cur[k + 1:]
                else:
                    cues.append(cur)
                    cur = []
        cur.append(w)
    if cur:
        cues.append(cur)
    out = []
    for i, c in enumerate(cues):
        start = c[0]["s"]
        end = c[-1]["e"]
        nxt = cues[i + 1][0]["s"] if i + 1 < len(cues) else None
        if end - start < min_dur:
            end = start + min_dur
        if nxt is not None and end > nxt - 0.04:
            end = max(c[-1]["e"], nxt - 0.04)
        text = _join(c)
        out.append({"start": round(start, 3), "end": round(end, 3), "text": text,
                    "lines": split_lines(text, max_chars, max_lines), "words": c})
    return out


def split_lines(text: str, max_chars: int, max_lines: int = 2) -> list[str]:
    words = text.split()
    if len(text) <= max_chars or len(words) < 2:
        return [text]
    best, best_score = [text], 1e9
    for k in range(1, len(words)):
        a, b = " ".join(words[:k]), " ".join(words[k:])
        if len(a) > max_chars * 1.15 or len(b) > max_chars * 1.15:
            continue
        score = abs(len(a) - len(b)) + (0 if len(a) <= len(b) + 4 else 3)  # prefer bottom-heavy pyramid
        if score < best_score:
            best, best_score = [a, b], score
    return best[:max_lines]


def check_cues(cues: list[dict], max_cps: float = 20.0) -> list[str]:
    warns = []
    for i, c in enumerate(cues):
        d = c["end"] - c["start"]
        chars = len(c["text"].replace(" ", ""))
        if d <= 0:
            warns.append(f"cue {i}: non-positive duration")
            continue
        cps = chars / d
        lim = max_cps * (0.8 if has_devanagari(c["text"]) else 1.0)
        if cps > lim:
            warns.append(f"cue {i}: reading speed {cps:.1f} cps > {lim:.0f} ({c['text'][:40]!r})")
        if i and c["start"] < cues[i - 1]["end"]:
            warns.append(f"cue {i}: overlaps previous cue")
    return warns


def _tc(t: float, sep: str = ",") -> str:
    t = max(0.0, t)
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def to_srt(cues: list[dict]) -> str:
    out = []
    for i, c in enumerate(cues, 1):
        lines = c.get("lines") or [c["text"]]
        out.append(f"{i}\n{_tc(c['start'])} --> {_tc(c['end'])}\n" + "\n".join(lines) + "\n")
    return "\n".join(out)


def to_vtt(cues: list[dict]) -> str:
    out = ["WEBVTT", ""]
    for c in cues:
        lines = c.get("lines") or [c["text"]]
        out.append(f"{_tc(c['start'], '.')} --> {_tc(c['end'], '.')}\n" + "\n".join(lines) + "\n")
    return "\n".join(out)


_TC = re.compile(r"(\d+):(\d{2}):(\d{2})[,.](\d{1,3})")


def _parse_tc(s: str) -> float:
    m = _TC.search(s)
    if not m:
        raise ValueError(f"bad timecode {s!r}")
    h, mi, se, ms = m.groups()
    return int(h) * 3600 + int(mi) * 60 + int(se) + int(ms.ljust(3, "0")) / 1000


def parse_srt(text: str) -> list[dict]:
    """Parse SRT or VTT text into cues (seconds). Tolerates BOM, CRLF, missing indices."""
    text = text.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")
    cues = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = [l for l in block.split("\n") if l.strip() != ""]
        if not lines or lines[0].strip() == "WEBVTT":
            continue
        idx = next((i for i, l in enumerate(lines) if "-->" in l), None)
        if idx is None:
            continue
        a, b = lines[idx].split("-->")
        body = [re.sub(r"<[^>]+>", "", l).strip() for l in lines[idx + 1:]]
        txt = " ".join(x for x in body if x)
        if not txt:
            continue
        cues.append({"start": _parse_tc(a), "end": _parse_tc(b.strip().split(" ")[0]), "text": txt,
                     "lines": [x for x in body if x]})
    return cues
