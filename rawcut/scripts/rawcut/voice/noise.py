"""Noise measurement and AI denoise (DeepFilterNet `deep-filter` binary, local, MIT/Apache-2.0).

auto mode applies denoise only to noisy recordings: on clean speech it can sound processed.
"""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

import numpy as np

from .. import proc
from ..config import skill_path
from ..tools import ffmpeg_path
from .mono import mono_args

SR, FRAME = 48000, 2400            # 50 ms frames
NOISY_FLOOR_DB, MIN_SNR_DB = -50.0, 25.0
SETUP_HINT = "install the local AI denoiser with `rawcut/setup.sh --denoise` (DeepFilterNet, ~28 MB)"


def deepfilter_path() -> Path | None:
    p = skill_path("vendor", "deep-filter")
    return p if p.exists() else (Path(shutil.which("deep-filter")) if shutil.which("deep-filter") else None)


def to_wav48(src: Path, dst: Path) -> Path:
    proc.run([ffmpeg_path(), "-v", "error", "-y", "-i", str(src), "-vn", *mono_args(src), "-ar", str(SR), "-c:a",
              "pcm_s16le", str(dst)], timeout=600)
    return dst


def measure_noise(path: Path) -> dict:
    r = proc.run([ffmpeg_path(), "-v", "error", "-i", str(path), "-vn", *mono_args(path), "-ar", str(SR), "-f", "f32le", "-"],
                 timeout=600)
    x = np.frombuffer(r.stdout, dtype=np.float32)
    n = max(1, len(x) // FRAME)
    fr = x[: n * FRAME].reshape(n, FRAME) if len(x) >= FRAME else x.reshape(1, -1)
    db = 20 * np.log10(np.sqrt((fr ** 2).mean(axis=1)) + 1e-9)
    floor, speech = float(np.percentile(db, 10)), float(np.percentile(db, 90))
    snr = speech - floor
    return {"floor_db": round(floor, 1), "speech_db": round(speech, 1), "snr_db": round(snr, 1),
            "noisy": bool(floor > NOISY_FLOOR_DB or snr < MIN_SNR_DB)}


def denoise(src: Path, dst: Path, mode: str = "auto") -> dict:
    """Write a 48 kHz mono WAV to `dst`: denoised when decided, otherwise a plain conversion."""
    if mode not in ("auto", "on", "off"):
        raise ValueError(f"denoise mode {mode!r}")
    noise = measure_noise(src)
    want = mode == "on" or (mode == "auto" and noise["noisy"])
    reason = ("forced on" if mode == "on" else "forced off" if mode == "off" else
              f"noisy (floor {noise['floor_db']} dBFS, SNR {noise['snr_db']} dB)" if noise["noisy"] else
              f"clean recording (floor {noise['floor_db']} dBFS, SNR {noise['snr_db']} dB): left as is")
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    binary = deepfilter_path() if want else None
    if not want or binary is None:
        to_wav48(src, dst)
        return {"applied": False, "engine": None, "reason": reason, "noise": noise,
                "warning": f"AI denoise wanted but not installed: {SETUP_HINT}" if want else None}
    with tempfile.TemporaryDirectory(prefix="rawcut_df_") as td:
        tin = to_wav48(src, Path(td) / "in.wav")
        out_dir = Path(td) / "out"
        out_dir.mkdir()
        proc.run([str(binary), str(tin), "-o", str(out_dir)], timeout=1800)
        produced = out_dir / tin.name
        if not produced.exists():
            outs = list(out_dir.glob("*.wav"))
            if not outs:
                to_wav48(src, dst)
                return {"applied": False, "engine": None, "reason": reason, "noise": noise,
                        "warning": "deep-filter produced no output; recording left as is"}
            produced = outs[0]
        to_wav48(produced, dst)
    return {"applied": True, "engine": "deepfilternet", "reason": reason, "noise": noise, "warning": None}
