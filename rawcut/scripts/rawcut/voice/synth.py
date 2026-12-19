"""Local neural narration and dubbing (Kokoro-82M, Apache-2.0). Stock voices only, no cloning. Nothing is uploaded."""
from __future__ import annotations

import json
import re
import tempfile
import wave
from pathlib import Path

import numpy as np

from .. import proc
from ..captions import parse_srt
from ..config import skill_path
from ..errors import E_EXISTS, E_PROCESS, E_TOOL_MISSING, E_VALIDATION, StudioError
from ..jsonio import now_iso, sha256_obj, write_json

RATE = 24000
VOICES = {"hi": ["hf_alpha", "hf_beta", "hm_omega", "hm_psi"],
          "en": ["af_heart", "af_bella", "af_nicole", "am_michael", "am_fenrir", "am_puck",
                 "bf_emma", "bf_isabella", "bm_george", "bm_fable"]}
ESPEAK = {"h": "hi", "a": "en-us", "b": "en-gb"}
MAX_SPEED = 1.3          # faster than this sounds rushed
GAP_S = 0.06             # minimum silence between dubbed lines
DEVANAGARI = re.compile(r"[\u0900-\u097F]")


def _paths() -> tuple[Path, Path, Path]:
    return (skill_path("vendor", "envs", "voice", "bin", "python"), skill_path("vendor", "kokoro", "model.onnx"),
            skill_path("vendor", "kokoro", "voices.bin"))


def available() -> bool:
    return all(p.is_file() for p in _paths())


def pick_voice(text: str, voice: str | None) -> str:
    known = VOICES["hi"] + VOICES["en"]
    if voice is None:
        return "hf_alpha" if DEVANAGARI.search(text) else "af_heart"
    if voice not in known:
        raise StudioError(E_VALIDATION, f"unknown voice {voice!r}", "Hindi: " + ", ".join(VOICES["hi"]) +
                          " · English: " + ", ".join(VOICES["en"]))
    if voice[0] == "h" and not DEVANAGARI.search(text):
        raise StudioError(E_VALIDATION, "Hindi voices need Hindi words in Devanagari",
                          "write यह डेटाबेस है, not 'yeh database hai'. English terms inside the sentence are fine")
    if voice[0] != "h" and DEVANAGARI.search(text):
        raise StudioError(E_VALIDATION, f"{voice} is an English voice", "use " + ", ".join(VOICES["hi"]))
    return voice


def spoken(text: str, voice: str) -> str:
    """Say currency amounts in order (the phonemizer drops the rupee sign)."""
    unit = "रुपये" if voice[0] == "h" else "rupees"
    text = re.sub(r"₹\s*(\d[\d,]*(?:\.\d+)?)", lambda m: m[1].replace(",", "") + " " + unit, text)
    return re.sub(r"\s+", " ", text).strip()


def _speak(jobs: list[dict]) -> list[dict]:
    if not available():
        raise StudioError(E_TOOL_MISSING, "local voices are not installed", "run setup.sh --voice")
    python, model, voices = _paths()
    spec = {"model": str(model), "voices": str(voices),
            "jobs": [dict(j, text=spoken(j["text"], j["voice"]), lang=ESPEAK[j["voice"][0]], out=str(j["out"]))
                     for j in jobs]}
    r = proc.run([python, skill_path("scripts", "workers", "kokoro_worker.py")],
                 input_bytes=json.dumps(spec, ensure_ascii=False).encode(), timeout=1800)
    line = next((x for x in r.out.splitlines() if x.startswith("RESULT ")), None)
    if line is None:
        raise StudioError(E_PROCESS, "speech worker returned nothing", details={"stderr": r.err[-800:]})
    return json.loads(line[7:])


def _read(path: Path) -> np.ndarray:
    with wave.open(str(path)) as f:
        return np.frombuffer(f.readframes(f.getnframes()), "<i2").astype(np.float32) / 32768


def _write(path: Path, x: np.ndarray) -> None:
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def _target(ws, project: str, kind: str, spec: dict) -> Path:
    folder = ws.safe_path(ws.misc_dir(project) / "Voiceovers")
    folder.mkdir(parents=True, exist_ok=True)
    out = ws.safe_path(folder / f"{kind}-{spec['voice']}-{sha256_obj(spec)[:12]}.wav")
    if out.exists():
        raise StudioError(E_EXISTS, f"already exists: {ws.rel(out)}", "use that file, or change the text, voice or speed")
    return out


def _provenance(out: Path, spec: dict, **extra) -> None:
    write_json(Path(str(out) + ".provenance.json"), dict(
        synthetic=True, engine="kokoro", source="kokoro", model="Kokoro-82M v1.0", created=now_iso(),
        license="Synthetic speech (Kokoro-82M, Apache-2.0)", license_url="https://huggingface.co/hexgrad/Kokoro-82M",
        commercial_use=True, attribution_required=False, author="rawcut", **spec, **extra,
        restrictions="Synthetic narration. Disclose it where the platform asks for it."))


def _speed(speed: float) -> float:
    if not 0.7 <= speed <= MAX_SPEED:
        raise StudioError(E_VALIDATION, f"speed must be between 0.7 and {MAX_SPEED}")
    return speed


def narrate(ws, project: str, text: str, *, voice: str | None = None, speed: float = 1.0) -> dict:
    text = text.strip()
    if not text or len(text) > 20000:
        raise StudioError(E_VALIDATION, "use 1 to 20,000 characters of narration")
    voice = pick_voice(text, voice)
    spec = {"text": text, "voice": voice, "speed": _speed(speed)}
    out = _target(ws, project, "narration", spec)
    with tempfile.TemporaryDirectory(dir=out.parent) as td:
        tmp = Path(td) / "a.wav"
        got = _speak([dict(spec, out=tmp)])[0]
        tmp.replace(out)
    _provenance(out, spec)
    return {"path": ws.rel(out), "voice": voice, "seconds": round(got["seconds"], 2), "synthetic": True}


def sentences(cues: list[dict], max_gap: float = 0.35, max_chars: int = 220) -> list[dict]:
    """Join subtitle fragments of one sentence. The voice is weak on very short lines and breaks between them."""
    out: list[dict] = []
    for c in sorted(cues, key=lambda c: c["start"]):
        prev = out[-1] if out else None
        if prev and c["start"] - prev["end"] <= max_gap and not re.search(r"[.!?।…]['\"”’)]*$", prev["text"]) \
                and len(prev["text"]) + len(c["text"]) < max_chars:
            prev.update(end=max(prev["end"], c["end"]), text=prev["text"] + " " + c["text"])
        else:
            out.append({k: c[k] for k in ("start", "end", "text")})
    return out


def schedule(lines: list[dict], lengths: list[float]) -> list[float]:
    """Start of every line: its own cue time, or as soon as the previous line has finished."""
    starts, free = [], 0.0
    for line, n in zip(lines, lengths):
        at = max(line["start"], free)
        starts.append(at)
        free = at + n + GAP_S
    return starts


def dub(ws, project: str, srt: str, *, voice: str | None = None) -> dict:
    """Translated, timed subtitles -> one voice track aligned to the original timeline."""
    src = ws.safe_path(srt, must_exist=True)
    cues = parse_srt(src.read_text(encoding="utf-8-sig"))
    lines = sentences(cues)
    if not lines or any(c["end"] <= c["start"] for c in lines):
        raise StudioError(E_VALIDATION, "the SRT has no usable timed lines")
    voice = pick_voice(" ".join(c["text"] for c in lines), voice)
    spec = {"lines": lines, "voice": voice}
    out = _target(ws, project, "dub", spec)
    with tempfile.TemporaryDirectory(dir=out.parent) as td:
        wavs = [Path(td) / f"{i}.wav" for i in range(len(lines))]
        first = _speak([{"text": c["text"], "voice": voice, "speed": 1.0, "out": w} for c, w in zip(lines, wavs)])
        rooms = [(lines[i + 1]["start"] - GAP_S if i + 1 < len(lines) else c["end"] + 0.5) - c["start"]
                 for i, c in enumerate(lines)]
        speeds = [min(MAX_SPEED, max(1.0, got["seconds"] / max(room, 0.1))) for got, room in zip(first, rooms)]
        redo = [i for i, s in enumerate(speeds) if s > 1.02]
        if redo:
            _speak([{"text": lines[i]["text"], "voice": voice, "speed": round(speeds[i], 3), "out": wavs[i]} for i in redo])
        audio = [_read(w) for w in wavs]
        starts = schedule(lines, [len(a) / RATE for a in audio])
        track = np.zeros(int(max(s * RATE + len(a) for s, a in zip(starts, audio))) + RATE // 4, np.float32)
        for s, a in zip(starts, audio):
            k = int(s * RATE)
            track[k:k + len(a)] += a
        tmp = Path(td) / "dub.wav"
        _write(tmp, track)
        tmp.replace(out)
    late = [{"line": i + 1, "text": c["text"][:80], "late_s": round(s - c["start"], 2)}
            for i, (c, s) in enumerate(zip(lines, starts)) if s - c["start"] > 0.15]
    _provenance(out, {"voice": voice}, subtitles=ws.rel(src))
    return {"path": ws.rel(out), "voice": voice, "lines": len(lines), "seconds": round(len(track) / RATE, 2),
            "sped_up": len(redo), "late": late, "synthetic": True}
