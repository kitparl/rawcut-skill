"""ASR integration: local TTS speech -> faster-whisper -> captions mapped through an edit."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

from conftest import mark_tested

pytestmark = [pytest.mark.asr, pytest.mark.integration]


@pytest.mark.skipif(not shutil.which("say"), reason="macOS `say` not available for synthetic speech")
def test_transcribe_and_caption(ws, monkeypatch):
    from rawcut import config as C
    from rawcut import ops
    from rawcut.fixtures import speech, _ff
    from rawcut.jsonio import write_yaml
    from rawcut.transcribe import transcription_available
    if not transcription_available():
        pytest.skip("faster-whisper not installed")
    monkeypatch.setenv("RAWCUT_MODELS_DIR", str(Path.home() / ".cache" / "rawcut" / "models"))
    ops.new_project(ws, "ASR")
    wav = ws.raw_dir("ASR") / "vo.wav"
    assert speech(wav, "Every morning starts with one small ritual. We slow down and breathe.", "Samantha")
    mp4 = ws.raw_dir("ASR") / "talk.mp4"
    _ff("-f", "lavfi", "-i", "color=c=#334455:s=1280x720:r=30", "-i", wav, "-shortest", "-c:v", "libx264",
        "-pix_fmt", "yuv420p", "-c:a", "aac", str(mp4))
    wav.unlink()
    from rawcut.analyze import analyze_project
    from rawcut.ingest import ingest
    ingest(ws, "ASR")
    s = analyze_project(ws, "ASR", level="quick", cfg=C.load(ws), transcribe=True, quality="draft", log=lambda *a: None)
    t = s["transcripts"][0]
    assert t["language"] == "en" and t["words"] >= 8
    plan = {"project": "ASR", "output": {"profile": "vertical"},
            "video": [{"id": "x", "asset": "talk.mp4", "in": 0.4, "out": 3.6}],
            "captions": {"enabled": True, "source": "transcript", "burn_in": True}}
    p = ws.project_state_dir("ASR") / "plans" / "p.yaml"
    write_yaml(p, plan)
    r = ops.build(ws, "ASR", ws.rel(p), C.load(ws), compute_reframe=False, log=lambda *a: None)
    from rawcut.jsonio import read_json
    tl = read_json(ws.abs(r["timeline"]))
    cues = tl["captions"]["cues"]
    assert cues and "morning" in " ".join(c["text"].lower() for c in cues)
    assert all(c["start_frame"] >= 0 for c in cues)            # words before the in-point were dropped/shifted
    mark_tested("faster_whisper", "TTS speech transcribed; captions mapped through the edit")
    mark_tested("macos_say_tts", "synthetic speech fixture")
