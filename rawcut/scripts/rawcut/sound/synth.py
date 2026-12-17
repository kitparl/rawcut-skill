"""License-free sound library: every sound is synthesized here (original work, no third-party samples).

Deterministic: synth(name, duration, seed) returns identical samples for identical arguments.
Ambience and beds are loop-seamless (rendered 1 s long, tail crossfaded into the head).
"""
from __future__ import annotations

import wave
import zlib
from pathlib import Path

import numpy as np

SYNTH_VERSION = 1
SR = 48000
UI = ("boom", "whoosh", "ding", "typing", "zip", "tick", "pop")
AMBIENCE = ("rain", "wind", "train", "engine", "jet", "traffic")
BEDS = ("bed_neutral", "bed_problem", "bed_solution")
NAMES = UI + AMBIENCE + BEDS
LOOPED = set(AMBIENCE) | set(BEDS)


# ------------------------------------------------------------------ building blocks
def _rng(name: str, seed: int) -> np.random.Generator:
    return np.random.default_rng(zlib.crc32(f"{name}:{seed}".encode()))


def _t(n: int) -> np.ndarray:
    return np.arange(n, dtype=np.float64) / SR


def _band(noise: np.ndarray, lo: float, hi: float, tilt: float = 0.0) -> np.ndarray:
    """FFT band-limit (+ spectral tilt in dB/octave around 1 kHz)."""
    sp = np.fft.rfft(noise)
    f = np.fft.rfftfreq(len(noise), 1 / SR)
    mask = ((f >= lo) & (f <= hi)).astype(float)
    if tilt:
        mask *= (np.maximum(f, 20) / 1000.0) ** (tilt / 6.02)
    return np.fft.irfft(sp * mask, n=len(noise))


def _env(n: int, attack: float, decay: float) -> np.ndarray:
    t = _t(n)
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    return a * np.exp(-np.maximum(t - attack, 0) / max(decay, 1e-4))


def _sweep(n: int, f0: float, f1: float) -> np.ndarray:
    t = _t(n)
    dur = max(t[-1], 1e-6) if n > 1 else 1e-6
    k = np.log(f1 / f0) / dur
    return np.sin(2 * np.pi * f0 * (np.exp(k * t) - 1) / k)


def _click(rng, n: int, at: int, length: int, lo: float, hi: float, amp: float) -> np.ndarray:
    out = np.zeros(n)
    if at >= n:
        return out
    m = min(length, n - at)
    burst = _band(rng.standard_normal(max(m, 64)), lo, hi)[:m] * np.exp(-np.arange(m) / (m / 5 + 1))
    out[at:at + m] = burst / (np.abs(burst).max() + 1e-9) * amp
    return out


def _chord(n: int, freqs: list[float], rng, trem_hz: float = 0.13, bright: float = 0.25) -> np.ndarray:
    t = _t(n)
    x = np.zeros(n)
    for k, f in enumerate(freqs):
        det = 1 + (rng.random() - 0.5) * 0.004
        ph = rng.random() * 2 * np.pi
        x += np.sin(2 * np.pi * f * det * t + ph) + bright * np.sin(2 * np.pi * 2 * f * det * t + ph) / (k + 1)
    lfo = 0.85 + 0.15 * np.sin(2 * np.pi * trem_hz * t + rng.random() * 6.28)
    return x * lfo


# ------------------------------------------------------------------ recipes
def _render(name: str, n: int, rng) -> np.ndarray:
    t = _t(n)
    if name == "boom":
        x = _sweep(n, 95, 42) * _env(n, 0.004, 0.32) + _band(rng.standard_normal(n), 30, 400) * _env(n, 0.002, 0.05)
    elif name == "whoosh":
        lo = _band(rng.standard_normal(n), 300, 1500) * (1 - np.clip(t / 0.35, 0, 1))
        hi = _band(rng.standard_normal(n), 1500, 6000) * np.clip(t / 0.35, 0, 1)
        x = (lo + hi) * _env(n, 0.12, 0.12)
    elif name == "ding":
        x = (np.sin(2 * np.pi * 1760 * t) + 0.45 * np.sin(2 * np.pi * 2640 * t)
             + 0.2 * np.sin(2 * np.pi * 3520 * t)) * _env(n, 0.003, 0.35)
    elif name == "typing":
        x = np.zeros(n)
        pos = int(0.02 * SR)
        while pos < n:
            x += _click(rng, n, pos, int(0.006 * SR), 1500, 7000, 0.6 + 0.4 * rng.random())
            pos += int((0.05 + 0.09 * rng.random()) * SR)
    elif name == "zip":
        x = (_sweep(n, 400, 2200) * 0.5 + _band(rng.standard_normal(n), 1200, 6000)) * _env(n, 0.01, 0.07)
    elif name == "tick":
        x = np.zeros(n)
        for k, pos in enumerate(range(0, n, int(0.06 * SR))):
            x += _click(rng, n, pos, int(0.004 * SR), 2500, 8000, 0.9 * (0.97 ** k))
    elif name == "pop":
        x = _sweep(n, 700, 280) * _env(n, 0.002, 0.05) + _click(rng, n, 0, int(0.003 * SR), 1000, 6000, 0.5)
    elif name == "rain":
        bed = _band(rng.standard_normal(n), 250, 20000, tilt=-1.0)
        drops = np.zeros(n)
        for pos in rng.integers(0, n, size=int(n / SR * 40)):
            drops += _click(rng, n, int(pos), int(0.003 * SR), 2000, 9000, 0.6 * rng.random())
        x = bed / (np.abs(bed).max() + 1e-9) + drops * 0.5
    elif name == "wind":
        bed = _band(rng.standard_normal(n), 60, 900, tilt=-3)
        x = bed * (0.65 + 0.35 * np.sin(2 * np.pi * 0.21 * t + rng.random() * 6) * np.sin(2 * np.pi * 0.07 * t))
    elif name == "train":
        rumble = _band(rng.standard_normal(n), 25, 220)
        rumble /= np.abs(rumble).max() + 1e-9
        clacks = np.zeros(n)
        pos = int(0.1 * SR)
        while pos < n:
            for off in (0, int(0.11 * SR)):
                clacks += _click(rng, n, pos + off, int(0.012 * SR), 300, 3000, 0.8)
            pos += int(0.62 * SR)
        x = rumble * 0.7 + clacks * 0.6
    elif name == "engine":
        f = 52 * (1 + 0.03 * np.sin(2 * np.pi * 0.3 * t))
        ph = 2 * np.pi * np.cumsum(f) / SR
        x = sum(np.sin(h * ph) / h for h in range(1, 9)) + 0.3 * _band(rng.standard_normal(n), 40, 600)
    elif name == "jet":
        x = _band(rng.standard_normal(n), 80, 5000, tilt=-2) * (0.7 + 0.3 * np.sin(2 * np.pi * 0.11 * t))
    elif name == "traffic":
        bed = _band(rng.standard_normal(n), 30, 1200, tilt=-3)
        bed /= np.abs(bed).max() + 1e-9
        passes = np.zeros(n)
        for c in rng.integers(0, n, size=max(1, int(n / SR / 4))):
            w = int(3 * SR)
            seg = _band(rng.standard_normal(w), 80, 2500) * np.hanning(w)
            a, b = int(c), min(n, int(c) + w)
            passes[a:b] += seg[: b - a] / (np.abs(seg).max() + 1e-9)
        x = bed * 0.8 + passes * 0.4
    elif name == "bed_neutral":
        x = _chord(n, [110.0, 164.81, 220.0, 277.18, 329.63], rng)           # A, E, A, C#, E: open, calm
    elif name == "bed_problem":
        x = _chord(n, [98.0, 146.83, 185.0, 233.08], rng, trem_hz=0.35)      # G, D, F#, Bb: unresolved, tense
    elif name == "bed_solution":
        x = _chord(n, [130.81, 196.0, 261.63, 329.63, 392.0], rng, bright=0.4)  # C major, bright
    else:
        raise ValueError(f"unknown sound {name!r}; known: {', '.join(NAMES)}")
    return np.asarray(x, dtype=np.float64)


def synth(name: str, duration: float, seed: int = 0, sr: int = SR) -> np.ndarray:
    if sr != SR:
        raise ValueError("synth renders at 48 kHz")
    n = max(1, int(round(duration * SR)))
    rng = _rng(name, seed)
    if name in LOOPED:
        F = int(min(1.0, duration / 2) * SR)
        x = _render(name, n + F, rng)
        y = x[:n].copy()
        if F > 0:
            ramp = np.linspace(0, 1, F)
            y[:F] = x[:F] * ramp + x[n:n + F] * (1 - ramp)   # tail flows into head: seamless loop
    else:
        y = _render(name, n, rng)
        fade = min(int(0.004 * SR), n // 4)
        if fade:
            y[-fade:] *= np.linspace(1, 0, fade)
    peak = np.abs(y).max()
    return (y / peak * 0.8 if peak > 0 else y).astype(np.float32)


def ensure_sound(ws, name: str, duration: float, seed: int = 0) -> Path:
    """Render (once) into the shared SFX library: 03_MISC_ASSETS/SFX/_generated/<name>_<ms>_<key>.wav."""
    from ..jsonio import sha256_obj
    ms = int(round(duration * 1000))
    key = sha256_obj({"name": name, "ms": ms, "seed": seed, "v": SYNTH_VERSION})[:8]
    out = ws.shared_misc_dir("SFX") / "_generated" / f"{name}_{ms}_{key}.wav"
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(synth(name, ms / 1000, seed), -1, 1) * 32767).astype("<i2").tobytes()
    tmp = out.with_name(f".{out.name}.tmp")
    with wave.open(str(tmp), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm)
    tmp.replace(out)
    return out
