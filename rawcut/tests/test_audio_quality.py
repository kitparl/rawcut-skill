"""Audio quality regressions found by measuring real projects (2026-12): two-mic phase cancellation, pumping
loudness, footage sound on the speech bus, chopped word tails, voice-relative levels, layer balance."""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np
import pytest

from rawcut import proc
from rawcut.tools import ffmpeg_path

SR = 48000


def _wav(path: Path, x: np.ndarray) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    x = x if x.ndim == 2 else x[:, None]
    with wave.open(str(path), "wb") as w:
        w.setnchannels(x.shape[1])
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return path


def _read(path: Path, ch: int = 1) -> np.ndarray:
    out = proc.run([ffmpeg_path(), "-v", "error", "-i", str(path), "-ac", str(ch), "-ar", str(SR), "-f", "f32le", "-"]).stdout
    return np.frombuffer(out, dtype=np.float32)


def _voice(seconds: float, level: float = 0.1, seed: int = 0) -> np.ndarray:
    """Speech-like: broadband noise, syllable-rate amplitude modulation."""
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    f = np.fft.rfftfreq(n, 1 / SR)
    sp = np.fft.rfft(rng.standard_normal(n)) / np.maximum(1, f / 400)
    sp[(f < 120) | (f > 9000)] = 0
    x = np.fft.irfft(sp, n)
    t = np.arange(n) / SR
    return (x / x.std() * level * (0.6 + 0.4 * np.sin(2 * np.pi * 4 * t))).astype(np.float32)


def _db(x: np.ndarray) -> float:
    return float(20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-9))


def _band_db(x: np.ndarray, lo: float, hi: float) -> float:
    s = np.abs(np.fft.rfft(x)) ** 2
    f = np.fft.rfftfreq(len(x), 1 / SR)
    return float(10 * np.log10(s[(f >= lo) & (f < hi)].sum() + 1e-12))


def _two_mic(v: np.ndarray, lag: int = 40) -> np.ndarray:
    return np.stack([0.8 * np.r_[np.zeros(lag, np.float32), v[:-lag]], v], axis=1)


# ------------------------------------------------------------------ 1. mono fold-down
def test_two_mic_voice_is_not_comb_filtered(tmp_path):
    from rawcut.voice.noise import denoise
    v = _voice(6)
    src = _wav(tmp_path / "phone.wav", _two_mic(v))
    denoise(src, tmp_path / "mono.wav", mode="off")
    got = _read(tmp_path / "mono.wav")
    for lo, hi in ((500, 700), (1100, 1300), (1700, 1900)):     # 40-sample delay: nulls at 600, 1800 Hz ...
        assert abs(_band_db(got, lo, hi) - _band_db(v, lo, hi)) < 1.0, (lo, hi)


def test_pick_channel_leaves_normal_audio_alone(tmp_path):
    from rawcut.voice.mono import pick_channel
    v = _voice(4)
    assert pick_channel(_wav(tmp_path / "m.wav", v)) is None
    assert pick_channel(_wav(tmp_path / "c.wav", np.stack([v, 0.9 * v], 1))) is None
    wide = np.stack([_voice(4, seed=1), _voice(4, seed=2)], 1)      # real stereo ambience stays stereo
    assert pick_channel(_wav(tmp_path / "w.wav", wide)) is None
    assert pick_channel(_wav(tmp_path / "d.wav", np.stack([v, v * 0], 1))) == 0     # lav on one side only
    assert pick_channel(_wav(tmp_path / "t.wav", _two_mic(v))) == 1


# ------------------------------------------------------------------ 2. loudness
def test_loudness_gain_is_constant_with_peaks(tmp_path):
    from rawcut.audio import measure, normalize
    v = _voice(20, 0.05)
    v[: 10 * SR] *= 0.75                                    # softer half, louder half: the mix's own dynamics
    v = np.tanh(v / 0.07) * 0.07                            # crest like a compressed voice, not raw noise
    for k in range(1, 20, 3):
        v[k * SR: k * SR + 200] = 0.7                       # peaks that leave no headroom for a plain gain
    src, dst = _wav(tmp_path / "in.wav", v), tmp_path / "out.wav"
    r = normalize(src, dst, {"integrated_lufs": -14, "true_peak_db": -1.0, "lra": 11})
    a, b = _read(src), _read(dst)
    n = int(0.4 * SR)
    g = [_db(b[i: i + n]) - _db(a[i: i + n]) for i in range(0, len(a) - n, n) if np.abs(a[i: i + n]).max() < 0.5]
    assert max(g) - min(g) < 1.0, (min(g), max(g))
    m = measure(dst)
    assert abs(m["integrated_lufs"] + 14) <= 0.5 and m["true_peak_dbfs"] <= -0.8
    assert r["applied"] and r["mode"].startswith("linear")


# ------------------------------------------------------------------ 3-5. buses
class _WS:
    def __init__(self, root): self.root = root
    def abs(self, p): return self.root / p


def _clip(role, path, t0, t1, **kw):
    return dict({"id": path, "role": role, "path": path, "asset_id": path, "src_in_us": 0,
                 "src_out_us": int((t1 - t0) * 1e6), "tl_in": int(t0 * 30), "tl_out": int(t1 * 30), "speed": 1.0,
                 "gain_db": 0.0, "fade_in": 0.01, "fade_out": 0.01}, **kw)


def _tl(clips, seconds, **settings):
    return {"format": {"fps": "30/1", "duration_frames": int(seconds * 30), "sample_rate": SR},
            "audio_settings": settings, "tracks": {"audio": clips}}


def _mix(ws, tl, name="mix.wav"):
    from rawcut.audio import mix_timeline
    out = ws.root / name
    return out, mix_timeline(ws, tl, out)


def test_footage_sound_under_voiceover_does_not_duck_music(tmp_path):
    ws = _WS(tmp_path)
    vo = _voice(10)
    vo[4 * SR:] = 0                                          # the voice stops at 4 s, footage keeps going
    _wav(tmp_path / "vo.wav", vo)
    _wav(tmp_path / "foot.wav", _voice(10, 0.2, seed=5))
    _wav(tmp_path / "mus.wav", 0.1 * np.sin(2 * np.pi * 100 * np.arange(10 * SR) / SR).astype(np.float32))
    tl = _tl([_clip("dialogue", "foot.wav", 0, 10), _clip("voiceover", "vo.wav", 0, 10),
              _clip("music", "mus.wav", 0, 10)], 10)
    stems = {"music": tmp_path / "s_music.wav"}
    from rawcut.audio import build_mix_cmd
    cmd, info = build_mix_cmd(ws, tl, tmp_path / "m.wav", stems=stems)
    proc.run(cmd)
    assert "footage" in info["buses"]
    m = _read(stems["music"])
    assert _db(m[7 * SR: 9 * SR]) - _db(m[1 * SR: 3 * SR]) > 4      # music is back up once the voice stops
    assert abs(_db(m[7 * SR: 9 * SR]) - _db(0.0707 * np.ones(10))) < 1.5


def test_footage_detection_and_override():
    from rawcut.audio import bus_of
    vo = _clip("voiceover", "vo", 0, 10)
    foot, talk = _clip("dialogue", "f", 2, 5), _clip("dialogue", "t", 10, 15)
    assert bus_of(foot, [vo]) == "footage" and bus_of(talk, [vo]) == "speech" and bus_of(vo, [vo]) == "speech"
    assert bus_of(dict(foot, bus="speech"), [vo]) == "speech" and bus_of(dict(talk, bus="footage"), [vo]) == "footage"


def test_levels_are_relative_to_the_voice(tmp_path):
    """A quiet recording and a loud one give the same voice/music balance; a deliberate gain_db is kept."""
    ws = _WS(tmp_path)
    _wav(tmp_path / "mus.wav", _voice(8, 0.05, seed=9))
    gap = {}
    for name, level, gain in (("quiet", 0.02, 0), ("loud", 0.16, 0), ("push", 0.16, 3)):
        _wav(tmp_path / f"{name}.wav", _voice(8, level))
        _, info = _mix(ws, _tl([_clip("voiceover", f"{name}.wav", 0, 8, gain_db=gain),
                                _clip("music", "mus.wav", 0, 8, gain_db=-20)], 8, dialogue_cleanup="none",
                               ducking={"enabled": False}), f"{name}_mix.wav")
        gap[name] = info["balance"]["speech"]["lufs"] - info["balance"]["music"]["lufs"]
    assert abs(gap["quiet"] - gap["loud"]) < 0.6, gap
    assert abs(gap["push"] - gap["loud"] - 3) < 0.6, gap


# ------------------------------------------------------------------ 6. pause cuts follow the audio, not only the ASR
def test_pause_cut_keeps_the_word_tail():
    from rawcut.voice.cuts import Cut, snap_pauses
    db = np.full(300, -56.0)                                 # 10 ms frames
    db[20:118] = -20                                         # word really ends at 1.18 s
    db[248:290] = -20                                        # next word really starts at 2.48 s
    cut = Cut(1, "pause", 1.0, 2.6, "auto")
    (c,) = snap_pauses([cut], db)
    assert 1.18 <= c.start <= 1.30 and 2.38 <= c.end <= 2.48
    assert c.key == cut.key or cut.start == 1.0              # the caller's cut (and its stored key) is not mutated


def test_pause_cut_ignores_isolated_click_and_fillers():
    from rawcut.voice.cuts import Cut, snap_pauses
    db = np.full(300, -56.0)
    db[20:90], db[252:290], db[238:241] = -20, -20, -24      # click 100 ms before the cut end
    (c,) = snap_pauses([Cut(1, "pause", 1.0, 2.41, "auto")], db)
    assert (c.start, c.end) == (1.0, 2.41)
    db[100:130] = -20                                        # an "umm" that has its own cut
    cuts = [Cut(1, "pause", 1.3, 2.4, "auto"), Cut(2, "filler", 0.95, 1.28, "auto")]
    assert [(x.start, x.end) for x in snap_pauses(cuts, db)] == [(1.3, 2.4), (0.95, 1.28)]


# ------------------------------------------------------------------ 7. several takes -> one voice
def test_join_takes(ws):
    from rawcut.audio import measure
    from rawcut.ingest import ingest
    from rawcut.jsonio import write_json
    from rawcut.ops import new_project
    from rawcut.transcribe import all_words, load_transcript
    from rawcut.voice.takes import join_takes
    new_project(ws, "T")
    for k, lv in ((1, 0.03), (2, 0.12)):
        _wav(ws.root / "01_RAW_CLIPS" / "T" / f"{k}.wav", _two_mic(_voice(3, lv, seed=k)))
    inv = ingest(ws, "T")
    ids = [next(a["id"] for a in inv["assets"] if a["path"].endswith(f"/T/{k}.wav")) for k in (1, 2)]
    for i in ids:
        write_json(ws.project_state_dir("T") / "transcripts" / f"{i}.small.json",
                   {"schema": "rawcut.transcript/1", "asset_id": i, "language": "hi", "model": "small",
                    "segments": [{"id": 0, "start": 0.5, "end": 1.0, "text": "ye", "words": [{"w": "ye", "s": 0.5, "e": 1.0, "p": 0.9}]}]})
    r = join_takes(ws, "T", ids)
    assert [w["s"] for w in all_words(load_transcript(ws, "T", r["asset_id"]))] == [0.5, 3.5]
    x = _read(ws.abs(r["asset"]))
    assert abs(len(x) / SR - 6) < 0.02
    assert abs(_db(x[: 3 * SR]) - _db(x[3 * SR:])) < 1.0
    assert (measure(ws.abs(r["asset"]))["true_peak_dbfs"]) <= -0.5
    assert join_takes(ws, "T", ids)["asset_id"] == r["asset_id"]


def test_one_loud_hook_is_not_a_balance_problem(tmp_path):
    ws = _WS(tmp_path)
    foot = _voice(10, 0.008, seed=5)
    foot[: int(1.5 * SR)] *= 20
    _wav(tmp_path / "foot.wav", foot)
    _wav(tmp_path / "vo.wav", _voice(10))
    from rawcut.audio import balance_findings
    _, info = _mix(ws, _tl([_clip("dialogue", "foot.wav", 0, 10), _clip("voiceover", "vo.wav", 0, 10)], 10))
    assert balance_findings(info["balance"]) == [], info["balance"]


# ------------------------------------------------------------------ 8. QC sees the layer balance
@pytest.mark.parametrize("layers,word", [
    ({"music": {"under_voice": 4}}, "music"), ({"music": {"under_voice": 33}}, "inaudible"),
    ({"sfx": {"lufs": -24, "tp": -3}}, "sfx"), ({"footage": {"under_voice": 5}}, "footage")])
def test_balance_findings(layers, word):
    from rawcut.audio import balance_findings
    ok = {"speech": {"lufs": -18, "tp": -5}, "speech_coverage": 0.9, "music": {"under_voice": 19},
          "sfx": {"lufs": -34, "tp": -12}}
    assert balance_findings(ok) == []
    bad = balance_findings(dict(ok, **layers))
    assert len(bad) == 1 and word in bad[0]
    assert balance_findings(dict(ok, speech_coverage=0.1, **layers)) == []       # music-led piece
