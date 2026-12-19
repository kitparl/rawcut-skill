"""Line up several cameras by sound, choose an angle for every moment and write an ordinary edit plan.

Source time of a camera is `offset + rate * t`, where t is time on the reference recording. The rate term absorbs
the clock drift between two devices (a few frames over a long interview).
"""
from __future__ import annotations

import numpy as np

from . import proc, tools
from .errors import E_MEDIA_DECODE, E_VALIDATION, StudioError
from .ingest import find_asset, ingest
from .jsonio import write_yaml

SR = 8000
HOP = 0.02            # seconds per envelope step
MAX_HOURS = 3
CADENCE = (5.0, 4.0, 6.5, 4.5)


def _audio(path) -> np.ndarray:
    r = proc.run([tools.ffmpeg_path(), "-v", "error", "-nostdin", "-i", path, "-map", "0:a:0", "-ac", 1, "-ar", SR,
                  "-f", "f32le", "-"], timeout=1800)
    x = np.frombuffer(r.stdout, "<f4")
    if len(x) < SR * 5:
        raise StudioError(E_MEDIA_DECODE, f"less than 5 seconds of sound in {path}")
    return x


def levels(x: np.ndarray) -> np.ndarray:
    n = int(SR * HOP)
    frames = x[: len(x) // n * n].reshape(-1, n)
    return 10 * np.log10((frames.astype(np.float64) ** 2).mean(axis=1) + 1e-9)


def _onsets(db: np.ndarray) -> np.ndarray:
    d = np.clip(np.diff(np.maximum(db, np.percentile(db, 20)), prepend=db[0]), 0, 12)
    return (d - d.mean()) / (d.std() + 1e-9)


def _xcorr(a: np.ndarray, b: np.ndarray, whiten: bool = False) -> np.ndarray:
    """Correlation for every lag L where b[i + L] lines up with a[i]. Index 0 is lag -(len(a)-1)."""
    n = 1 << int(np.ceil(np.log2(len(a) + len(b))))
    spec = np.conj(np.fft.rfft(a, n)) * np.fft.rfft(b, n)
    if whiten:
        spec /= np.abs(spec) + 1e-9
    c = np.fft.irfft(spec, n)
    return np.concatenate([c[n - len(a) + 1:], c[: len(b)]])


def align(ref: np.ndarray, cam: np.ndarray) -> dict:
    """Offset and clock rate of `cam` against `ref`, with evidence. Raises when the sounds do not match."""
    a, b = _onsets(levels(ref)), _onsets(levels(cam))
    c = _xcorr(a, b)
    k = int(np.argmax(c))
    coarse = (k - (len(a) - 1)) * HOP
    away = np.abs(np.arange(len(c)) - k) > 0.5 / HOP
    ratio = float(c[k] / max(c[away].max(), 1e-9))
    # refine on loud ten-second windows with phase correlation
    start, end = max(0.0, -coarse), min(len(ref) / SR, len(cam) / SR - coarse)
    win = min(10.0, (end - start) / 2)
    points = []
    if win >= 2:
        for t in np.linspace(start, end - win, 12):
            i, j = int(t * SR), int((t + coarse - 0.1) * SR)
            x, y = ref[i:i + int(win * SR)], cam[max(0, j):max(0, j) + int((win + 0.2) * SR)]
            if len(y) < win * SR * 0.8 or x.std() < 1e-4 or y.std() < 1e-4:
                continue
            g = _xcorr(x, y, whiten=True)
            lags = (np.arange(len(g)) - (len(x) - 1)) / SR + max(0, j) / SR - i / SR
            near = np.abs(lags - coarse) <= 0.08
            seg = g[near]
            if seg.max() > 6 * g.std():
                points.append((t + win / 2, float(lags[near][int(np.argmax(seg))])))
    if ratio < 1.25 and len(points) < 4:
        raise StudioError(E_VALIDATION, "these recordings do not share recognizable sound",
                          "check that the cameras ran at the same time with their microphones on",
                          {"peak_ratio": round(ratio, 2)})
    offset, rate, spread = coarse, 1.0, None
    if len(points) >= 4:
        t, o = np.array(points).T
        keep = np.abs(o - np.median(o)) < 0.05
        if t[keep].size >= 4 and np.ptp(t[keep]) > 60:
            slope, icpt = np.polyfit(t[keep], o[keep], 1)
            if abs(slope) < 5e-4:
                offset, rate = float(icpt), 1 + float(slope)
            else:
                offset = float(np.median(o[keep]))
        else:
            offset = float(np.median(o[keep]))
        spread = float(np.median(np.abs(o[keep] - (offset + (rate - 1) * t[keep]))))
    return {"offset": offset, "rate": rate, "peak_ratio": round(ratio, 2), "windows": len(points),
            "error_ms": None if spread is None else round(spread * 1000, 1)}


def _smooth(x: np.ndarray, seconds: float) -> np.ndarray:
    n = max(1, int(seconds / HOP))
    pad = np.pad(x, (n // 2, n - 1 - n // 2), mode="edge")
    return np.convolve(pad, np.ones(n) / n, mode="valid")


def _loudness(db: np.ndarray, seconds: float) -> np.ndarray:
    """Level over a short window, averaged as energy so the gaps between syllables do not count as silence."""
    x = 10 * np.log10(_smooth(10 ** (db / 10), seconds) + 1e-9)
    return x - np.percentile(x, 95)


def separation(db: np.ndarray) -> float:
    """Share of speech where one microphone is clearly closer than the others."""
    rel = np.stack([_loudness(r, 0.4) for r in db])
    top = np.sort(rel, axis=0)
    speech = top[-1] > -22
    return float(((top[-1] - top[-2]) > 4)[speech].mean()) if speech.any() else 0.0


def by_speaker(db: np.ndarray, min_shot: float, max_shot: float, wide: int | None) -> list[tuple[int, int]]:
    """[(first hop, camera)]: cut to whoever is talking. Short interjections stay on the current angle."""
    people = [i for i in range(len(db)) if i != wide]
    rel = np.stack([_loudness(db[i], 0.4) for i in people])
    best, lead = rel.argmax(axis=0), rel.max(axis=0)
    cuts = [(0, people[int(best[: int(2 / HOP)][lead[: int(2 / HOP)].argmax()])])]
    hold = int(min_shot / HOP)
    look = int(0.8 / HOP)
    i = hold
    while i < len(lead) - hold:
        at, cam = cuts[-1]
        ahead = slice(i, i + look)
        loud = lead[ahead] > -22
        rival = people[int(np.bincount(best[ahead], minlength=len(people)).argmax())]
        if loud.mean() > 0.7 and rival != cam and (best[ahead] == people.index(rival)).mean() > 0.8:
            cuts.append((i, rival))
            i += hold
        elif wide is not None and cam != wide and (i - at) * HOP >= max_shot:
            cuts.append((i, wide))
            i += hold
        else:
            i += 1
    return cuts


def by_cadence(db: np.ndarray, min_shot: float, max_shot: float) -> list[tuple[int, int]]:
    """All cameras hear the same thing: alternate around the main angle, cutting in the quietest nearby moment."""
    quiet = _smooth(db.max(axis=0), 0.12)
    others = list(range(1, len(db))) or [0]
    cuts, i, k = [(0, 0)], 0, 0
    while True:
        want = i + int(np.clip(CADENCE[k % len(CADENCE)], min_shot, max_shot) / HOP)
        lo, hi = max(i + int(min_shot / HOP), want - int(1 / HOP)), want + int(1 / HOP)
        if hi >= len(quiet) - int(min_shot / HOP):
            return cuts
        i = lo + int(quiet[lo:hi].argmin())
        cuts.append((i, others[(k // 2) % len(others)] if k % 2 == 0 else 0))
        k += 1


def make(ws, project: str, cams: list[str], cfg: dict, *, audio: str | None = None, switch: str = "auto",
         wide: int | None = None, min_shot: float = 2.0, max_shot: float = 9.0, profile: str = "vertical") -> dict:
    if not 2 <= len(cams) <= 8:
        raise StudioError(E_VALIDATION, "give 2 to 8 cameras with --cam")
    if not 0.5 <= min_shot < max_shot:
        raise StudioError(E_VALIDATION, "--min-shot must be at least 0.5 and below --max-shot")
    if wide is not None and not 1 <= wide <= len(cams):
        raise StudioError(E_VALIDATION, "--wide is the number of a camera, counted from 1")
    if wide is not None and len(cams) < 3:
        raise StudioError(E_VALIDATION, "--wide needs two other cameras")
    inv = ingest(ws, project)
    items = [find_asset(ws, project, inv, c) for c in cams]
    if len({a["id"] for a in items}) != len(items):
        raise StudioError(E_VALIDATION, "the same recording was given twice")
    recorder = find_asset(ws, project, inv, audio) if audio else None
    for a in items + ([recorder] if recorder else []):
        pr = a.get("probe") or {}
        if not pr.get("audio") or (a is not recorder and not pr.get("video")):
            raise StudioError(E_VALIDATION, f"{a['path']} needs picture and sound" if a is not recorder
                              else f"{a['path']} has no sound")
        if (pr.get("duration") or 0) > MAX_HOURS * 3600:
            raise StudioError(E_VALIDATION, f"{a['path']} is longer than {MAX_HOURS} hours", "split it first")
    sounds = [_audio(ws.abs(a["path"])) for a in items]
    ref = _audio(ws.abs(recorder["path"])) if recorder else sounds[0]
    fits = [{"offset": 0.0, "rate": 1.0, "reference": True} if not recorder and i == 0 else align(ref, s)
            for i, s in enumerate(sounds)]

    fps = float(cfg["render"]["fps"])
    ends = [min(a["probe"]["duration"], len(s) / SR) for a, s in zip(items, sounds)]
    t0 = max([0.0] + [-f["offset"] / f["rate"] for f in fits])
    t1 = min([len(ref) / SR] + [(e - f["offset"]) / f["rate"] for e, f in zip(ends, fits)])
    frames = int((t1 - t0) * fps) - 1
    if frames / fps < max(5, 2 * min_shot):
        raise StudioError(E_VALIDATION, f"the cameras overlap for only {max(0, t1 - t0):.1f} seconds")

    grid = t0 + np.arange(int(frames / fps / HOP)) * HOP
    db = np.stack([np.interp(f["offset"] + f["rate"] * grid, np.arange(len(lv)) * HOP, lv)
                   for f, lv in zip(fits, (levels(s) for s in sounds))])
    people = db if wide is None else np.delete(db, wide - 1, axis=0)
    sep = separation(people)
    mode = switch if switch != "auto" else ("speaker" if sep >= 0.5 else "cadence")
    cuts = by_speaker(db, min_shot, max_shot, None if wide is None else wide - 1) if mode == "speaker" \
        else by_cadence(db, min_shot, max_shot)

    own = mode == "speaker" and recorder is None      # each person is clean only on their own microphone
    loud = [float(np.percentile(r, 95)) for r in db]
    marks = [round(h * HOP * fps) for h, _ in cuts] + [frames]
    video = []
    for k, (_, cam) in enumerate(cuts):
        f, start, n = fits[cam], t0 + marks[k] / fps, marks[k + 1] - marks[k]
        src = f["offset"] + f["rate"] * start
        video.append({"id": f"cam{cam + 1}_{k + 1}", "asset": items[cam]["path"], "in": round(max(0.0, src), 6),
                      "out": round(max(0.0, src) + n / fps, 6), "fit": "fill", "focus": "auto",
                      "audio": {"gain_db": round(float(np.clip(max(loud) - loud[cam], 0, 12)), 1)} if own else "mute",
                      "note": f"camera {cam + 1}: " + ("active speaker" if mode == "speaker" and cam + 1 != wide else
                                                       "wide for a long turn" if mode == "speaker" else "angle change in a pause")})
    plan = {"schema": "rawcut.plan/1", "project": project, "title": f"{project} multicam",
            "intent": "synchronized multicam draft. Review every angle change",
            "output": {"profile": profile, "fps": cfg["render"]["fps"]}, "video": video, "audio": {},
            "assumptions": [f"multicam:{mode} switching from microphone levels, not from faces or meaning"]}
    if not own:
        master = recorder or items[0]
        plan["audio"]["voiceover"] = [{"asset": master["path"], "at": 0, "in": round(t0, 6),
                                       "out": round(t0 + frames / fps, 6)}]
    out = ws.safe_path(ws.project_state_dir(project) / "plans" / "multicam.yaml")
    write_yaml(out, plan)
    return {"plan": ws.rel(out), "mode": mode, "mic_separation": round(sep, 2), "duration": round(frames / fps, 2),
            "shots": len(video), "audio": "each camera's own microphone" if own else (recorder or items[0])["path"],
            "cameras": [dict(camera=i + 1, path=a["path"], **{k: round(v, 6) if isinstance(v, float) else v
                                                             for k, v in f.items()})
                        for i, (a, f) in enumerate(zip(items, fits))]}
