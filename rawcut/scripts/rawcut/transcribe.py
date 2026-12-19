"""Transcription adapter (faster-whisper, local). Word timestamps + confidence.

Nothing is uploaded: models run locally. The first use of a model size downloads its
weights from Hugging Face into .studio/cache/models (weights only, no user data sent).
"""
from __future__ import annotations

import re
from pathlib import Path

from .errors import E_TOOL_MISSING, StudioError
from .jsonio import now_iso, read_json, write_json

FILLERS = {
    "en": {"um", "uh", "erm", "er", "hmm", "mm", "ah", "uhm", "umm"},
    "hi": {"अं", "उम्म", "हम्म", "अ"},
}


MODEL_RANK = {"tiny": 0, "base": 1, "small": 2, "medium": 3, "large-v2": 4, "large-v3": 4, "large": 4}
MIN_MODEL = {"hi": "small", "ur": "small", "bn": "small", "ta": "small", "te": "small", "mr": "small"}


def transcription_available() -> bool:
    import importlib.util
    return importlib.util.find_spec("faster_whisper") is not None


def _run_worker(src: str, model: str, language: str | None, models_dir: str, timeout: float = 7200) -> dict:
    """Run faster-whisper in a separate process (keeps PyAV's bundled FFmpeg libs out of the main
    process, which may also load OpenCV's; also frees model memory when done)."""
    import json
    import os
    import sys


    from . import proc
    scripts_dir = str(Path(__file__).resolve().parents[1])
    env = dict(os.environ, PYTHONPATH=scripts_dir + os.pathsep + os.environ.get("PYTHONPATH", ""))
    from . import tools
    from .voice.mono import mono_args
    args = json.dumps({"src": src, "model": model, "language": language, "models_dir": models_dir,
                       "ffmpeg": tools.ffmpeg_path(), "mono": mono_args(Path(src))})
    r = proc.run([sys.executable, "-m", "rawcut.transcribe", args], timeout=timeout, check=False, env=env)
    if r.returncode != 0:
        raise StudioError("E_PROCESS", "transcription worker failed", "see details",
                          {"stderr_tail": r.err.strip().splitlines()[-15:]})
    return json.loads(r.out)


def _worker_main(argv: list[str]) -> int:
    import json
    a = json.loads(argv[0])
    import subprocess

    import numpy as np
    from faster_whisper import WhisperModel
    # decode with our ffmpeg (not PyAV): consistent across PyAV versions and containers
    pcm = subprocess.run([a["ffmpeg"], "-hide_banner", "-v", "error", "-i", a["src"], "-vn", *a["mono"], "-ar", "16000",
                          "-f", "f32le", "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True).stdout
    audio = np.frombuffer(pcm, dtype=np.float32).copy()
    m = WhisperModel(a["model"], device="cpu", compute_type="int8", download_root=a["models_dir"])
    segments, info = m.transcribe(audio, language=a["language"], word_timestamps=True, vad_filter=True,
                                  beam_size=5 if a["model"] not in ("tiny", "base") else 1,
                                  condition_on_previous_text=False)
    segs = []
    for s in segments:
        segs.append({"id": s.id, "start": s.start, "end": s.end, "text": s.text, "avg_logprob": s.avg_logprob,
                     "no_speech_prob": s.no_speech_prob,
                     "words": [{"word": w.word, "start": w.start, "end": w.end, "probability": w.probability}
                               for w in (s.words or [])]})
    print(json.dumps({"language": info.language, "language_probability": info.language_probability,
                      "duration": info.duration, "segments": segs}, ensure_ascii=False))
    return 0


def _norm_word(w: str) -> str:
    return re.sub(r"[^\wऀ-ॿ']+", "", w).lower()


def transcribe_asset(ws, project: str, asset: dict, *, model: str = "base", language: str | None = None,
                     force: bool = False) -> dict:
    tdir = ws.project_state_dir(project) / "transcripts"
    out = tdir / f"{asset['id']}.{model}.json"
    if not force and tdir.is_dir():  # reuse any transcript of this exact media from an equal-or-better model
        for p in sorted(tdir.glob(f"{asset['id']}.*.json")):
            m = p.name.split(".")[1]
            if m == "edited" or MODEL_RANK.get(m, -1) < MODEL_RANK.get(model, 0):
                continue
            cached = read_json(p)
            if cached and cached.get("sha256") == asset["sha256"] and \
                    (language is None or cached.get("language") == language):
                cached["cache_hit"] = True
                return cached
    if not transcription_available():
        raise StudioError(E_TOOL_MISSING, "faster-whisper not installed", "run setup.sh --with-asr")
    import os

    models_dir = Path(os.environ.get("RAWCUT_MODELS_DIR") or ws.cache_dir / "models")
    models_dir.mkdir(parents=True, exist_ok=True)
    src = ws.abs(asset["path"])
    raw = _run_worker(str(src), model, language, str(models_dir))
    notes = ["ASR output: verify names, numbers and low-confidence words before publishing captions"]
    # Evidence-based rule (tested): Whisper tiny/base often write Hindi in Perso-Arabic (Urdu) script,
    # and a Devanagari initial_prompt makes base hallucinate. 'small' and above produce Devanagari.
    if raw["language"] in MIN_MODEL and MODEL_RANK.get(model, 0) < MODEL_RANK[MIN_MODEL[raw["language"]]]:
        up = MIN_MODEL[raw["language"]]
        raw = _run_worker(str(src), up, raw["language"], str(models_dir))
        notes.append(f"model upgraded {model} -> {up} for language {raw['language']} (script accuracy)")
        model = up
        out = ws.project_state_dir(project) / "transcripts" / f"{asset['id']}.{model}.json"
    segs = []
    lang = raw["language"]
    fillers = FILLERS.get(lang, set()) | FILLERS["en"]
    verify = []
    for s in raw["segments"]:
        words = []
        for w in s["words"]:
            text = w["word"].strip()
            rec = {"w": text, "s": round(w["start"], 3), "e": round(w["end"], 3), "p": round(w["probability"], 3)}
            if _norm_word(text) in fillers:
                rec["filler"] = True
            if w["probability"] < 0.5:
                rec["low_confidence"] = True
            if re.search(r"\d", text):
                verify.append({"t": rec["s"], "word": text, "reason": "number"})
            words.append(rec)
        segs.append({"id": s["id"], "start": round(s["start"], 3), "end": round(s["end"], 3), "text": s["text"].strip(),
                     "avg_logprob": round(s["avg_logprob"], 3), "no_speech_prob": round(s["no_speech_prob"], 3),
                     "words": words})
    res = {
        "schema": "rawcut.transcript/1", "asset_id": asset["id"], "path": asset["path"], "sha256": asset["sha256"],
        "engine": "faster-whisper", "model": model, "language": lang,
        "language_probability": round(raw["language_probability"], 3), "duration": round(raw["duration"], 3),
        "transcribed_at": now_iso(), "segments": segs,
        "low_confidence_words": sum(1 for s in segs for w in s["words"] if w.get("low_confidence")),
        "verify": verify,
        "notes": notes,
    }
    full = " ".join(s["text"] for s in segs)
    if lang == "hi" and re.search(r"[؀-ۿ]", full):
        res["script_mismatch"] = "Hindi detected but output contains Perso-Arabic script; use a larger model"
        res["notes"].append(res["script_mismatch"])
    write_json(out, res)
    return res


def load_transcript(ws, project: str, asset_id: str) -> dict | None:
    d = ws.project_state_dir(project) / "transcripts"
    if not d.is_dir():
        return None
    # prefer edited transcript, then largest model
    edited = d / f"{asset_id}.edited.json"
    if edited.exists():
        return read_json(edited)
    order = ["large-v3", "large", "medium", "small", "base", "tiny"]
    for mname in order:
        p = d / f"{asset_id}.{mname}.json"
        if p.exists():
            return read_json(p)
    any_ = sorted(d.glob(f"{asset_id}.*.json"))
    return read_json(any_[0]) if any_ else None


def all_words(tr: dict) -> list[dict]:
    return [w for s in tr.get("segments", []) for w in s.get("words", [])]


if __name__ == "__main__":  # worker entry: python -m rawcut.transcribe '<json args>'
    import sys
    sys.exit(_worker_main(sys.argv[1:]))
