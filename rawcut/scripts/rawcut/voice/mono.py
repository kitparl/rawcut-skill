"""Fold a stereo voice recording to mono without phase cancellation.

Phones record one voice with two microphones a few centimetres apart. The two channels carry the same speech up to
~1 ms apart, so a plain L+R fold-down comb-filters it (measured on real takes: 7-10 dB lost between 500 Hz and
2 kHz, the range that carries intelligibility). When that would happen, use the better channel alone.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np

from .. import proc
from ..tools import ffmpeg_path

SR = 48000
ANALYZE_S = 120
MAX_LAG = 144                # 3 ms
SAME_SOURCE_CORR = 0.5       # below this the channels are different sounds (real stereo), not two mics on one voice
MAX_LOSS_DB = 1.5            # worst speech band, fold-down vs the average channel power
DEAD_DB = 12.0               # one channel this much quieter: the voice is only on the other one
BANDS = ((500, 1000), (1000, 2000), (2000, 4000), (4000, 8000))
AUDIBLE_DB = 30.0            # ignore bands this far below the strongest one
CLIP, MAX_CLIPPED = 0.985, 50


def _band_power(x: np.ndarray) -> np.ndarray:
    n = 4096
    k = len(x) // n
    s = (np.abs(np.fft.rfft(x[: k * n].reshape(k, n) * np.hanning(n), axis=1)) ** 2).mean(axis=0)
    f = np.fft.rfftfreq(n, 1 / SR)
    return np.array([s[(f >= a) & (f < b)].sum() for a, b in BANDS]) + 1e-12


@lru_cache(maxsize=256)
def _pick(path: str, _mtime_ns: int, _size: int) -> int | None:
    from ..probe import probe
    if ((probe(Path(path)) or {}).get("audio") or {}).get("channels") != 2:
        return None
    r = proc.run([ffmpeg_path(), "-v", "error", "-i", path, "-vn", "-t", str(ANALYZE_S), "-ar", str(SR), "-f", "f32le",
                  "-"], timeout=600)
    x = np.frombuffer(r.stdout, dtype=np.float32)
    x = x[: len(x) // 2 * 2].reshape(-1, 2)
    if len(x) < 8192:
        return None
    lr = x[:, 0], x[:, 1]
    e = [float((c.astype(np.float64) ** 2).sum()) + 1e-12 for c in lr]
    if max(e) < 1e-6:
        return None
    if abs(10 * np.log10(e[0] / e[1])) > DEAD_DB:
        return int(e[1] > e[0])
    n = 1 << int(np.ceil(np.log2(len(x) + MAX_LAG)))
    c = np.fft.irfft(np.fft.rfft(lr[0], n) * np.conj(np.fft.rfft(lr[1], n)), n)
    corr = np.abs(np.r_[c[-MAX_LAG:], c[: MAX_LAG + 1]]).max() / np.sqrt(e[0] * e[1])
    if corr < SAME_SOURCE_CORR:
        return None
    p = [_band_power(ch) for ch in lr]
    avg = (p[0] + p[1]) / 2
    loss = 10 * np.log10(avg / _band_power((lr[0] + lr[1]) / 2))
    if loss[avg > avg.max() / 10 ** (AUDIBLE_DB / 10)].max() <= MAX_LOSS_DB:
        return None
    best = int(p[1].sum() > p[0].sum())
    clipped = [int((np.abs(ch) >= CLIP).sum()) for ch in lr]
    if clipped[best] > MAX_CLIPPED and clipped[1 - best] < clipped[best] / 4:
        best = 1 - best
    return best


def pick_channel(path: Path) -> int | None:
    """Channel index to use alone, or None when an ordinary fold-down (or leaving it stereo) is safe."""
    st = Path(path).stat()
    return _pick(str(path), st.st_mtime_ns, st.st_size)


def mono_args(path: Path) -> list[str]:
    """ffmpeg output options that fold `path` to mono safely."""
    ch = pick_channel(path)
    return ["-ac", "1"] if ch is None else ["-af", f"pan=mono|c0=c{ch}"]
