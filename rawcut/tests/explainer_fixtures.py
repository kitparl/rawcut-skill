"""Shared explainer test fixtures (synthetic words, a tone VO with a hand-written transcript; no ASR)."""
from __future__ import annotations

from fractions import Fraction

from rawcut.jsonio import write_json, write_yaml

P = "Expl"
F30 = Fraction(30)


def _W(spec):
    from rawcut.explainer.words import Word, norm
    return [Word(i=i, text=t, roman=t, norm=norm(t), start=s, end=s + 0.3, prob=0.9) for i, (t, s) in enumerate(spec)]


WORDS = _W([("ye", 0.4), ("race", 1.00), ("condition", 1.35), ("hai", 1.8), ("database", 2.18), ("cache", 3.0),
            ("pe", 3.4), ("do", 4.0), ("orders", 4.3), ("phir", 6.0), ("cache", 7.5), ("solution", 8.2)])
BRAND = {"handle": "@yourhandle", "series": {"default": {"name": "YOUR SERIES", "theme": "neon-hud"}}}


def _section(**kw):
    s = {"series": "default", "episode": 3, "voice": "vo", "captions": {"style": "karaoke"},
         "scenes": [{"id": "s1", "title": "Race condition", "state": "problem",
                     "elements": [{"id": "db", "type": "title_card", "props": {"text": "DB"}, "slot": "center",
                                   "in": "word:database"}]},
                    {"id": "s2", "on": "word:solution", "state": "solution",
                     "elements": [{"id": "t2", "type": "title_card", "props": {"text": "ATOMIC"}}]}]}
    s.update(kw)
    return s


def make_vo_project(ws, *, plan_extra: dict | None = None):
    """A project with an ingested VO file and a hand-written transcript (no ASR)."""
    from rawcut import proc
    from rawcut.ingest import ingest
    from rawcut.ops import new_project
    from rawcut.tools import ffmpeg_path
    new_project(ws, P)
    vo = ws.root / "01_RAW_CLIPS" / P / "vo.wav"
    proc.run([ffmpeg_path(), "-v", "error", "-f", "lavfi", "-i", "sine=f=220:d=10", "-ar", "48000", str(vo)])
    inv = ingest(ws, P)
    aid = next(a["id"] for a in inv["assets"] if a["path"].endswith("vo.wav"))
    segs = [{"id": 0, "start": 0.4, "end": 8.5, "text": "",
             "words": [{"w": w.text, "s": w.start, "e": w.end, "p": 0.9} for w in WORDS]}]
    write_json(ws.project_state_dir(P) / "transcripts" / f"{aid}.small.json",
               {"schema": "rawcut.transcript/1", "asset_id": aid, "language": "hi", "segments": segs})
    plan = {"project": P, "output": {"profile": "vertical", "fps": 30},
            "explainer": _section(voice="01_RAW_CLIPS/Expl/vo.wav"),
            "audio": {"voiceover": [{"asset": "01_RAW_CLIPS/Expl/vo.wav"}]}}
    pf = ws.project_state_dir(P) / "plans" / "explainer.yaml"
    pf.parent.mkdir(parents=True, exist_ok=True)
    plan.update(plan_extra or {})
    write_yaml(pf, plan)
    return ws, pf




def placed_speech(tmp_path, words_at, out_name: str = "vo.wav"):
    """VO with each word spoken (macOS say) starting exactly at a known time (leading silence trimmed).
    Returns (path, [(word, start, end)]) or (None, None) when `say` is unavailable."""
    from rawcut import proc
    from rawcut.fixtures import speech
    from rawcut.probe import probe
    from rawcut.tools import ffmpeg_path
    parts, spans = [], []
    for k, (w, t) in enumerate(words_at):
        raw = speech(tmp_path / f"w{k}.wav", w)
        if raw is None:
            return None, None
        trimmed = tmp_path / f"t{k}.wav"
        proc.run([ffmpeg_path(), "-v", "error", "-y", "-i", str(raw), "-af",
                  "silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0,"
                  "areverse,silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0,areverse",
                  str(trimmed)])
        parts.append((trimmed, t))
        spans.append((w, t, round(t + probe(trimmed)["duration"], 3)))
    out = tmp_path / out_name
    ins = [a for p, _ in parts for a in ("-i", str(p))]
    chains = ";".join(f"[{i}:a]adelay={int(t * 1000)}:all=1[a{i}]" for i, (_, t) in enumerate(parts))
    mix = "".join(f"[a{i}]" for i in range(len(parts))) + f"amix=inputs={len(parts)}:normalize=0:duration=longest[o]"
    proc.run([ffmpeg_path(), "-v", "error", "-y", *ins, "-filter_complex", f"{chains};{mix}", "-map", "[o]",
              "-ar", "48000", "-ac", "1", str(out)])
    return out, spans
