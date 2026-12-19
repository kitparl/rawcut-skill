"""Measure transcript word-start error against the audio itself (energy onsets).

Onsets = 10 ms frames whose RMS rises > 6 dB over the preceding 50 ms and is above the noise floor (rising
edges only). For each word, the onset NEAREST its transcript start within ±250 ms is taken (the first one is
often the previous word in connected speech); error = onset - transcript start. Words with no onset in the
window are counted as missed. A verdict needs at least MIN_WORDS measured words and 50% coverage.
"""
from __future__ import annotations

import statistics as st
from pathlib import Path

import numpy as np

from .. import proc
from ..tools import ffmpeg_path
from ..voice.mono import mono_args
from .words import Word

SR, HOP = 16000, 160          # 10 ms frames
WINDOW_S, RISE_DB, PRE_FRAMES = 0.25, 6.0, 5
MIN_WORDS = 20


def _rms_db(audio: Path) -> np.ndarray:
    r = proc.run([ffmpeg_path(), "-v", "error", "-i", str(audio), "-vn", *mono_args(audio), "-ar", str(SR), "-f", "f32le", "-"],
                 timeout=600)
    x = np.frombuffer(r.stdout, dtype=np.float32)
    n = len(x) // HOP
    fr = x[: n * HOP].reshape(n, HOP)
    return 20 * np.log10(np.sqrt((fr ** 2).mean(axis=1)) + 1e-9)


def onsets(db: np.ndarray) -> list[tuple[int, float]]:
    """Rising edges as (frame, rise in dB over the preceding 50 ms)."""
    floor = float(np.percentile(db, 20))
    gate = max(floor + 12.0, -50.0)
    out, prev = [], False
    for f in range(PRE_FRAMES, len(db)):
        rise = float(db[f] - np.mean(db[f - PRE_FRAMES:f]))
        hit = db[f] > gate and rise > RISE_DB
        if hit and not prev:
            # measure the full jump of this edge (it can keep rising for a few frames)
            peak = max(float(db[g] - np.mean(db[f - PRE_FRAMES:f])) for g in range(f, min(len(db), f + 4)))
            out.append((f, peak))
        prev = hit
    return out


DIST_PENALTY_DB = 0.35   # per 10 ms frame away from the transcript start


def nearest_onset(ons, c: int, window: int) -> int | None:
    """Best onset for a word: big jumps (word starts) beat small ones (syllables), nearer beats farther."""
    cands = [(o, 0.0) if isinstance(o, int) else o for o in ons]
    cands = [(o, r) for o, r in cands if abs(o - c) <= window]
    if not cands:
        return None
    return max(cands, key=lambda x: (x[1] - DIST_PENALTY_DB * abs(x[0] - c), -abs(x[0] - c)))[0]


def verdict(res: dict, fps: float) -> str:
    n, total = res["n"], res["n"] + res["missed"]
    if n < MIN_WORDS or n < 0.5 * max(1, total):
        return f"too few words measured ({n} of {total}): no verdict; record a longer take or check by eye"
    two_frames_ms = 2000.0 / fps
    if (res["p90_ms"] or 0) <= two_frames_ms:
        return f"ok: p90 word-time error {res['p90_ms']} ms is within 2 frames ({two_frames_ms:.0f} ms)"
    return f"drift: p90 {res['p90_ms']} ms > 2 frames ({two_frames_ms:.0f} ms): add forced alignment before trusting word sync"


def measure_sync(audio: Path, words: list[Word], fps: float = 30.0) -> dict:
    ons = onsets(_rms_db(audio))
    per, missed = [], 0
    for w in words:
        o = nearest_onset(ons, int(round(w.start * 100)), int(WINDOW_S * 100))
        if o is None:
            missed += 1
            continue
        per.append({"word": w.roman, "start": w.start, "onset": round(o / 100, 3),
                    "error_ms": round((o / 100 - w.start) * 1000, 1)})
    errs = [abs(p["error_ms"]) for p in per]
    res = {"n": len(per), "missed": missed,
           "median_ms": round(st.median(errs), 1) if errs else None,
           "p90_ms": round(sorted(errs)[int(0.9 * (len(errs) - 1))], 1) if errs else None,
           "bias_ms": round(st.median([p["error_ms"] for p in per]), 1) if per else None,
           "per_word": per}
    res["verdict"] = verdict(res, fps)
    return res
