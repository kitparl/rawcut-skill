"""Deliverable/handoff exports: captions, canonical timeline, OTIO, CMX3600 EDL, graphics alpha layer.

Interoperability is reported honestly: files are written and self-verified where possible
(OTIO is re-read and compared), but NLE import is NOT verified unless an NLE is available.
"""
from __future__ import annotations

import shutil
from fractions import Fraction
from pathlib import Path

from . import timeline as T
from .captions import split_lines, to_srt, to_vtt
from .jsonio import atomic_write_text, sha256_file, write_json


def write_captions(ws, project: str, v: int, tl: dict) -> list[dict]:
    cap = tl["captions"]
    fps = T.fps_of(tl)
    lang = cap.get("language") or "und"
    cues = [{"start": c["start_frame"] / float(fps), "end": c["end_frame"] / float(fps), "text": c["text"],
             "lines": c.get("lines") or split_lines(c["text"], 32)} for c in cap["cues"]]
    d = ws.out_dir(project, "Captions")
    d.mkdir(parents=True, exist_ok=True)
    out = []
    for ext, fn in (("srt", to_srt), ("vtt", to_vtt)):
        p = d / f"{project}_v{v:03d}_{lang}.{ext}"
        atomic_write_text(p, fn(cues))
        out.append({"path": ws.rel(p), "sha256": sha256_file(p), "kind": f"captions_{ext}",
                    "caption_kind": cap.get("kind", "accessible")})
    return out


def _tc(frames: int, fps_int: int) -> str:
    f = frames % fps_int
    s = frames // fps_int
    return f"{s // 3600:02d}:{(s // 60) % 60:02d}:{s % 60:02d}:{f:02d}"


def write_edl(tl: dict, path: Path, title: str) -> dict:
    fps = T.fps_of(tl)
    fi = int(round(float(fps)))
    notes = []
    if fps.denominator != 1:
        notes.append(f"timeline fps {fps} written as {fi} NDF timecode (approximate)")
    lines = [f"TITLE: {title[:60]}", "FCM: NON-DROP FRAME", ""]
    ev = 1
    for c in tl["tracks"]["video"]:
        rec_in, rec_out = c["tl_in"], c["tl_out"]
        if c["type"] == "video":
            s_in = int(round(T.from_us(c["src_in_us"]) * fi))
            s_out = s_in + int(round((rec_out - rec_in) * c.get("speed", 1.0)))
            reel, name = "AX", Path(c["path"]).name
        elif c["type"] == "image":
            s_in, s_out, reel, name = 0, rec_out - rec_in, "AX", Path(c["path"]).name
        else:
            s_in, s_out, reel, name = 0, rec_out - rec_in, "BL", "COLOR CARD"
        lines.append(f"{ev:03d}  {reel:<8} V     C        {_tc(s_in, fi)} {_tc(s_out, fi)} {_tc(rec_in, fi)} {_tc(rec_out, fi)}")
        lines.append(f"* FROM CLIP NAME: {name}")
        if c.get("transition_in"):
            lines.append(f"* TRANSITION IN: {c['transition_in']['type']} {c['transition_in']['frames']} frames "
                         "(not encoded as EDL dissolve; recreate in NLE)")
        if abs(c.get("speed", 1.0) - 1.0) > 1e-6 or c.get("speed_ramp"):
            lines.append(f"* SPEED: {c.get('speed_ramp') or c.get('speed')} (not encoded)")
        lines.append("")
        ev += 1
    atomic_write_text(path, "\n".join(lines) + "\n")
    return {"path": str(path), "events": ev - 1, "limitations": notes + [
        "V1 only; cuts only (transitions/speed noted as comments); graphics/captions/overlays/audio not included"]}


def write_otio(tl: dict, path: Path, ws, title: str, graphics_layer: Path | None = None) -> dict:
    try:
        import opentimelineio as otio
    except Exception:
        return {"written": False, "reason": "opentimelineio not installed"}
    fps = T.fps_of(tl)
    rate = float(fps)
    RT, TR = otio.opentime.RationalTime, otio.opentime.TimeRange

    def ref_for(c):
        if c.get("type") == "color":
            bg = c.get("background")
            return otio.schema.GeneratorReference(name="color", generator_kind="SolidColor",
                                                  parameters={"color": bg if isinstance(bg, str) else str(bg)})
        p = ws.abs(c["path"])
        return otio.schema.ExternalReference(target_url=p.as_uri())

    timeline = otio.schema.Timeline(name=title)
    timeline.global_start_time = RT(0, rate)
    v1 = otio.schema.Track(name="V1", kind=otio.schema.TrackKind.Video)
    vids = tl["tracks"]["video"]
    for i, c in enumerate(vids):
        tr_in = (c.get("transition_in") or {}).get("frames", 0)
        tr_out = (vids[i + 1].get("transition_in") or {}).get("frames", 0) if i + 1 < len(vids) else 0
        # cut point = middle of each overlap; transition spans [cut - in_offset, cut + out_offset)
        vis_start = c["tl_in"] + tr_in // 2
        vis_end = c["tl_out"] - (tr_out - tr_out // 2)
        if tr_in and i > 0:
            v1.append(otio.schema.Transition(name=c["transition_in"]["type"],
                                             transition_type=otio.schema.TransitionTypes.SMPTE_Dissolve,
                                             in_offset=RT(tr_in // 2, rate), out_offset=RT(tr_in - tr_in // 2, rate)))
        speed = float(c.get("speed", 1.0))
        if c["type"] == "video":
            start_s = T.from_us(c["src_in_us"]) + (vis_start - c["tl_in"]) / rate * speed
        else:
            start_s = (vis_start - c["tl_in"]) / rate
        clip = otio.schema.Clip(name=c["id"], media_reference=ref_for(c),
                                source_range=TR(RT(round(start_s * rate), rate), RT(vis_end - vis_start, rate)))
        if abs(speed - 1.0) > 1e-6:
            clip.effects.append(otio.schema.LinearTimeWarp(time_scalar=speed))
        clip.metadata["rawcut"] = {"fit": c.get("fit"), "grade": c.get("grade"), "punch_in": c.get("punch_in"),
                                   "note": c.get("note")}
        v1.append(clip)
    timeline.tracks.append(v1)

    def lane_tracks(items, kind, prefix):
        lanes: list[list[dict]] = []
        for it in sorted(items, key=lambda x: x["tl_in"]):
            for lane in lanes:
                if lane[-1]["tl_out"] <= it["tl_in"]:
                    lane.append(it)
                    break
            else:
                lanes.append([it])
        tracks = []
        for li, lane in enumerate(lanes):
            tr = otio.schema.Track(name=f"{prefix}{li + 1}", kind=kind)
            pos = 0
            for it in lane:
                if it["tl_in"] > pos:
                    tr.append(otio.schema.Gap(source_range=TR(RT(0, rate), RT(it["tl_in"] - pos, rate))))
                src_s = T.from_us(it["src_in_us"]) if "src_in_us" in it else 0.0
                cl = otio.schema.Clip(name=it["id"], media_reference=ref_for(it) if it.get("path") else otio.schema.MissingReference(),
                                      source_range=TR(RT(round(src_s * rate), rate), RT(it["tl_out"] - it["tl_in"], rate)))
                cl.metadata["rawcut"] = {k: it.get(k) for k in ("role", "gain_db", "layout", "duck") if k in it}
                tr.append(cl)
                pos = it["tl_out"]
            tracks.append(tr)
        return tracks

    for t in lane_tracks(tl["tracks"].get("overlay", []), otio.schema.TrackKind.Video, "V2_overlay_"):
        timeline.tracks.append(t)
    if graphics_layer and graphics_layer.exists():
        g = otio.schema.Track(name="V3_graphics_alpha", kind=otio.schema.TrackKind.Video)
        g.append(otio.schema.Clip(name="graphics", media_reference=otio.schema.ExternalReference(target_url=graphics_layer.resolve().as_uri()),
                                  source_range=TR(RT(0, rate), RT(tl["format"]["duration_frames"], rate))))
        timeline.tracks.append(g)
    for role, prefix in (("dialogue", "A_dialogue_"), ("voiceover", "A_vo_"), ("music", "A_music_"), ("sfx", "A_sfx_")):
        for t in lane_tracks([a for a in tl["tracks"].get("audio", []) if a["role"] == role],
                             otio.schema.TrackKind.Audio, prefix):
            timeline.tracks.append(t)
    for g in tl["tracks"].get("graphics", []):
        m = otio.schema.Marker(name=f"{g['component']}:{g['id']}",
                               marked_range=TR(RT(g["tl_in"], rate), RT(g["tl_out"] - g["tl_in"], rate)),
                               metadata={"rawcut": {"props": g.get("props")}})
        v1.markers.append(m)
    for mk in tl.get("markers", []):
        v1.markers.append(otio.schema.Marker(name=mk.get("label", ""), marked_range=TR(RT(mk["frame"], rate), RT(0, rate))))
    otio.adapters.write_to_file(timeline, str(path))
    back = otio.adapters.read_from_file(str(path))
    v1_back = back.tracks[0]
    ok = abs(v1_back.duration().to_frames() - tl["format"]["duration_frames"]) <= 1
    return {"written": True, "path": str(path), "roundtrip_duration_frames": v1_back.duration().to_frames(),
            "roundtrip_ok": ok, "tracks": len(back.tracks), "nle_import_verified": False}


def write_editable(ws, project: str, v: int, tl: dict, *, graphics_layer: bool = False, cfg: dict) -> list[dict]:
    from .state import Versions
    d = ws.out_dir(project, "Editable_Project")
    d.mkdir(parents=True, exist_ok=True)
    files = []
    tlp = d / f"timeline_v{v:03d}.json"
    write_json(tlp, tl)
    files.append({"path": ws.rel(tlp), "kind": "canonical_timeline", "note": "rawcut canonical JSON (not an NLE project)"})
    plan_src = ws.abs(Versions(ws, project).get(v)["plan"])
    pd = d / f"plan_v{v:03d}.yaml"
    shutil.copyfile(plan_src, pd)
    files.append({"path": ws.rel(pd), "kind": "edit_plan"})
    gpath = None
    if graphics_layer:
        from .render import render_graphics_layer
        gpath = d / f"{project}_v{v:03d}_graphics_alpha.mov"
        if not gpath.exists():
            render_graphics_layer(ws, project, tl, gpath, cfg)
        files.append({"path": ws.rel(gpath), "kind": "graphics_alpha_prores4444"})
    o = write_otio(tl, d / f"{project}_v{v:03d}.otio", ws, f"{project} v{v:03d}", gpath)
    if o.get("written"):
        files.append({"path": ws.rel(Path(o["path"])), "kind": "otio", "roundtrip_ok": o["roundtrip_ok"],
                      "nle_import_verified": False})
    e = write_edl(tl, d / f"{project}_v{v:03d}.edl", f"{project} v{v:03d}")
    files.append({"path": ws.rel(Path(e["path"])), "kind": "edl_cmx3600", "limitations": e["limitations"]})
    readme = d / "README_interop.md"
    atomic_write_text(readme, f"""# Editable handoff — {project} v{v:03d}

| File | What it is | Status |
|---|---|---|
| timeline_v{v:03d}.json | rawcut canonical timeline (source of truth) | native to rawcut — not an NLE project |
| plan_v{v:03d}.yaml | the edit plan that produced it | human-readable |
| {project}_v{v:03d}.otio | OpenTimelineIO (V1 + overlays + audio lanes + graphics markers) | written & re-read OK={o.get('roundtrip_ok')}; **NLE import not verified here** (DaVinci Resolve 18+ / Premiere via plugin import OTIO) |
| {project}_v{v:03d}.edl | CMX3600 EDL, V1 cuts | cuts only; transitions/speed as comments; **import not verified** |
{f'| {gpath.name} | graphics + captions with alpha (ProRes 4444) | place on top track at 00:00:00:00 |' if gpath else ''}

Not portable: grades (recorded as metadata), punch-ins/reframes (metadata), audio ducking/loudness (bake from the final mix).
Media paths are absolute file URLs on this machine; relink if you move the workspace.
""")
    files.append({"path": ws.rel(readme), "kind": "readme"})
    return files
