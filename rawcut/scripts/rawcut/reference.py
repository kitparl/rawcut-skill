"""Reference intelligence: measured style profile + explicit unknowns for visual review.

Measured (by this code): duration, aspect, shot-length distribution, cut rate, pacing curve,
hook timing, brightness/contrast/saturation, palette, motion energy, dips to black, loudness,
tempo, cut-on-beat ratio.
Unknown until Claude views the contact sheets and records them: typography, animation style,
transition types, sound-design roles, grade description. Never copy — extract principles.
"""
from __future__ import annotations

import statistics as stats

from .analyze import analyze_asset, sample_frames
from .errors import StudioError
from .ingest import load_inventory
from .jsonio import now_iso, read_json, read_yaml, write_json

QUALITATIVE_FIELDS = ["hook", "typography", "text_animation", "transitions", "camera_motion", "grade",
                      "sound_design", "music_role", "caption_style", "ending_cta", "transferable_principles"]


def _palette(frames, k: int = 5) -> list[dict]:
    import numpy as np
    if len(frames) == 0:
        return []
    px = frames[:, ::4, ::4, :].reshape(-1, 3).astype(np.float32)
    rng = np.random.default_rng(3)
    if px.shape[0] > 20000:
        px = px[rng.choice(px.shape[0], 20000, replace=False)]
    cent = px[rng.choice(px.shape[0], k, replace=False)]
    for _ in range(12):
        d = ((px[:, None, :] - cent[None, :, :]) ** 2).sum(-1)
        lab = d.argmin(1)
        for j in range(k):
            m = px[lab == j]
            if len(m):
                cent[j] = m.mean(0)
    counts = np.bincount(lab, minlength=k) / len(lab)
    order = np.argsort(-counts)
    return [{"hex": "#%02x%02x%02x" % tuple(int(c) for c in cent[j]), "share": round(float(counts[j]), 3)} for j in order]


def _warmth(pal: list[dict]) -> str:
    if not pal:
        return "unknown"
    r = g = b = 0.0
    for p in pal:
        h = p["hex"].lstrip("#")
        rr, gg, bb = (int(h[i:i + 2], 16) for i in (0, 2, 4))
        r, g, b = r + rr * p["share"], g + gg * p["share"], b + bb * p["share"]
    return "warm" if r - b > 12 else ("cool" if b - r > 12 else "neutral")


def profile_one(ws, project: str, a: dict, cfg: dict) -> dict:
    an = analyze_asset(ws, project, a, level="standard", cfg=cfg)
    p = a.get("probe") or {}
    v = p.get("video") or {}
    dur = p.get("duration") or 0.0
    shots = an.get("shots", [])
    lens = [s["duration"] for s in shots] or [dur]
    cuts = [s["start"] for s in shots[1:]]
    win = 5.0
    curve = [sum(1 for c in cuts if i * win <= c < (i + 1) * win) for i in range(int(dur // win) + 1)]
    samples = an.get("samples", [])
    W = 160
    H = max(2, int(round(W * (v.get("display_height") or 9) / (v.get("display_width") or 16) / 2)) * 2)
    try:
        _t, frames = sample_frames(ws.abs(a["path"]), min(2.0, 60 / max(dur, 1)), W, H, timeout=600)
        pal = _palette(frames)
    except StudioError:
        pal = []
    beats = None
    if p.get("audio"):
        try:
            from .beats import analyze_beats
            beats = analyze_beats(ws.abs(a["path"]))
        except StudioError:
            beats = None
    if beats and not beats.get("reliable_pulse"):  # no reliable pulse (speech, tones, ambience)
        beats = None
    on_beat = None
    if beats and cuts:
        bt = beats["beats"]
        on_beat = round(sum(1 for c in cuts if min(abs(c - b) for b in bt) <= 0.08) / len(cuts), 3)
    motion = [s["motion"] for s in samples if s.get("motion") is not None]
    loud = (an.get("events") or {}).get("loudness") or {}
    blacks = (an.get("events") or {}).get("black", [])
    return {
        "asset_id": a["id"], "path": a["path"], "role": a["role"], "duration": round(dur, 2),
        "aspect": f"{v.get('display_width')}x{v.get('display_height')}", "fps": v.get("fps"),
        "shots": len(shots),
        "shot_length": {"mean": round(stats.mean(lens), 3), "median": round(stats.median(lens), 3),
                        "p10": round(sorted(lens)[int(0.1 * (len(lens) - 1))], 3),
                        "p90": round(sorted(lens)[int(0.9 * (len(lens) - 1))], 3)},
        "cuts_per_minute": round(len(cuts) / max(dur / 60, 1e-6), 1),
        "pacing_curve_cuts_per_5s": curve,
        "first_cut_s": cuts[0] if cuts else None,
        "brightness": round(stats.mean([s["luma"] for s in samples]), 1) if samples else None,
        "contrast": round(stats.mean([s["contrast"] for s in samples]), 1) if samples else None,
        "saturation": round(stats.mean([s["sat"] for s in samples]), 3) if samples else None,
        "palette": pal, "palette_temperature": _warmth(pal),
        "motion_energy": {"mean": round(stats.mean(motion), 2), "max": round(max(motion), 2)} if motion else None,
        "dips_to_black": len(blacks),
        "loudness": loud,
        "music": {"bpm": beats["bpm"], "tempo_confidence": beats["tempo_confidence"]} if beats else None,
        "cut_on_beat_ratio": on_beat,
        "audio_activity_ratio": an.get("audio_activity_ratio"),
        "contact_sheet": an.get("contact_sheet"),
        "confidence": "measured" if samples else "metadata-only",
    }


def style_profile(ws, project: str, cfg: dict, log=print) -> dict:
    inv = load_inventory(ws, project)
    refs = [a for a in inv["assets"] if a["role"] in ("reference", "reference_global") and a["kind"] == "video"
            and a["status"] == "ok"]
    if not refs:
        raise StudioError("E_NOT_FOUND", "no reference videos for this project",
                          f"put references in 02_REFERENCE_VIDEOS/{project}/ or Global_Style_References/, then ingest")
    per = []
    for a in refs:
        log(f"  profiling {a['path']}")
        per.append(profile_one(ws, project, a, cfg))
    weighted = [(r, 1.0 if r["role"] == "reference" else 0.5) for r in per]
    tw = sum(w for _, w in weighted)

    def wavg(key, sub=None):
        vals = [((r[key][sub] if sub else r[key]), w) for r, w in weighted
                if r.get(key) is not None and (sub is None or r[key].get(sub) is not None)]
        if not vals:
            return None
        return round(sum(v * w for v, w in vals) / sum(w for _, w in vals), 3)

    med = wavg("shot_length", "median")
    cpm = wavg("cuts_per_minute")
    pace = "unknown" if cpm is None else ("very fast" if cpm > 50 else "fast" if cpm > 25 else "moderate" if cpm > 10 else "slow")
    old = read_json(ws.project_state_dir(project) / "style_profile.json") or {}
    prof = {
        "schema": "rawcut.style_profile/1", "project": project, "generated_at": now_iso(),
        "priority": "project references weighted 1.0, global 0.5",
        "references": per,
        "summary": {
            "pacing": pace, "median_shot_s": med, "cuts_per_minute": cpm,
            "hook_first_cut_s": wavg("first_cut_s"),
            "brightness": wavg("brightness"), "contrast": wavg("contrast"), "saturation": wavg("saturation"),
            "palette_temperature": max(set(r["palette_temperature"] for r in per), key=lambda t: sum(1 for r in per if r["palette_temperature"] == t)),
            "music_bpm": wavg("music", "bpm") if any(r.get("music") for r in per) else None,
            "cut_on_beat_ratio": wavg("cut_on_beat_ratio"),
        },
        "qualitative": old.get("qualitative") or {f: {"value": "unknown", "source": None,
                                                       "note": "requires visual review of contact sheet"}
                                                   for f in QUALITATIVE_FIELDS},
        "usage": "extract transferable principles (pacing, hierarchy, rhythm). Never copy sequences, logos, music, "
                 "or likeness.",
        "weight_total": tw,
    }
    write_json(ws.project_state_dir(project) / "style_profile.json", prof)
    return prof


def record_qualitative(ws, project: str, file) -> dict:
    p = ws.project_state_dir(project) / "style_profile.json"
    prof = read_json(p)
    if not prof:
        raise StudioError("E_STATE", "no style profile yet", f"run: studio.py reference --project {project}")
    obs = read_yaml(file) or {}
    q = prof.setdefault("qualitative", {})
    for k, v in obs.items():
        if isinstance(v, dict):
            q[k] = {"value": v.get("value"), "confidence": v.get("confidence", "medium"),
                    "evidence": v.get("evidence"), "source": "claude_visual_review", "at": now_iso()}
        else:
            q[k] = {"value": v, "confidence": "medium", "source": "claude_visual_review", "at": now_iso()}
    write_json(p, prof)
    return prof
