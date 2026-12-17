"""Voice cleanup: noise measurement + AI denoise, auto-cut planning, clean-voice build."""
from __future__ import annotations

from pathlib import Path

import pytest

from rawcut import proc
from rawcut.tools import ffmpeg_path


def _ff(*args):
    proc.run([ffmpeg_path(), "-v", "error", "-y", *map(str, args)])


def _tone_with_gaps(out: Path, noise_db: float | None = None) -> Path:
    """1 s tone, 1 s silence, 1 s tone (+ optional pink noise bed)."""
    tone = "sine=f=300:d=1,volume=0.3"
    graph = f"{tone}[a];anullsrc=r=48000:cl=mono,atrim=0:1[s];{tone}[b];[a][s][b]concat=n=3:v=0:a=1[v]"
    if noise_db is None:
        _ff("-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-filter_complex", graph, "-map", "[v]", "-ar", "48000",
            "-ac", "1", "-t", "3", out)
    else:
        amp = 10 ** (noise_db / 20)
        _ff("-f", "lavfi", "-i", f"anoisesrc=c=pink:a={amp}:d=3:r=48000", "-filter_complex",
            f"{graph};[v][0:a]amix=inputs=2:normalize=0[o]", "-map", "[o]", "-ar", "48000", "-ac", "1", "-t", "3", out)
    return out


# ------------------------------------------------------------------ Task 1: noise
def test_measure_noise_clean_vs_noisy(tmp_path):
    from rawcut.voice.noise import measure_noise
    assert measure_noise(_tone_with_gaps(tmp_path / "c.wav"))["noisy"] is False
    n = measure_noise(_tone_with_gaps(tmp_path / "n.wav", noise_db=-28))
    assert n["noisy"] is True and n["floor_db"] > -50


def test_denoise_auto_skips_clean(tmp_path):
    from rawcut.voice.noise import denoise
    r = denoise(_tone_with_gaps(tmp_path / "c.wav"), tmp_path / "out.wav", mode="auto")
    assert r["applied"] is False and (tmp_path / "out.wav").exists() and "clean" in r["reason"]


def test_denoise_missing_binary_warns(tmp_path, monkeypatch):
    from rawcut.voice import noise
    monkeypatch.setattr(noise, "deepfilter_path", lambda: None)
    r = noise.denoise(_tone_with_gaps(tmp_path / "n.wav", noise_db=-28), tmp_path / "out.wav", mode="on")
    assert r["applied"] is False and r["engine"] is None
    assert "setup.sh --denoise" in r["warning"] and (tmp_path / "out.wav").exists()


def test_denoise_reduces_noise(tmp_path):
    from rawcut.voice.noise import deepfilter_path, denoise, measure_noise
    if not deepfilter_path():
        pytest.skip("deep-filter not installed (setup.sh --denoise)")
    src = _tone_with_gaps(tmp_path / "n.wav", noise_db=-28)
    r = denoise(src, tmp_path / "out.wav", mode="on")
    assert r["applied"] and r["engine"] == "deepfilternet"
    assert measure_noise(tmp_path / "out.wav")["floor_db"] <= measure_noise(src)["floor_db"] - 10


# ------------------------------------------------------------------ Task 2: cut planning
def _words(spec):
    """spec: [(text, start, end)]"""
    from rawcut.explainer.words import Word, norm
    return [Word(i=i, text=t, roman=t, norm=norm(t), start=s, end=e, prob=0.9) for i, (t, s, e) in enumerate(spec)]


def test_long_pause_shortened_to_quarter_second():
    from rawcut.voice.cuts import active, plan_cuts
    cuts = plan_cuts(_words([("ye", 0.0, 0.3), ("database", 1.5, 2.0)]), duration=2.5)
    assert [c.kind for c in cuts] == ["pause"] and cuts[0].status == "auto"
    (a, b), = active(cuts)
    assert abs((b - a) - 0.95) < 1e-6 and abs(a - 0.425) < 1e-6


def test_short_pause_kept():
    from rawcut.voice.cuts import plan_cuts
    assert plan_cuts(_words([("ye", 0.0, 0.3), ("hai", 0.8, 1.0)]), duration=1.2) == []


def test_filler_cut_but_matlab_kept():
    from rawcut.voice.cuts import plan_cuts
    cuts = plan_cuts(_words([("ye", 0.0, 0.3), ("umm", 0.4, 0.7), ("matlab", 0.8, 1.1), ("उम्म", 1.2, 1.4),
                             ("hai", 1.5, 1.7)]), duration=2.0)
    assert [(c.kind, c.note) for c in cuts] == [("filler", "umm"), ("filler", "उम्म")]


def test_repeats_are_pending_not_cut():
    from rawcut.voice.cuts import active, plan_cuts
    spec = [("race", 0.0, 0.3), ("condition", 0.3, 0.8), ("tab", 0.9, 1.0), ("hota", 1.0, 1.2), ("hai,", 1.2, 1.4),
            ("race", 1.6, 1.9), ("condition", 1.9, 2.4), ("tab", 2.5, 2.6), ("hota", 2.6, 2.8), ("hai", 2.8, 3.0),
            ("jab", 3.1, 3.3)]
    cuts = plan_cuts(_words(spec), duration=3.5)
    rep = [c for c in cuts if c.kind == "repeat"]
    assert len(rep) == 1 and rep[0].status == "pending"
    assert (rep[0].start, rep[0].end) == (0.0, 1.6)
    assert "race condition tab hota hai" in rep[0].note
    assert active(cuts) == []
    rep[0].status = "approved"
    assert active(cuts) == [(0.0, 1.6)]


def test_far_apart_repeat_ignored():
    from rawcut.voice.cuts import plan_cuts
    spec = [("race", 0.0, 0.3), ("condition", 0.3, 0.8), ("hai", 0.9, 1.0),
            ("race", 9.5, 9.8), ("condition", 9.8, 10.3), ("hai", 10.4, 10.5)]
    assert not [c for c in plan_cuts(_words(spec), duration=11) if c.kind == "repeat"]


def test_cuts_merge_and_never_split_kept_words():
    from rawcut.voice.cuts import active, plan_cuts
    spec = [("ye", 0.0, 0.3), ("um", 1.2, 1.4), ("database", 2.4, 2.9), ("uh", 2.95, 3.1), ("hai", 4.0, 4.2)]
    words = _words(spec)
    rng = active(plan_cuts(words, duration=4.5))
    assert all(b1 < a2 for (_, b1), (a2, _) in zip(rng, rng[1:]))           # merged, non-overlapping
    kept = [w for w in words if w.norm not in ("um", "uh")]
    for w in kept:
        assert not any(a < w.end and w.start < b for a, b in rng), w.roman


# ------------------------------------------------------------------ Task 3: clean voice build
import shutil  # noqa: E402

from rawcut.jsonio import sha256_file, write_json  # noqa: E402

P = "Voice"
SPEC = [("ye", 0.3), ("race", 0.9), ("condition", 1.5), ("hai", 2.3), ("race", 3.0), ("condition", 3.6),
        ("hai", 4.4), ("um", 5.0), ("database", 6.9)]


@pytest.fixture(scope="module")
def placed(tmp_path_factory):
    from explainer_fixtures import placed_speech
    d = tmp_path_factory.mktemp("speech")
    path, spans = placed_speech(d, SPEC)
    if path is None:
        pytest.skip("macOS say unavailable")
    return path, spans


@pytest.fixture
def voice_project(ws, placed):
    from rawcut.ingest import ingest
    from rawcut.ops import new_project
    path, spans = placed
    new_project(ws, P)
    dst = ws.root / "01_RAW_CLIPS" / P / "take1.wav"
    shutil.copyfile(path, dst)
    inv = ingest(ws, P)
    aid = next(a["id"] for a in inv["assets"] if a["path"].endswith("take1.wav"))
    write_json(ws.project_state_dir(P) / "transcripts" / f"{aid}.small.json",
               {"schema": "rawcut.transcript/1", "asset_id": aid, "language": "hi", "model": "small",
                "segments": [{"id": 0, "start": spans[0][1], "end": spans[-1][2], "text": "",
                              "words": [{"w": w, "s": s, "e": e, "p": 0.9} for w, s, e in spans]}]})
    return ws, aid, dst


def _repeat_id(res):
    return next(c["id"] for c in res["cuts"] if c["kind"] == "repeat")


def test_clean_voice_word_timing_within_one_frame(voice_project):
    from rawcut.explainer.sync import _rms_db, nearest_onset, onsets
    from rawcut.explainer.words import word_list
    from rawcut.voice.edit import build_clean_voice
    ws, aid, _ = voice_project
    first = build_clean_voice(ws, P, aid, denoise="off")
    assert first["pending"] == [_repeat_id(first)]
    res = build_clean_voice(ws, P, aid, denoise="off", approve=[_repeat_id(first)])
    words = word_list(ws, P, res["asset_id"])
    assert [w.roman for w in words] == ["ye", "race", "condition", "hai", "database"]
    ons = onsets(_rms_db(ws.abs(res["asset"])))
    for w in words:
        o = nearest_onset(ons, int(round(w.start * 100)), 25)
        assert o is not None and abs(o / 100 - w.start) <= 0.033, (w.roman, w.start, o)
    assert res["removed_s"] > 2.0


def test_no_clicks_at_cuts(voice_project):
    import numpy as np
    from rawcut.voice.edit import build_clean_voice, remap
    ws, aid, _ = voice_project
    r0 = build_clean_voice(ws, P, aid, denoise="off")
    res = build_clean_voice(ws, P, aid, denoise="off", approve=[_repeat_id(r0)])
    out = proc.run([ffmpeg_path(), "-v", "error", "-i", str(ws.abs(res["asset"])), "-f", "f32le", "-ac", "1",
                    "-ar", "48000", "-"]).stdout
    x = np.frombuffer(out, dtype=np.float32)
    for a, b in res["removed"]:
        j = int(round(remap(b - 1e-6 + 1e-3, res["removed"]) * 48000)) if remap(b + 1e-3, res["removed"]) else None
        if j is None:
            continue
        seg = x[max(0, j - 96): j + 96]
        assert np.abs(np.diff(seg)).max() < 0.2


def test_decisions_persist_and_rebuild_is_deterministic(voice_project):
    from rawcut.voice.edit import build_clean_voice
    ws, aid, _ = voice_project
    rid = _repeat_id(build_clean_voice(ws, P, aid, denoise="off"))
    a = build_clean_voice(ws, P, aid, denoise="off", approve=[rid])
    again = build_clean_voice(ws, P, aid, denoise="off")                # no flags: approval remembered
    assert again["asset"] == a["asset"] and again["pending"] == []
    h = sha256_file(ws.abs(a["asset"]))
    ws.abs(a["asset"]).unlink()
    b = build_clean_voice(ws, P, aid, denoise="off")
    assert sha256_file(ws.abs(b["asset"])) == h
    pause = next(c["id"] for c in b["cuts"] if c["kind"] == "pause")
    c = build_clean_voice(ws, P, aid, denoise="off", restore=[pause])
    assert c["asset"] != b["asset"] and c["duration_s"] > b["duration_s"]


def test_corrections_follow_the_clean_voice(voice_project):
    from rawcut.explainer.words import add_correction, word_list
    from rawcut.voice.edit import build_clean_voice
    ws, aid, _ = voice_project
    add_correction(ws, P, aid, old="database", at=6.9, new="DB")
    res = build_clean_voice(ws, P, aid, denoise="off")
    assert "DB" in [w.roman for w in word_list(ws, P, res["asset_id"])]


def test_original_untouched(voice_project):
    from rawcut.voice.edit import build_clean_voice
    ws, aid, src = voice_project
    h = sha256_file(src)
    build_clean_voice(ws, P, aid, denoise="off")
    assert sha256_file(src) == h


def test_voice_cli_lists_pending_repeat(voice_project, capsys):
    from rawcut.cli import main
    ws, aid, _ = voice_project
    assert main(["--workspace", str(ws.root), "voice", "-p", P, "--denoise", "off"]) == 0
    out = capsys.readouterr().out
    assert "said twice" in out and "pending" in out and "--approve" in out
    assert main(["--workspace", str(ws.root), "voice", "-p", P, "--denoise", "off"]) == 0   # source still resolvable
