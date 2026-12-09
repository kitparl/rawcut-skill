"""Music analysis with numpy only: onsets, tempo, beat grid, energy curve.

Method: log-magnitude spectral flux onset envelope -> tempo by autocorrelation with a
log-normal prior around 120 BPM -> beat tracking by dynamic programming (Ellis 2007).
Outputs are measurements with a confidence value; downbeats are a low-confidence estimate.
"""
from __future__ import annotations

from pathlib import Path

from . import proc, tools
from .errors import StudioError

SR = 22050
HOP = 512
NFFT = 1024


def decode_mono(path: Path, sr: int = SR, max_seconds: float | None = 900):
    import numpy as np
    cmd = [tools.ffmpeg_path(), "-hide_banner", "-v", "error", "-i", str(path)]
    if max_seconds:
        cmd += ["-t", str(max_seconds)]
    cmd += ["-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"]
    r = proc.run(cmd, timeout=600, check=False)
    y = np.frombuffer(r.stdout, dtype=np.float32)
    if y.size < sr // 2:
        raise StudioError("E_MEDIA_DECODE", f"no decodable audio in {Path(path).name}")
    return y


def onset_envelope(y, sr: int = SR):
    import numpy as np
    n = 1 + (len(y) - NFFT) // HOP
    if n < 8:
        raise StudioError("E_VALIDATION", "audio too short for beat analysis")
    idx = np.arange(NFFT)[None, :] + HOP * np.arange(n)[:, None]
    frames = y[idx] * np.hanning(NFFT)[None, :].astype(np.float32)
    mag = np.abs(np.fft.rfft(frames, axis=1))
    logm = np.log1p(1000.0 * mag)
    flux = np.maximum(0.0, np.diff(logm, axis=0)).sum(axis=1)
    onset_contrast = float(np.percentile(flux, 95) / (np.median(flux) + 1e-9))
    flux = np.concatenate([[0.0], flux])
    # remove slow trend, normalize
    k = 16
    if flux.size > 2 * k:
        trend = np.convolve(flux, np.ones(2 * k + 1) / (2 * k + 1), mode="same")
        flux = np.maximum(0.0, flux - trend)
    flux /= (flux.std() + 1e-9)
    rms = np.sqrt((frames ** 2).mean(axis=1))
    onset_envelope.last_contrast = onset_contrast  # type: ignore[attr-defined]
    return flux, rms


def pulse_confidence(env, tempo: float, onset_contrast: float, sr: int = SR) -> tuple[float, float]:
    """Is there a real, regular pulse? Measured on fixtures (2026-12): music contrast ~83 / periodicity ~0.10;
    stationary tones & noise contrast ~1.1-1.2; speech contrast ~4-5 but periodicity ~0.01-0.07.
    Returns (confidence 0..1, periodicity)."""
    import math

    import numpy as np
    fps = sr / HOP
    e = env - env.mean()
    ac = np.correlate(e, e, mode="full")[e.size - 1:]
    ac /= ac[0] + 1e-9
    lag = int(round(60 * fps / tempo))
    per = float(np.mean([ac[k * lag] for k in range(1, 5) if k * lag < ac.size])) if lag > 0 else 0.0
    a = max(0.0, min(1.0, (per - 0.04) / 0.12))
    b = max(0.0, min(1.0, (math.log10(max(onset_contrast, 1e-9)) - 0.3) / 0.7))
    return round(a * b, 3), round(per, 4)


def estimate_tempo(env, sr: int = SR, lo: float = 60, hi: float = 190) -> tuple[float, float]:
    import numpy as np
    fps = sr / HOP
    e = env - env.mean()
    ac = np.correlate(e, e, mode="full")[e.size - 1:]
    ac /= (ac[0] + 1e-9)
    lags = np.arange(ac.size)
    with np.errstate(divide="ignore"):
        bpm = 60.0 * fps / np.maximum(lags, 1)
    valid = (bpm >= lo) & (bpm <= hi)
    prior = np.exp(-0.5 * (np.log2(np.maximum(bpm, 1e-6) / 120.0) / 1.0) ** 2)
    score = np.where(valid, ac * prior, -np.inf)
    lag = int(np.argmax(score))
    # parabolic refinement
    if 1 <= lag < ac.size - 1:
        a, b, c = ac[lag - 1], ac[lag], ac[lag + 1]
        denom = a - 2 * b + c
        shift = 0.5 * (a - c) / denom if denom != 0 else 0.0
    else:
        shift = 0.0
    tempo = 60.0 * fps / (lag + shift)
    conf = float(max(0.0, min(1.0, ac[lag] / (np.abs(ac[valid]).mean() * 4 + 1e-9))))
    return float(tempo), conf


def track_beats(env, tempo: float, sr: int = SR, tightness: float = 100.0):
    import numpy as np
    fps = sr / HOP
    period = 60.0 * fps / tempo
    n = env.size
    score = env.astype(np.float64).copy()
    back = -np.ones(n, dtype=np.int64)
    lo, hi = int(round(period / 2)), int(round(2 * period))
    offsets = np.arange(-hi, -lo + 1)
    penalty = -tightness * (np.log(-offsets / period)) ** 2
    for t in range(n):
        cand = t + offsets
        ok = cand >= 0
        if not ok.any():
            continue
        vals = score[cand[ok]] + penalty[ok]
        j = int(np.argmax(vals))
        if vals[j] > 0:
            score[t] = env[t] + vals[j]
            back[t] = cand[ok][j]
    # pick the last beat among local maxima near the end
    tail = max(1, int(period))
    end = int(np.argmax(score[-tail:])) + n - tail
    beats = [end]
    while back[beats[-1]] >= 0:
        beats.append(int(back[beats[-1]]))
    beats.reverse()
    # trim weak leading beats (before music starts)
    thr = 0.1 * np.median(env[beats]) if beats else 0
    beats = [b for b in beats if env[b] >= thr or b > beats[0]]
    return np.array(beats) / fps


def analyze_beats(path: Path) -> dict:
    import numpy as np
    y = decode_mono(path)
    env, rms = onset_envelope(y)
    contrast = onset_envelope.last_contrast  # type: ignore[attr-defined]
    tempo, ac_peak = estimate_tempo(env)
    conf, periodicity = pulse_confidence(env, tempo, contrast)
    beats = track_beats(env, tempo)
    fps = SR / HOP
    # downbeat phase: which of 4 phases has the most onset energy (low confidence)
    bidx = (beats * fps).astype(int).clip(0, env.size - 1)
    phase_energy = [float(env[bidx[p::4]].sum()) for p in range(4)] if bidx.size >= 8 else [0, 0, 0, 0]
    ph = int(np.argmax(phase_energy))
    # strong onsets (for accents / SFX sync)
    thr = np.percentile(env, 97)
    peaks = [i for i in range(1, env.size - 1) if env[i] > thr and env[i] >= env[i - 1] and env[i] >= env[i + 1]]
    # energy curve per 0.5 s
    win = int(0.5 * fps)
    energy = []
    for i in range(0, rms.size, win):
        v = float(rms[i:i + win].mean()) if rms[i:i + win].size else 0.0
        energy.append([round(i / fps, 2), round(20 * np.log10(v + 1e-9), 1)])
    return {
        "bpm": round(tempo, 2), "tempo_confidence": conf, "periodicity": periodicity,
        "onset_contrast": round(contrast, 2), "reliable_pulse": conf >= 0.3,
        "beats": [round(float(b), 3) for b in beats],
        "downbeats": [round(float(b), 3) for b in beats[ph::4]], "downbeat_confidence": "low",
        "strong_onsets": [round(i / fps, 3) for i in peaks][:400],
        "energy_db_0p5s": energy,
        "duration": round(y.size / SR, 3),
        "method": "spectral-flux + autocorrelation tempo + DP beat tracking (numpy)",
    }


def snap(t: float, beats: list[float], tolerance: float) -> float:
    """Nearest beat to t within tolerance, else t."""
    if not beats:
        return t
    b = min(beats, key=lambda x: abs(x - t))
    return b if abs(b - t) <= tolerance else t
