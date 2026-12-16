"""Canonical timeline: versioned, frame-exact, backend-independent source of truth.

Time representation:
- timeline positions: integer frames at the timeline frame rate (rational fps, e.g. "30000/1001")
- source in/out: integer microseconds (independent of source frame rate / VFR)
No accumulated floating-point seconds are used for frame-accurate operations.
"""
from __future__ import annotations

from fractions import Fraction

from .errors import E_VALIDATION, StudioError

SCHEMA = "rawcut.timeline/1"
TRANSITIONS = {  # plan name -> ffmpeg xfade transition
    "dissolve": "fade", "crossfade": "fade", "dip_to_black": "fadeblack", "dip_to_white": "fadewhite",
    "wipe_left": "wipeleft", "wipe_right": "wiperight", "wipe_up": "wipeup", "wipe_down": "wipedown",
    "slide_left": "slideleft", "slide_right": "slideright", "slide_up": "slideup", "slide_down": "slidedown",
    "smooth_left": "smoothleft", "smooth_right": "smoothright", "smooth_up": "smoothup", "smooth_down": "smoothdown",
    "zoom_in": "zoomin", "blur": "hblur", "circle_open": "circleopen", "radial": "radial", "pixelize": "pixelize",
    "fade_grays": "fadegrays",
}
FIT_MODES = {"fill", "fit", "blur_fill"}
VIDEO_TYPES = {"video", "image", "color", "explainer"}
AUDIO_ROLES = {"dialogue", "music", "sfx", "voiceover"}


def fps_of(tl: dict) -> Fraction:
    return Fraction(tl["format"]["fps"])


def sec_to_frames(sec: float, fps: Fraction) -> int:
    return int(round(Fraction(sec).limit_denominator(1_000_000) * fps))


def frames_to_sec(frames: int, fps: Fraction) -> float:
    return float(Fraction(frames) / fps)


def us(sec: float) -> int:
    return int(round(sec * 1_000_000))


def from_us(v: int) -> float:
    return v / 1_000_000


def duration_frames(tl: dict) -> int:
    return int(tl["format"]["duration_frames"])


def validate(tl: dict, inventory: dict | None = None, *, strict: bool = True) -> dict:
    """Return {"errors": [...], "warnings": [...]}; raises if strict and errors exist."""
    errors: list[str] = []
    warnings: list[str] = []
    fmt = tl.get("format") or {}
    try:
        fps = Fraction(fmt["fps"])
        if fps <= 0:
            errors.append("fps must be positive")
    except Exception:
        errors.append("format.fps missing or invalid")
        fps = Fraction(30)
    W, H = int(fmt.get("width", 0)), int(fmt.get("height", 0))
    if W <= 0 or H <= 0 or W % 2 or H % 2:
        errors.append(f"frame size must be positive and even, got {W}x{H}")
    total = int(fmt.get("duration_frames", 0))
    if total <= 0:
        errors.append("timeline has zero duration")
    assets = {a["id"]: a for a in (inventory or {}).get("assets", [])}
    ids: set[str] = set()
    v1 = tl["tracks"].get("video", [])
    if not v1:
        errors.append("video track V1 is empty (add footage, an image or a color card)")
    prev_out = 0
    for i, c in enumerate(v1):
        cid = c.get("id", f"#{i}")
        if cid in ids:
            errors.append(f"duplicate clip id {cid}")
        ids.add(cid)
        if c["type"] not in VIDEO_TYPES:
            errors.append(f"{cid}: unknown video item type {c['type']!r}")
        if c["tl_out"] <= c["tl_in"]:
            errors.append(f"{cid}: non-positive duration")
        tr = (c.get("transition_in") or {}).get("frames", 0)
        expected_in = prev_out - tr
        if c["tl_in"] != expected_in:
            errors.append(f"{cid}: V1 must be contiguous (expected tl_in={expected_in}, got {c['tl_in']})")
        if tr and i == 0:
            errors.append(f"{cid}: first clip cannot have a transition_in")
        if tr and i > 0:
            prev_len = v1[i - 1]["tl_out"] - v1[i - 1]["tl_in"]
            if tr >= prev_len or tr >= (c["tl_out"] - c["tl_in"]):
                errors.append(f"{cid}: transition ({tr} frames) longer than adjacent clip")
        prev_out = c["tl_out"]
        if c["type"] == "video":
            _check_source(c, assets, errors, warnings, cid)
            if c.get("fit", "fill") not in FIT_MODES:
                errors.append(f"{cid}: unknown fit {c.get('fit')!r}")
            sp = c.get("speed", 1.0)
            if not (0.1 <= sp <= 8.0):
                errors.append(f"{cid}: speed {sp} outside 0.1..8")
    if v1 and prev_out != total:
        errors.append(f"format.duration_frames={total} but V1 ends at {prev_out}")
    for c in tl["tracks"].get("overlay", []):
        cid = c.get("id")
        if cid in ids:
            errors.append(f"duplicate clip id {cid}")
        ids.add(cid)
        if c["tl_in"] < 0 or c["tl_out"] > total or c["tl_out"] <= c["tl_in"]:
            errors.append(f"{cid}: overlay outside timeline [{c['tl_in']},{c['tl_out']}) total={total}")
        if c["type"] == "video":
            _check_source(c, assets, errors, warnings, cid)
    for g in tl["tracks"].get("graphics", []):
        gid = g.get("id")
        if gid in ids:
            errors.append(f"duplicate id {gid}")
        ids.add(gid)
        if g["tl_in"] < 0 or g["tl_out"] > total or g["tl_out"] <= g["tl_in"]:
            errors.append(f"{gid}: graphics outside timeline [{g['tl_in']},{g['tl_out']}) total={total}")
    for a in tl["tracks"].get("audio", []):
        aid = a.get("id")
        if a.get("role") not in AUDIO_ROLES:
            errors.append(f"{aid}: unknown audio role {a.get('role')!r}")
        if a["tl_out"] <= a["tl_in"]:
            errors.append(f"{aid}: non-positive audio duration")
        if a["tl_in"] < 0:
            errors.append(f"{aid}: audio starts before 0")
        if a["tl_out"] > total:
            warnings.append(f"{aid}: audio extends past timeline end (will be trimmed)")
        _check_source(a, assets, errors, warnings, aid, audio=True)
    cap = tl.get("captions")
    if cap and cap.get("cues"):
        last = -1
        for k, cue in enumerate(cap["cues"]):
            if cue["start_frame"] < last:
                errors.append(f"caption cue {k} overlaps previous cue")
            if cue["end_frame"] <= cue["start_frame"]:
                errors.append(f"caption cue {k} has non-positive duration")
            last = cue["end_frame"]
    res = {"errors": errors, "warnings": warnings}
    if strict and errors:
        raise StudioError(E_VALIDATION, f"timeline invalid ({len(errors)} errors)", "fix the plan and rebuild",
                          {"errors": errors[:50], "warnings": warnings[:50]})
    return res


def _check_source(c: dict, assets: dict, errors: list, warnings: list, cid: str, audio: bool = False) -> None:
    if not assets:
        return
    a = assets.get(c.get("asset_id"))
    if a is None:
        errors.append(f"{cid}: asset {c.get('asset_id')} not in inventory (missing media)")
        return
    if a.get("status") != "ok":
        errors.append(f"{cid}: asset {a['path']} is not usable ({a.get('status')})")
        return
    dur = (a.get("probe") or {}).get("duration")
    if dur is None or "src_in_us" not in c:
        return
    if c["src_in_us"] < 0:
        errors.append(f"{cid}: source in < 0")
    if c["src_out_us"] > us(dur) + 50_000:
        errors.append(f"{cid}: source out {from_us(c['src_out_us']):.3f}s beyond media duration {dur:.3f}s")
    if c["src_out_us"] <= c["src_in_us"]:
        errors.append(f"{cid}: source out <= in")


def diff(a: dict, b: dict) -> dict:
    """Structural diff between two timelines by stable item ids."""
    out: dict = {"from_version": a.get("version"), "to_version": b.get("version"), "tracks": {}}
    keys_ignore = {"note"}
    for track in sorted(set(a["tracks"]) | set(b["tracks"])):
        A = {x["id"]: x for x in a["tracks"].get(track, [])}
        B = {x["id"]: x for x in b["tracks"].get(track, [])}
        changed = {}
        for k in A.keys() & B.keys():
            fields = sorted(f for f in set(A[k]) | set(B[k]) if f not in keys_ignore and A[k].get(f) != B[k].get(f))
            if fields:
                changed[k] = {f: {"from": A[k].get(f), "to": B[k].get(f)} for f in fields}
        order_a = [x["id"] for x in a["tracks"].get(track, [])]
        order_b = [x["id"] for x in b["tracks"].get(track, [])]
        common = [i for i in order_a if i in B]
        out["tracks"][track] = {
            "added": sorted(B.keys() - A.keys()), "removed": sorted(A.keys() - B.keys()), "changed": changed,
            "reordered": common != [i for i in order_b if i in A],
        }
    out["duration_frames"] = {"from": a["format"]["duration_frames"], "to": b["format"]["duration_frames"]}
    for k in ("style", "audio_settings", "captions"):
        if a.get(k) != b.get(k):
            out.setdefault("changed_sections", []).append(k)
    return out


def affected_ranges(d: dict, a: dict, b: dict) -> list[tuple[int, int]]:
    """Timeline frame ranges (in b) touched by a diff — used to focus re-review."""
    rng = []
    B = {x["id"]: x for t in b["tracks"].values() for x in t}
    for t, info in d["tracks"].items():
        for cid in list(info["added"]) + list(info["changed"].keys()):
            if cid in B:
                rng.append((B[cid]["tl_in"], B[cid]["tl_out"]))
    rng.sort()
    merged: list[list[int]] = []
    for s, e in rng:
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    return [tuple(x) for x in merged]


def summary_lines(tl: dict) -> list[str]:
    fps = fps_of(tl)
    f = tl["format"]
    lines = [f"v{tl.get('version')}  {f['width']}x{f['height']} @ {f['fps']}  "
             f"{frames_to_sec(f['duration_frames'], fps):.2f}s  ({f['duration_frames']} frames)"]
    for c in tl["tracks"].get("video", []):
        src = f"{from_us(c['src_in_us']):.2f}-{from_us(c['src_out_us']):.2f}s" if c["type"] == "video" else ""
        tr = c.get("transition_in")
        lines.append(f"  V1 {c['id']:<14} {frames_to_sec(c['tl_in'], fps):6.2f}-{frames_to_sec(c['tl_out'], fps):6.2f}  "
                     f"{c['type']:<6} {c.get('path', '') or ''} {src}" + (f"  [{tr['type']} {tr['frames']}f]" if tr else ""))
    for c in tl["tracks"].get("overlay", []):
        lines.append(f"  V2 {c['id']:<14} {frames_to_sec(c['tl_in'], fps):6.2f}-{frames_to_sec(c['tl_out'], fps):6.2f}  {c.get('path')}")
    for g in tl["tracks"].get("graphics", []):
        lines.append(f"  G  {g['id']:<14} {frames_to_sec(g['tl_in'], fps):6.2f}-{frames_to_sec(g['tl_out'], fps):6.2f}  {g['component']}")
    for a in tl["tracks"].get("audio", []):
        lines.append(f"  A  {a['id']:<14} {frames_to_sec(a['tl_in'], fps):6.2f}-{frames_to_sec(a['tl_out'], fps):6.2f}  {a['role']:<9} {a.get('path')}")
    cap = tl.get("captions")
    if cap and cap.get("cues"):
        lines.append(f"  CC {len(cap['cues'])} cues ({cap.get('language')}, burn_in={cap.get('burn_in')})")
    return lines
