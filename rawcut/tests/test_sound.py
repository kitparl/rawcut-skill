"""Synthesized, license-free sound library."""
from __future__ import annotations

import numpy as np
import pytest

SR = 48000


def _flatness(x: np.ndarray) -> float:
    sp = np.abs(np.fft.rfft(x[:SR] * np.hanning(min(len(x), SR)))) + 1e-12
    return float(np.exp(np.mean(np.log(sp))) / np.mean(sp))


def test_synth_is_deterministic():
    from rawcut.sound.synth import synth
    assert synth("whoosh", 0.6, seed=3).tobytes() == synth("whoosh", 0.6, seed=3).tobytes()
    assert synth("rain", 2.0, seed=1).tobytes() != synth("rain", 2.0, seed=2).tobytes()


def test_durations_and_peaks():
    from rawcut.sound.synth import NAMES, synth
    assert {"boom", "whoosh", "ding", "typing", "zip", "tick", "pop", "rain", "wind", "train", "engine", "jet",
            "traffic", "bed_neutral", "bed_problem", "bed_solution"} <= set(NAMES)
    for n in NAMES:
        x = synth(n, 1.5)
        assert x.dtype == np.float32 and len(x) == round(1.5 * SR), n
        assert 0.05 < np.abs(x).max() <= 0.9, n


@pytest.mark.parametrize("name", ["boom", "whoosh", "ding", "zip", "pop"])
def test_ui_sounds_have_transient_and_tail(name):
    from rawcut.sound.synth import synth
    x = synth(name, 0.8)
    rms = lambda s: float(np.sqrt(np.mean(s ** 2)))  # noqa: E731
    assert rms(x[: int(0.3 * SR)]) > 3 * rms(x[-int(0.05 * SR):])


def test_rain_is_broadband_and_ding_is_tonal():
    from rawcut.sound.synth import synth
    assert _flatness(synth("rain", 2.0)) > 0.3
    assert _flatness(synth("ding", 1.0)) < 0.1


@pytest.mark.parametrize("name", ["rain", "train", "traffic", "bed_neutral"])
def test_ambience_loops_without_gaps(name):
    from rawcut.sound.synth import synth
    x = synth(name, 30.0)
    win = int(0.02 * SR)
    db = 20 * np.log10(np.sqrt(np.mean(x[: len(x) // win * win].reshape(-1, win) ** 2, axis=1)) + 1e-9)
    assert db.min() > -50, name


def test_ensure_sound_caches(ws):
    from rawcut.sound.synth import ensure_sound
    p = ensure_sound(ws, "ding", 0.7)
    m = p.stat().st_mtime_ns
    assert ensure_sound(ws, "ding", 0.7) == p and p.stat().st_mtime_ns == m
    assert p.parent == ws.root / "03_MISC_ASSETS" / "SFX" / "_generated"


# ------------------------------------------------------------------ Freesound CC0 (stubbed network)
import io  # noqa: E402
import json  # noqa: E402

from rawcut.errors import StudioError  # noqa: E402

CC0 = "http://creativecommons.org/publicdomain/zero/1.0/"
BY = "https://creativecommons.org/licenses/by/4.0/"


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _stub(monkeypatch, results, seen):
    from rawcut.sound import freesound

    def fake(req, timeout=30):
        url = req.full_url if hasattr(req, "full_url") else req
        seen.append(url)
        if "/search/" in url:
            return _Resp(json.dumps({"results": results}).encode())
        return _Resp(b"ID3fake-mp3-bytes")
    monkeypatch.setattr(freesound, "urlopen", fake)


def test_fetch_cc0_only(ws, monkeypatch):
    from rawcut.sound.freesound import fetch
    monkeypatch.setenv("FREESOUND_API_KEY", "SECRET123")
    seen: list = []
    _stub(monkeypatch, [
        {"id": 1, "name": "train horn BY", "username": "a", "license": BY, "duration": 3,
         "url": "https://freesound.org/s/1/", "previews": {"preview-hq-mp3": "https://cdn.freesound.org/1.mp3"}},
        {"id": 2, "name": "train horn", "username": "b", "license": CC0, "duration": 4,
         "url": "https://freesound.org/s/2/", "previews": {"preview-hq-mp3": "https://cdn.freesound.org/2.mp3"}}],
        seen)
    p = fetch(ws, "train horn")
    assert p.name.startswith("2_") and p.parent == ws.root / "03_MISC_ASSETS" / "SFX" / "_cc0"
    prov = json.loads(p.with_suffix(".provenance.json").read_text())
    assert prov["api_terms"] == "non-commercial"
    assert prov["license"] == CC0 and prov["author"] == "b" and prov["query"] == "train horn"
    assert 'license:"Creative Commons 0"' in seen[0].replace("%22", '"').replace("%3A", ":").replace("+", " ")
    assert not any("1.mp3" in u for u in seen)


def test_key_never_written(ws, monkeypatch):
    from rawcut.sound.freesound import fetch
    monkeypatch.setenv("FREESOUND_API_KEY", "SECRET123")
    _stub(monkeypatch, [{"id": 2, "name": "rain", "username": "b", "license": CC0, "duration": 4,
                         "url": "u", "previews": {"preview-hq-mp3": "https://cdn.freesound.org/2.mp3"}}], [])
    p = fetch(ws, "rain")
    assert "SECRET123" not in p.with_suffix(".provenance.json").read_text()


def test_fetch_needs_key(ws, monkeypatch):
    from rawcut.sound.freesound import fetch
    monkeypatch.delenv("FREESOUND_API_KEY", raising=False)
    with pytest.raises(StudioError) as e:
        fetch(ws, "train horn")
    assert "FREESOUND_API_KEY" in e.value.hint


def test_fetch_no_cc0_result(ws, monkeypatch):
    from rawcut.sound.freesound import fetch
    monkeypatch.setenv("FREESOUND_API_KEY", "k")
    _stub(monkeypatch, [{"id": 1, "name": "x", "username": "a", "license": BY, "duration": 3, "url": "u",
                         "previews": {"preview-hq-mp3": "https://cdn.freesound.org/1.mp3"}}], [])
    with pytest.raises(StudioError) as e:
        fetch(ws, "train horn")
    assert "CC0" in e.value.message
