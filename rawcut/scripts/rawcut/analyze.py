"""Footage intelligence: measured analysis of media (not filename guessing).

Everything here is measurement or heuristic, and is labelled as such in the output.
Visual *understanding* (what is in a shot) is done by Claude looking at the contact
sheets this module produces — never claimed by this code.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import __version__, proc, tools
from .errors import StudioError
from .jsonio import now_iso, read_json, write_json

ANALYSIS_VERSION = 3

try:
    import numpy as np
except Exception:  # pragma: no cover
    np = None


# ---------------------------------------------------------------- detectors
_RE_SCD = re.compile(r"lavfi\.scd\.score:\s*([\d.]+),\s*lavfi\.scd\.time:\s*([\d.]+)")
_RE_BLACK = re.compile(r"black_start:([\d.]+)\s+black_end:([\d.]+)")
_RE_FRZ_S = re.compile(r"freeze_start:\s*([\d.]+)")
_RE_FRZ_E = re.compile(r"freeze_end:\s*([\d.]+)")
_RE_SIL_S = re.compile(r"silence_start:\s*(-?[\d.]+)")
_RE_SIL_E = re.compile(r"silence_end:\s*([\d.]+)")
_RE_I = re.compile(r"I:\s*(-?[\d.]+|-inf)\s*LUFS")
_RE_LRA = re.compile(r"LRA:\s*([\d.]+)\s*LU")
_RE_TP = re.compile(r"Peak:\s*(-?[\d.]+|-inf)\s*dBFS")


def _f(x: str) -> float | None:
    try:
        return float(x)
    except ValueError:
        return None


def detect_events(path: Path, *, has_video: bool, has_audio: bool, duration: float | None, cfg: dict,
                  start: float | None = None, end: float | None = None) -> dict:
    """One ffmpeg pass: scene cuts, black, freeze, silence, loudness (EBU R128)."""
    a = cfg["analysis"]
    cmd = [tools.ffmpeg_path(), "-hide_banner", "-nostats", "-v", "info"]
    if start:
        cmd += ["-ss", f"{start:.3f}"]
    if end:
        cmd += ["-to", f"{end:.3f}"] if not start else ["-t", f"{end - start:.3f}"]
    cmd += ["-i", str(path)]
    if has_video:
        vf = (f"scale=320:-2,blackdetect=d={a['black']['min_duration']}:pix_th={a['black']['pix_threshold']},"
              f"freezedetect=n={a['freeze']['noise']}:d={a['freeze']['min_duration']},"
              f"scdet=threshold={a['scene_threshold']}")
        cmd += ["-map", "0:v:0", "-vf", vf, "-f", "null", "-"]
    if has_audio:
        af = (f"silencedetect=n={a['silence']['noise_db']}dB:d={a['silence']['min_duration']},"
              f"ebur128=peak=true:framelog=verbose")
        cmd += ["-map", "0:a:0", "-af", af, "-f", "null", "-"]
    timeout = max(120, (duration or 60) * 2)
    r = proc.run(cmd, timeout=timeout, check=False)
    log = r.err
    off = start or 0.0
    ev: dict = {"scenes": [], "black": [], "freeze": [], "silence": [], "loudness": None,
                "decode_errors": [l for l in log.splitlines() if "error" in l.lower() and "Parsed_" not in l][:5]}
    for m in _RE_SCD.finditer(log):
        ev["scenes"].append({"t": round(float(m.group(2)) + off, 3), "score": float(m.group(1))})
    for m in _RE_BLACK.finditer(log):
        ev["black"].append([round(float(m.group(1)) + off, 3), round(float(m.group(2)) + off, 3)])
    fs = [float(x) + off for x in _RE_FRZ_S.findall(log)]
    fe = [float(x) + off for x in _RE_FRZ_E.findall(log)]
    end_t = (end if end else duration) or 0.0
    for i, s in enumerate(fs):
        ev["freeze"].append([round(s, 3), round(fe[i] if i < len(fe) else end_t, 3)])
    ss = [max(0.0, float(x)) + off for x in _RE_SIL_S.findall(log)]
    se = [float(x) + off for x in _RE_SIL_E.findall(log)]
    for i, s in enumerate(ss):
        ev["silence"].append([round(s, 3), round(se[i] if i < len(se) else end_t, 3)])
    if has_audio:
        I, LRA, TP = _RE_I.findall(log), _RE_LRA.findall(log), _RE_TP.findall(log)
        ev["loudness"] = {
            "integrated_lufs": _f(I[-1]) if I else None,
            "lra_lu": _f(LRA[-1]) if LRA else None,
            "true_peak_dbfs": _f(TP[-1]) if TP else None,
        }
    return ev


def check_vfr(path: Path, seconds: float = 20) -> dict:
    """Measure frame-interval regularity from packet timestamps (not just header fields)."""
    r = proc.run([tools.ffprobe_path(), "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time",
                  "-read_intervals", f"%+{seconds}", "-of", "csv=p=0", str(path)], timeout=120, check=False)
    ts = sorted(t for t in (_f(x.strip().strip(",")) for x in r.out.splitlines()) if t is not None)
    if len(ts) < 10:
        return {"measured": False}
    d = [b - a for a, b in zip(ts, ts[1:]) if b > a]
    if not d:
        return {"measured": False}
    mean = sum(d) / len(d)
    var = sum((x - mean) ** 2 for x in d) / len(d)
    cv = (var ** 0.5) / mean if mean else 0
    return {"measured": True, "mean_interval": round(mean, 6), "cv": round(cv, 4), "vfr": cv > 0.02,
            "effective_fps": round(1 / mean, 3) if mean else None}


# ---------------------------------------------------------------- frame sampling
def sample_rate_for(duration: float, cfg: dict, level: str) -> float:
    sf = cfg["analysis"]["sample_fps"]
    if duration < 60:
        r = sf["short"]
    elif duration < 600:
        r = sf["medium"]
    elif duration < 3600:
        r = sf["long"]
    else:
        r = sf["very_long"]
    if level == "deep":
        r *= 2
    if level == "quick":
        r = min(r, 0.5)
    # bound total samples to keep memory/time predictable
    return max(0.02, min(r, 1500.0 / max(duration, 1.0)))


def sample_frames(path: Path, rate: float, width: int, height: int, *, start: float | None = None,
                  duration: float | None = None, timeout: float = 1800):
    """Decode frames at `rate` fps scaled to width x height RGB24. Returns (times, uint8 array N,H,W,3)."""
    if np is None:
        raise StudioError("E_TOOL_MISSING", "numpy required for frame analysis", "run setup.sh")
    cmd = [tools.ffmpeg_path(), "-hide_banner", "-v", "error"]
    if start:
        cmd += ["-ss", f"{start:.3f}"]
    cmd += ["-i", str(path)]
    if duration:
        cmd += ["-t", f"{duration:.3f}"]
    cmd += ["-vf", f"fps={rate:.6f},scale={width}:{height}:flags=area,format=rgb24", "-f", "rawvideo", "-"]
    r = proc.run(cmd, timeout=timeout, check=False)
    fsz = width * height * 3
    n = len(r.stdout) // fsz
    arr = np.frombuffer(r.stdout[: n * fsz], dtype=np.uint8).reshape(n, height, width, 3) if n else \
        np.zeros((0, height, width, 3), np.uint8)
    off = start or 0.0
    times = [round(off + i / rate, 3) for i in range(n)]
    return times, arr


def _luma(rgb):
    f = rgb.astype(np.float32)
    return 0.2126 * f[..., 0] + 0.7152 * f[..., 1] + 0.0722 * f[..., 2]


def frame_metrics(rgb, prev_y=None) -> tuple[dict, "np.ndarray"]:
    y = _luma(rgb)
    lap = (-4 * y[1:-1, 1:-1] + y[:-2, 1:-1] + y[2:, 1:-1] + y[1:-1, :-2] + y[1:-1, 2:])
    mx = rgb.max(axis=2).astype(np.float32)
    mn = rgb.min(axis=2).astype(np.float32)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1), 0)
    gx = np.abs(np.diff(y, axis=1))
    col_energy = gx.sum(axis=0)
    cx = float((col_energy * np.arange(col_energy.size)).sum() / max(col_energy.sum(), 1e-6) / max(col_energy.size, 1))
    m = {
        "luma": round(float(y.mean()), 2),
        "contrast": round(float(y.std()), 2),
        "p2": round(float(np.percentile(y, 2)), 1),
        "p98": round(float(np.percentile(y, 98)), 1),
        "clip_hi": round(float((y > 250).mean()), 4),
        "clip_lo": round(float((y < 6).mean()), 4),
        "sat": round(float(sat.mean()), 4),
        "sharp": round(float(lap.var()), 2),
        "motion": round(float(np.abs(y - prev_y).mean()), 3) if prev_y is not None and prev_y.shape == y.shape else None,
        "edge_cx": round(cx, 4),
    }
    return m, y


_face_cascade = None


def detect_faces(rgb) -> list[list[float]] | None:
    """Haar-cascade face boxes [x,y,w,h] normalized; None if OpenCV is unavailable. Detection only."""
    global _face_cascade
    try:
        import cv2  # type: ignore
    except Exception:
        return None
    if _face_cascade is False:
        return None
    if _face_cascade is None:
        if not hasattr(cv2, "CascadeClassifier"):  # OpenCV 5 removed Haar cascades; pin opencv<5
            _face_cascade = False
            return None
        _face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    h, w = gray.shape
    faces = _face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(max(12, w // 20),) * 2)
    return [[round(x / w, 4), round(y / h, 4), round(fw / w, 4), round(fh / h, 4)] for (x, y, fw, fh) in faces]


# ---------------------------------------------------------------- shots & scoring
def _overlap(a0, a1, ranges) -> float:
    return sum(max(0.0, min(a1, e) - max(a0, s)) for s, e in ranges)


def build_shots(duration: float, events: dict, samples: list[dict], min_len: float = 0.25) -> list[dict]:
    cuts = sorted(s["t"] for s in events.get("scenes", []) if 0 < s["t"] < duration)
    bounds = [0.0]
    for c in cuts:
        if c - bounds[-1] >= min_len:
            bounds.append(c)
    if duration - bounds[-1] < min_len and len(bounds) > 1:
        bounds.pop()
    bounds.append(duration)
    sharp_vals = sorted(s["sharp"] for s in samples if s.get("sharp") is not None)
    sharp_med = sharp_vals[len(sharp_vals) // 2] if sharp_vals else None
    shots = []
    for i, (s, e) in enumerate(zip(bounds, bounds[1:])):
        inside = [x for x in samples if s <= x["t"] < e]
        if not inside and samples:
            mid = (s + e) / 2
            inside = [min(samples, key=lambda x: abs(x["t"] - mid))]
        shot = {"index": i, "start": round(s, 3), "end": round(e, 3), "duration": round(e - s, 3)}
        if inside:
            def avg(k):
                pool = inside
                if k == "motion" and len(inside) > 1:  # first sample's diff spans the cut: not motion
                    pool = inside[1:]
                elif k == "motion" and i > 0:
                    return None
                v = [x[k] for x in pool if x.get(k) is not None]
                return round(sum(v) / len(v), 4) if v else None
            for k in ("luma", "contrast", "sat", "sharp", "clip_hi", "clip_lo", "motion", "edge_cx"):
                shot[k] = avg(k)
            fl = [x for x in inside if x.get("faces") is not None]
            if fl:
                withf = [x for x in fl if x["faces"]]
                shot["face_ratio"] = round(len(withf) / len(fl), 3)
                if withf:
                    cxs = [max(f, key=lambda b: b[2] * b[3]) for f in (x["faces"] for x in withf)]
                    shot["face_cx"] = round(sum(b[0] + b[2] / 2 for b in cxs) / len(cxs), 4)
        shot.update(score_shot(shot, events, sharp_med))
        shots.append(shot)
    return shots


def score_shot(shot: dict, events: dict, sharp_med: float | None) -> dict:
    """Heuristic usability/interest score in [0,1] with human-readable reasons."""
    reasons, flags = [], []
    s, e, d = shot["start"], shot["end"], shot["duration"]
    tech = 1.0
    black = _overlap(s, e, events.get("black", []))
    frz = _overlap(s, e, events.get("freeze", []))
    if d > 0 and black / d > 0.5:
        tech = 0.0
        flags.append("mostly_black")
    if d > 0 and frz / d > 0.6:
        tech -= 0.35
        flags.append("frozen_or_static")
    luma = shot.get("luma")
    if luma is not None:
        if luma < 35:
            tech -= 0.3
            flags.append("underexposed")
        elif luma > 225:
            tech -= 0.3
            flags.append("overexposed")
    if (shot.get("clip_hi") or 0) > 0.12:
        tech -= 0.15
        flags.append("clipped_highlights")
    if shot.get("sharp") is not None and sharp_med:
        rel = shot["sharp"] / max(sharp_med, 1e-6)
        if rel < 0.35 or shot["sharp"] < 8:
            tech -= 0.3
            flags.append("soft_or_blurry")
    if d < 0.6:
        tech -= 0.15
        flags.append("very_short")
    tech = max(0.0, min(1.0, tech))
    contrast = min(1.0, (shot.get("contrast") or 0) / 64.0)
    sat = min(1.0, (shot.get("sat") or 0) / 0.45)
    mot = shot.get("motion")
    motion_score = 0.5 if mot is None else (min(1.0, mot / 12.0) if mot < 25 else max(0.2, 1.0 - (mot - 25) / 40))
    if mot is not None and mot > 35:
        flags.append("very_high_motion_or_shake")
    interest = 0.4 * contrast + 0.3 * sat + 0.3 * motion_score
    human = shot.get("face_ratio")
    if human is not None:
        score = 0.45 * tech + 0.35 * interest + 0.2 * human
        if human > 0.5:
            reasons.append("faces present")
    else:
        score = 0.55 * tech + 0.45 * interest
    if tech > 0.85:
        reasons.append("technically clean")
    if interest > 0.6:
        reasons.append("visually active/contrasty")
    return {"score": round(score, 3), "tech": round(tech, 3), "interest": round(interest, 3),
            "flags": flags, "reasons": reasons, "score_basis": "heuristic"}


# ---------------------------------------------------------------- images: contact sheets, waveforms
def _font(size: int):
    from PIL import ImageFont
    from .paths import SKILL_DIR
    p = SKILL_DIR / "assets" / "fonts" / "Inter" / "Inter[opsz,wght].ttf"
    try:
        f = ImageFont.truetype(str(p), size)
        try:
            f.set_variation_by_axes([14, 600])
        except Exception:
            pass
        return f
    except Exception:
        return ImageFont.load_default()


def fmt_tc(t: float) -> str:
    m, s = divmod(max(0.0, t), 60)
    return f"{int(m):02d}:{s:05.2f}"


def contact_sheet(tiles: list, labels: list[str], out: Path, cols: int = 4, tile_h: int = 180,
                  title: str | None = None) -> Path:
    """tiles: list of HxWx3 uint8 arrays or PIL images."""
    from PIL import Image, ImageDraw
    ims = []
    for t in tiles:
        im = t if hasattr(t, "size") and not hasattr(t, "shape") else Image.fromarray(t)
        w = max(1, round(im.width * tile_h / im.height))
        ims.append(im.convert("RGB").resize((w, tile_h), Image.LANCZOS))
    if not ims:
        raise StudioError("E_VALIDATION", "no frames for contact sheet")
    tw = max(i.width for i in ims)
    label_h = 26
    head = 40 if title else 0
    rows = (len(ims) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (tw + 8) + 8, head + rows * (tile_h + label_h + 8) + 8), (18, 18, 20))
    d = ImageDraw.Draw(sheet)
    f = _font(15)
    if title:
        d.text((10, 10), title, font=_font(18), fill=(235, 235, 235))
    for i, (im, lab) in enumerate(zip(ims, labels)):
        r, c = divmod(i, cols)
        x = 8 + c * (tw + 8) + (tw - im.width) // 2
        y = head + 8 + r * (tile_h + label_h + 8)
        sheet.paste(im, (x, y))
        d.text((8 + c * (tw + 8), y + tile_h + 4), lab, font=f, fill=(200, 200, 205))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=88)
    return out


def waveform_png(path: Path, out: Path, size: str = "1600x240", color: str = "#7fd0ff") -> Path | None:
    out.parent.mkdir(parents=True, exist_ok=True)
    r = proc.run([tools.ffmpeg_path(), "-hide_banner", "-v", "error", "-y", "-i", str(path), "-filter_complex",
                  f"aformat=channel_layouts=mono,showwavespic=s={size}:colors={color}", "-frames:v", "1", str(out)],
                 timeout=300, check=False)
    return out if r.returncode == 0 and out.exists() else None


# ---------------------------------------------------------------- per-asset analysis
def analyze_asset(ws, project: str, asset: dict, *, level: str, cfg: dict, force: bool = False,
                  start: float | None = None, end: float | None = None) -> dict:
    out_dir = ws.project_state_dir(project) / "analysis"
    suffix = f"_{start:.0f}-{end:.0f}" if (start is not None or end is not None) else ""
    out_path = out_dir / f"{asset['id']}{suffix}.json"
    cached = read_json(out_path)
    if (cached and not force and cached.get("analysis_version") == ANALYSIS_VERSION
            and cached.get("sha256") == asset["sha256"] and _level_rank(cached.get("level")) >= _level_rank(level)):
        cached["cache_hit"] = True
        return cached
    p = asset.get("probe") or {}
    src = ws.abs(asset["path"])
    kind = asset["kind"]
    dur = p.get("duration") or 0.0
    res: dict = {
        "schema": "rawcut.analysis/1", "analysis_version": ANALYSIS_VERSION, "engine": __version__,
        "asset_id": asset["id"], "path": asset["path"], "role": asset["role"], "kind": kind,
        "sha256": asset["sha256"], "level": level, "analyzed_at": now_iso(), "duration": dur,
        "range": [start, end] if suffix else None,
        "notes": ["metrics are measurements; scores/flags are heuristics, not visual understanding"],
    }
    if kind == "image":
        from PIL import Image
        with Image.open(src) as im:
            im = im.convert("RGB")
            im.thumbnail((640, 640))
            arr = np.asarray(im)
        m, _ = frame_metrics(arr)
        faces = detect_faces(arr)
        res.update({"metrics": m, "faces": faces, "width": (p.get("video") or {}).get("display_width"),
                    "height": (p.get("video") or {}).get("display_height")})
        write_json(out_path, res)
        return res

    has_v = bool(p.get("video")) and kind == "video"
    has_a = bool(p.get("audio"))
    ev = detect_events(src, has_video=has_v, has_audio=has_a, duration=dur, cfg=cfg, start=start, end=end)
    res["events"] = ev
    a0, a1 = (start or 0.0), (end or dur)
    if has_v:
        v = p["video"]
        res["vfr"] = check_vfr(src) if level != "quick" else {"measured": False, "header_suspected": v.get("vfr_suspected")}
        dw, dh = v["display_width"] or 16, v["display_height"] or 9
        sw = 320
        sh = max(2, int(round(sw * dh / dw / 2)) * 2)
        rate = sample_rate_for(a1 - a0, cfg, level)
        times, frames = sample_frames(src, rate, sw, sh, start=start, duration=(a1 - a0) if suffix else None,
                                      timeout=max(300, dur * 3))
        samples, prev = [], None
        use_faces = level in ("standard", "deep")
        for t, fr in zip(times, frames):
            m, prev = frame_metrics(fr, prev)
            m["t"] = t
            if use_faces:
                m["faces"] = detect_faces(fr)
            samples.append(m)
        res["sample_fps"] = round(rate, 4)
        res["samples"] = samples
        shots = build_shots(a1, ev, [s for s in samples], min_len=0.25)
        if suffix:
            shots = [s for s in shots if s["end"] > a0]
        res["shots"] = shots
        # contact sheet: one tile per shot (or evenly spaced if many)
        if len(frames):
            picks = shots if len(shots) <= 24 else [shots[int(i * len(shots) / 24)] for i in range(24)]
            tiles, labels = [], []
            for sh_ in picks:
                mid = (sh_["start"] + sh_["end"]) / 2
                idx = min(range(len(times)), key=lambda i: abs(times[i] - mid))
                tiles.append(frames[idx])
                labels.append(f"#{sh_['index']} {fmt_tc(sh_['start'])}-{fmt_tc(sh_['end'])}  s={sh_['score']:.2f}")
            cs = contact_sheet(tiles, labels, out_dir / f"{asset['id']}{suffix}_contact.jpg",
                               cols=4 if dw >= dh else 6, title=f"{asset['name']}  ({fmt_tc(dur)}, {len(shots)} shots)")
            res["contact_sheet"] = ws.rel(cs)
    if has_a:
        wf = waveform_png(src, out_dir / f"{asset['id']}_wave.png")
        res["waveform"] = ws.rel(wf) if wf else None
        sil = ev.get("silence", [])
        res["audio_activity_ratio"] = round(1 - _overlap(a0, a1, sil) / max(a1 - a0, 1e-6), 3)
        if asset["role"] in ("music",) or (kind == "audio" and asset["role"] not in ("voiceover",)):
            try:
                from .beats import analyze_beats
                res["beats"] = analyze_beats(src)
            except StudioError as e:
                res["beats"] = {"error": e.to_dict()}
    write_json(out_path, res)
    return res


def _level_rank(level: str | None) -> int:
    return {"quick": 0, "standard": 1, "deep": 2}.get(level or "", -1)


def analyze_project(ws, project: str, *, level: str, cfg: dict, roles: list[str] | None = None,
                    force: bool = False, transcribe: bool = False, quality: str = "standard",
                    language: str | None = None, log=print) -> dict:
    from .ingest import load_inventory
    inv = load_inventory(ws, project)
    roles = roles or ["footage", "image", "broll", "voiceover", "audio", "music", "reference", "reference_global"]
    results, errors = [], []
    for a in inv["assets"]:
        if a["status"] != "ok" or a["kind"] not in ("video", "audio", "image") or a["role"] not in roles:
            continue
        if a.get("shared") and a["role"] in ("music", "sfx", "voiceover", "stock") and level == "quick":
            continue
        try:
            r = analyze_asset(ws, project, a, level=level, cfg=cfg, force=force)
            results.append(r)
            log(f"  analyzed {a['path']}{' (cached)' if r.get('cache_hit') else ''}")
        except StudioError as e:
            errors.append({"asset": a["path"], **e.to_dict()})
            log(f"  FAILED {a['path']}: {e.message}")
    transcripts = []
    if transcribe:
        from .transcribe import transcribe_asset, transcription_available
        if not transcription_available():
            errors.append({"error": "E_TOOL_MISSING", "message": "faster-whisper not installed; transcription skipped"})
        else:
            model = cfg["analysis"]["transcription_model"].get(quality, "base")
            for a in inv["assets"]:
                if a["status"] == "ok" and a["role"] in ("footage", "voiceover", "audio") and (a.get("probe") or {}).get("audio"):
                    try:
                        t = transcribe_asset(ws, project, a, model=model, language=language, force=force)
                        transcripts.append({"asset": a["id"], "path": a["path"], "language": t.get("language"),
                                            "words": sum(len(s.get("words", [])) for s in t.get("segments", [])),
                                            "cache_hit": t.get("cache_hit", False)})
                        log(f"  transcribed {a['path']} ({t.get('language')})")
                    except StudioError as e:
                        errors.append({"asset": a["path"], **e.to_dict()})
    summary = summarize(ws, project, results)
    summary["transcripts"] = transcripts
    summary["errors"] = errors
    write_json(ws.project_state_dir(project) / "analysis" / "summary.json", summary)
    return summary


def summarize(ws, project: str, results: list[dict]) -> dict:
    selects = []
    for r in results:
        if r.get("role") not in ("footage", "broll"):
            continue
        for s in r.get("shots", []):
            if s["score"] >= 0.45 and "mostly_black" not in s["flags"]:
                selects.append({"asset_id": r["asset_id"], "path": r["path"], "start": s["start"], "end": s["end"],
                                "duration": s["duration"], "score": s["score"], "flags": s["flags"],
                                "reasons": s["reasons"]})
    selects.sort(key=lambda x: -x["score"])
    return {
        "schema": "rawcut.analysis_summary/1", "project": project, "generated_at": now_iso(),
        "assets_analyzed": len(results),
        "footage_seconds": round(sum(r.get("duration") or 0 for r in results if r.get("role") == "footage"), 2),
        "candidate_selects": selects[:80],
        "contact_sheets": [r["contact_sheet"] for r in results if r.get("contact_sheet")],
        "music": [{"path": r["path"], "bpm": (r.get("beats") or {}).get("bpm"), "duration": r.get("duration")}
                  for r in results if r.get("beats") and not (r.get("beats") or {}).get("error")],
        "score_basis": "heuristic (technical usability + visual activity + faces); confirm visually",
    }
