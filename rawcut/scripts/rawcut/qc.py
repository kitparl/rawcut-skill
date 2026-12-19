"""Quality assurance on the ACTUAL rendered file.

technical_qc   measured checks (decode, format, black/freeze, loudness, peaks, silence, text, safe areas)
review_packet  frames/contact sheets/waveform for Claude's separate visual review pass
record_review  validates a rubric (scores need evidence; critical failures block approval)
"""
from __future__ import annotations

import re
from fractions import Fraction
from pathlib import Path

from . import licenses, proc, tools
from . import timeline as T
from .analyze import contact_sheet, fmt_tc, waveform_png
from .audio import balance_findings, measure
from .errors import E_VALIDATION, StudioError
from .jsonio import now_iso, read_yaml, write_json
from .probe import probe, verify_decodable

SEV_ORDER = {"critical": 3, "major": 2, "minor": 1, "info": 0}


class Checks:
    def __init__(self):
        self.items: list[dict] = []

    def add(self, cid: str, name: str, status: str, severity: str = "major", measured=None, expected=None,
            evidence: str | None = None):
        self.items.append({"id": cid, "name": name, "status": status, "severity": severity if status != "pass" else "info",
                           "measured": measured, "expected": expected, "evidence": evidence})

    @property
    def passed(self) -> bool:
        return not any(c["status"] == "fail" and SEV_ORDER[c["severity"]] >= 2 for c in self.items)


def _detect(out: Path, black: bool = True) -> dict:
    r = proc.run([tools.ffmpeg_path(), "-hide_banner", "-nostats", "-v", "info", "-i", str(out), "-map", "0:v:0", "-vf",
                  "scale=270:-2,blackdetect=d=0.15:pix_th=0.08,freezedetect=n=0.0015:d=2.0", "-f", "null", "-",
                  "-map", "0:a:0", "-af", "silencedetect=n=-50dB:d=1.5", "-f", "null", "-"], timeout=1800, check=False)
    log = r.err
    blacks = [[float(a), float(b)] for a, b in re.findall(r"black_start:([\d.]+)\s+black_end:([\d.]+)", log)]
    fs = [float(x) for x in re.findall(r"freeze_start:\s*([\d.]+)", log)]
    fe = [float(x) for x in re.findall(r"freeze_end:\s*([\d.]+)", log)]
    ss = [max(0.0, float(x)) for x in re.findall(r"silence_start:\s*(-?[\d.]+)", log)]
    se = [float(x) for x in re.findall(r"silence_end:\s*([\d.]+)", log)]
    return {"black": blacks, "freeze": [[s, fe[i] if i < len(fe) else None] for i, s in enumerate(fs)],
            "silence": [[s, se[i] if i < len(se) else None] for i, s in enumerate(ss)]}


def frame_coverage(out: Path, duration: float, threshold: float = 6.0, *, explainer=False) -> dict:
    """Estimate visible detail in a 16×16 grid. Gradients and flat cards have few high-contrast tiles."""
    import numpy as np
    rate = min(4.0, 3600 / max(1, duration))
    result = proc.run([tools.ffmpeg_path(), "-v", "error", "-i", str(out), "-vf",
                       f"fps={rate},scale=128:128:flags=area,format=gray", "-f", "rawvideo", "-"],
                      timeout=1800, check=False)
    n = len(result.stdout) // (128 * 128)
    if result.returncode or not n:
        return {"samples": 0, "ranges": [], "p10_pct": None}
    frames = np.frombuffer(result.stdout, dtype=np.uint8, count=n * 128 * 128).reshape(n, 16, 8, 16, 8)
    detailed = np.ptp(frames, axis=(2, 4)) >= 32
    pct = detailed.mean(axis=(1, 2)) * 100
    # Headings and karaoke alone can exceed the full-frame threshold on an otherwise blank scene.
    centre = detailed[:, 4:11].mean(axis=(1, 2)) * 100
    low = pct < threshold
    if explainer:
        low |= centre < threshold / 2
    ranges = []
    start = None
    for i, sparse in enumerate([*low, False]):
        if sparse and start is None:
            start = i
        elif not sparse and start is not None:
            if (i - start) / rate >= 0.75:
                ranges.append({"start": round(start / rate, 2), "end": round(min(duration, i / rate), 2),
                               "mean_pct": round(float(pct[start:i].mean()), 1),
                               "centre_pct": round(float(centre[start:i].mean()), 1)})
            start = None
    return {"samples": n, "ranges": ranges, "p10_pct": round(float(np.percentile(pct, 10)), 2)}


def _overlap(a0, a1, b0, b1) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0))


def _source_static(ws, project: str, c: dict) -> bool:
    """True if footage analysis already flagged the used source range as frozen/static."""
    from .jsonio import read_json
    an = read_json(ws.project_state_dir(project) / "analysis" / f"{c['asset_id']}.json")
    if not an:
        return False
    s0, s1 = T.from_us(c["src_in_us"]), T.from_us(c["src_out_us"])
    return any("frozen_or_static" in s.get("flags", []) and _overlap(s0, s1, s["start"], s["end"]) > 0.5
               for s in an.get("shots", []))


def _is_dark(bg) -> bool:
    from .motion.text import parse_color
    try:
        if isinstance(bg, dict):
            if "gradient" in bg:
                cols = [parse_color(s if isinstance(s, str) else s["color"]) for s in bg["gradient"].get("stops", [])]
            else:
                cols = [parse_color(bg.get("color", "#000"))]
        else:
            cols = [parse_color(bg)]
        return max(0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2] for c in cols) < 40
    except Exception:
        return False


def check_rights(ck: Checks, report: dict) -> None:
    findings = licenses.issues(report)
    personal = report["rights"] == "personal"
    failed = findings["non_commercial"] and not personal
    status = "fail" if failed else "warn" if findings["unknown"] and not personal else "pass"
    ck.add("T16", "asset licensing", status, "major" if failed else "minor", findings,
           report["rights"], "commercial use includes API terms, even for CC0")


def technical_qc(ws, project: str, tl: dict, out: Path, render_report: dict | None, cfg: dict,
                 plan_output: dict | None = None) -> dict:
    ck = Checks()
    fps = T.fps_of(tl)
    total = tl["format"]["duration_frames"]
    dur = float(Fraction(total) / fps)
    out = Path(out)
    if not out.exists() or out.stat().st_size == 0:
        ck.add("T01", "file exists and non-empty", "fail", "critical", evidence=str(out))
        return {"checks": ck.items, "technical_pass": False}
    ck.add("T01", "file exists and non-empty", "pass", measured=out.stat().st_size)
    pr = probe(out)
    v, a = pr.get("video") or {}, pr.get("audio") or {}
    W = (render_report or {}).get("width", tl["format"]["width"])
    H = (render_report or {}).get("height", tl["format"]["height"])
    ck.add("T02", "frame size", "pass" if (v.get("width"), v.get("height")) == (W, H) else "fail", "critical",
           f"{v.get('width')}x{v.get('height')}", f"{W}x{H}")
    fps_ok = v.get("fps") and abs(float(Fraction(v["fps"])) - float(fps)) < 0.01
    ck.add("T03", "frame rate", "pass" if fps_ok else "fail", "major", v.get("fps"), str(fps))
    d_ok = pr.get("duration") is not None and abs(pr["duration"] - dur) <= 2 / float(fps) + 0.03
    ck.add("T04", "duration", "pass" if d_ok else "fail", "major", pr.get("duration"), round(dur, 3))
    ck.add("T05", "codecs h264/aac", "pass" if (v.get("codec"), a.get("codec")) == ("h264", "aac") else "fail", "major",
           f"{v.get('codec')}/{a.get('codec')}", "h264/aac")
    ck.add("T06", "stereo 48 kHz audio", "pass" if a.get("channels") == 2 and a.get("sample_rate") == 48000 else "fail",
           "minor", f"{a.get('channels')}ch {a.get('sample_rate')}Hz", "2ch 48000Hz")
    ck.add("T07", "BT.709 color tags", "pass" if v.get("color_space") == "bt709" and v.get("color_transfer") == "bt709"
           else "fail", "minor", f"{v.get('color_space')}/{v.get('color_transfer')}", "bt709/bt709")
    errs = verify_decodable(out)
    ck.add("T08", "full decode without errors", "pass" if not errs else "fail", "critical", errs[:5] or "clean")
    det = _detect(out)
    # intended darkness: dip-to-black transitions (anywhere on V1) and dark color cards
    dips = []
    for c in tl["tracks"]["video"]:
        tr = c.get("transition_in") or {}
        if tr.get("xfade") == "fadeblack":
            s = T.frames_to_sec(c["tl_in"], fps)
            dips.append((s - 0.1, s + T.frames_to_sec(tr["frames"], fps) + 0.1))
        if c["type"] == "color" and _is_dark(c.get("background")):
            dips.append((T.frames_to_sec(c["tl_in"], fps), T.frames_to_sec(c["tl_out"], fps)))
    unexpected_black = []
    for b0, b1 in det["black"]:
        explained = sum(_overlap(b0, b1, d0, d1) for d0, d1 in dips)
        if (b1 - b0) - explained > 0.2:
            hit = [c["id"] for c in tl["tracks"]["video"]
                   if _overlap(b0, b1, T.frames_to_sec(c["tl_in"], fps), T.frames_to_sec(c["tl_out"], fps)) > 0.1]
            unexpected_black.append({"range": [round(b0, 2), round(b1, 2)], "clips": hit})
    ck.add("T09", "no unintended black frames", "pass" if not unexpected_black else "fail", "major",
           unexpected_black or None, evidence="blackdetect d>=0.15s pix_th=0.08 on rendered output; "
                                              "dip-to-black transitions and dark cards excluded")
    unexpected_freeze, source_static = [], []
    for f0, f1 in det["freeze"]:
        f1 = f1 if f1 is not None else dur
        for c in tl["tracks"]["video"]:
            if c["type"] != "video" or c.get("speed", 1) < 0.5:
                continue
            c0, c1 = T.frames_to_sec(c["tl_in"], fps), T.frames_to_sec(c["tl_out"], fps)
            if _overlap(f0, f1, c0, c1) > 1.5:
                rec = {"range": [round(f0, 2), round(f1, 2)], "clip": c["id"]}
                if _source_static(ws, project, c):
                    source_static.append(rec)
                else:
                    unexpected_freeze.append(rec)
    ck.add("T10", "no unintended frozen footage", "pass" if not unexpected_freeze else "fail", "minor",
           unexpected_freeze or None,
           evidence="freezedetect >2s over moving-footage clips" +
                    (f"; static in source (by analysis, not a render fault): {source_static}" if source_static else ""))
    # audio
    settings = tl.get("audio_settings") or {}
    loud = settings.get("loudness") or cfg["audio"]["loudness"]
    m = measure(out)
    silent_tl = settings.get("silent") or not tl["tracks"].get("audio")
    if silent_tl:
        ck.add("T11", "loudness", "pass", "info", m, "silent by design")
    else:
        I = m.get("integrated_lufs")
        tol = float(loud.get("tolerance_lu", 1.0))
        tgt = float(loud["integrated_lufs"])
        if I is None:
            ck.add("T11", "integrated loudness", "fail", "major", None, tgt, "no measurable audio")
        else:
            diff = abs(I - tgt)
            ck.add("T11", "integrated loudness", "pass" if diff <= tol else "fail", "major" if diff > 2 * tol else "minor",
                   I, f"{tgt}±{tol} LUFS")
        tp = m.get("true_peak_dbfs")
        tp_lim = float(loud["true_peak_db"]) + 0.5
        ck.add("T12", "true peak", "pass" if tp is None or tp <= tp_lim else "fail", "major", tp, f"<= {tp_lim} dBTP")
        sp = m.get("sample_peak_dbfs")
        ck.add("T13", "no sample clipping", "pass" if sp is None or sp < -0.05 else "fail", "major", sp, "< -0.05 dBFS")
        unexpected_sil = []
        for s0, s1 in det["silence"]:
            s1 = s1 if s1 is not None else dur
            covered = sum(_overlap(s0, s1, T.frames_to_sec(x["tl_in"], fps), T.frames_to_sec(x["tl_out"], fps))
                          for x in tl["tracks"]["audio"] if x["role"] in ("music", "voiceover"))
            if covered > 1.0:
                unexpected_sil.append([round(s0, 2), round(s1, 2)])
        ck.add("T14", "no unexpected silence under music/VO", "pass" if not unexpected_sil else "fail", "minor",
               unexpected_sil or None)
        bal = (((render_report or {}).get("audio") or {}).get("mix") or {}).get("balance")
        if bal:
            bad = balance_findings(bal)
            ck.add("T17", "layer balance against the voice", "pass" if not bad else "fail", "minor", bad or None,
                   evidence=str(bal))
    a_dur = None
    rs = proc.run([tools.ffprobe_path(), "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=duration",
                   "-of", "csv=p=0", str(out)], timeout=60, check=False)
    try:
        a_dur = float(rs.out.strip())
    except ValueError:
        pass
    sync_ok = a_dur is not None and abs(a_dur - dur) <= 0.05
    ck.add("T15", "audio/video stream lengths match", "pass" if sync_ok else "fail", "major", a_dur, round(dur, 3),
           "dialogue sync is by construction (same source range per linked clip)")
    check_rights(ck, licenses.manifest(ws, tl, render_report))
    # graphics / typography
    g = (render_report or {}).get("graphics") or {}
    missing, outside, small, holds, comp_warn = [], [], [], [], []
    sx0, sy0, sx1, sy1 = g.get("safe_area_px") or (0, 0, W, H)
    min_px = cfg["typography"]["min_size_frac"] * min(W, H)
    for comp in g.get("components", []):
        comp_warn += [f"{comp['id']}: {w}" for w in comp.get("warnings", [])]
        for tb in comp.get("text_boxes", []):
            if tb.get("missing_glyphs"):
                missing.append({"id": comp["id"], "glyphs": tb["missing_glyphs"], "text": tb["text"][:40]})
            x0, y0, x1, y1 = tb["bbox"]
            area = max(1.0, (x1 - x0) * (y1 - y0))
            inside = max(0, min(x1, sx1) - max(x0, sx0)) * max(0, min(y1, sy1) - max(y0, sy0))
            if 1 - inside / area > 0.02:
                outside.append({"id": comp["id"], "label": tb["label"], "outside_frac": round(1 - inside / area, 3),
                                "bbox": tb["bbox"]})
            if tb["size_px"] < min_px - 0.5:
                small.append({"id": comp["id"], "label": tb["label"], "size_px": tb["size_px"]})
            holds += [f"{comp['id']}/{tb['label']}: {w}" for w in tb.get("warnings", []) if "hold" in w]
    if g:
        ck.add("G01", "no missing glyphs (tofu)", "pass" if not missing else "fail", "critical", missing or None)
        severe = [o for o in outside if o["outside_frac"] > 0.05]
        ck.add("G02", "text inside platform safe area", "pass" if not outside else "fail",
               "major" if severe else "minor", outside or None, [round(sx0), round(sy0), round(sx1), round(sy1)])
        ck.add("G03", "text size readable on phone", "pass" if not small else "fail", "minor", small or None,
               f">= {min_px:.0f}px")
        ck.add("G04", "text hold times", "pass" if not holds else "fail", "minor", holds or None)
        if comp_warn:
            ck.add("G05", "component warnings", "fail", "minor", comp_warn)
        boxes = [(comp["id"], tb) for comp in g.get("components", []) for tb in comp.get("text_boxes", [])]
        collisions = []
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                (ia, a), (ib, b) = boxes[i], boxes[j]
                if ia == ib or not (a["start"] < b["end"] and b["start"] < a["end"]):
                    continue
                ax0, ay0, ax1, ay1 = a["bbox"]
                bx0, by0, bx1, by1 = b["bbox"]
                inter = max(0, min(ax1, bx1) - max(ax0, bx0)) * max(0, min(ay1, by1) - max(ay0, by0))
                small = min((ax1 - ax0) * (ay1 - ay0), (bx1 - bx0) * (by1 - by0)) or 1
                if inter / small > 0.08:
                    collisions.append({"a": f"{ia}/{a['label']}", "b": f"{ib}/{b['label']}",
                                       "time": [round(max(a["start"], b["start"]), 2), round(min(a["end"], b["end"]), 2)],
                                       "overlap_frac": round(inter / small, 2)})
        ck.add("G06", "no colliding text elements", "pass" if not collisions else "fail", "major", collisions[:10] or None)
    cap = tl.get("captions")
    if cap:
        ck.add("C01", "caption timing/reading speed", "pass" if not cap.get("warnings") else "fail", "minor",
               cap.get("warnings") or len(cap.get("cues", [])))
    v1 = tl["tracks"]["video"]
    if v1 and v1[0]["type"] == "explainer":
        from .explainer.qc import explainer_checks
        ck.items += explainer_checks(v1[0]["props"], cfg)
    from .rules import learned_checks
    threshold = float(cfg["review"].get("min_detail_pct", 6))
    is_explainer = bool(v1 and v1[0]["type"] == "explainer")
    coverage = frame_coverage(out, dur, threshold, explainer=is_explainer)
    ck.add("G07", "sparse or empty frames", "warn" if coverage["ranges"] or not coverage["samples"] else "pass",
           "minor", coverage, f">= {threshold:g}% detailed tiles" + (f", centre >= {threshold/2:g}%" if is_explainer else ""),
           "Review intervals of at least 0.75 s with little visible detail. Intentional negative space is OK.")
    learned_checks(ck, ws, project, tl, render_report, coverage["p10_pct"])
    po = plan_output or {}
    if po.get("max_duration"):
        ck.add("D01", "within max duration", "pass" if dur <= float(po["max_duration"]) + 1e-6 else "fail", "major",
               round(dur, 2), po["max_duration"])
    for w in (render_report or {}).get("warnings", []):
        ck.add("R01", "render warning", "fail", "minor", w)
    return {"schema": "rawcut.qc/1", "checked_at": now_iso(), "file": ws.rel(out), "duration": round(dur, 3),
            "measured_audio": m, "detections": det, "checks": ck.items, "technical_pass": ck.passed,
            "failures": [c for c in ck.items if c["status"] == "fail"]}


def _frame_at(src: Path, t: float, out: Path, height: int = 480) -> Path | None:
    r = proc.run([tools.ffmpeg_path(), "-hide_banner", "-v", "error", "-y", "-ss", f"{max(0.0, t):.3f}", "-i", str(src),
                  "-frames:v", "1", "-vf", f"scale=-2:{height}", str(out)], timeout=60, check=False)
    return out if r.returncode == 0 and out.exists() else None


def review_packet(ws, project: str, tl: dict, out: Path, version: int, *, frames: int = 24, dense: bool = True) -> dict:
    from PIL import Image
    fps = T.fps_of(tl)
    dur = T.frames_to_sec(tl["format"]["duration_frames"], fps)
    rdir = ws.out_dir(project, "Reports") / f"review_v{version:03d}"
    rdir.mkdir(parents=True, exist_ok=True)
    tmp = rdir / ".frames"
    tmp.mkdir(exist_ok=True)
    vertical = tl["format"]["height"] > tl["format"]["width"]
    th = 480 if vertical else 300
    times = [dur * (i + 0.5) / frames for i in range(frames)]
    tiles, labels = [], []
    for i, t in enumerate(times):
        p = _frame_at(out, t, tmp / f"o{i:03d}.png", th)
        if p:
            tiles.append(Image.open(p).convert("RGB"))
            labels.append(fmt_tc(t))
    res: dict = {"dir": ws.rel(rdir)}
    shots = tl.get("provenance", {}).get("stock_shots", [])
    if shots:
        write_json(rdir / "stock_shots.json", shots)
        res["stock_shots"] = ws.rel(rdir / "stock_shots.json")
    if tiles:
        res["overview"] = ws.rel(contact_sheet(tiles, labels, rdir / "overview.jpg", cols=8 if vertical else 6,
                                               tile_h=th // 2 if vertical else th // 2,
                                               title=f"{project} v{version:03d} — overview ({dur:.1f}s)"))
    if dense:
        ev = [(s["at"], f"shot {s['number']} {s.get('source', 'pixabay').title()} {s['id']}") for s in shots]
        for i, c in enumerate(tl["tracks"]["video"][1:], 1):
            cut = T.frames_to_sec(c["tl_in"], fps)
            tr = c.get("transition_in")
            if tr:
                ev.append((cut + T.frames_to_sec(tr["frames"], fps) / 2, f"mid-{tr['type']} → {c['id']}"))
            else:
                ev.append((cut - 1.5 / float(fps), f"pre-cut → {c['id']}"))
                ev.append((cut + 1.5 / float(fps), f"post-cut {c['id']}"))
        for g in tl["tracks"].get("graphics", []):
            g0, g1 = T.frames_to_sec(g["tl_in"], fps), T.frames_to_sec(g["tl_out"], fps)
            ev.append((g0 + min(0.3, (g1 - g0) / 4), f"{g['component']} {g['id']} entering"))
            ev.append((min(g1 - 0.05, g0 + 1.4), f"{g['component']} {g['id']} at rest"))
        cap = tl.get("captions") or {}
        for k, cue in enumerate((cap.get("cues") or [])[:4]):
            ev.append(((cue["start_frame"] + cue["end_frame"]) / 2 / float(fps), f"caption {k}"))
        ev.sort()
        ev = ev[:40]
        tiles, labels = [], []
        for i, (t, lab) in enumerate(ev):
            p = _frame_at(out, t, tmp / f"e{i:03d}.png", th)
            if p:
                tiles.append(Image.open(p).convert("RGB"))
                labels.append(f"{fmt_tc(t)} {lab}"[:42])
        if tiles:
            res["events"] = ws.rel(contact_sheet(tiles, labels, rdir / "events.jpg", cols=5 if vertical else 4,
                                                 tile_h=th, title=f"{project} v{version:03d} — transitions & typography"))
    wf = waveform_png(out, rdir / "waveform.png", size="1800x260")
    if wf:
        res["waveform"] = ws.rel(wf)
    for p in tmp.glob("*.png"):
        p.unlink()
    tmp.rmdir()
    return res


def load_rubric(cfg: dict) -> list[str]:
    return list(cfg["review"]["rubric"])


def record_review(ws, project: str, version: int, review_file: Path, cfg: dict) -> dict:
    data = read_yaml(review_file) or {}
    rubric = load_rubric(cfg)
    scores = data.get("scores") or {}
    problems, scored = [], {}
    for k, v in scores.items():
        if not isinstance(v, dict) or "score" not in v:
            problems.append(f"{k}: expected {{score, evidence}}")
            continue
        s = v["score"]
        if not isinstance(s, (int, float)) or not (0 <= s <= 5):
            problems.append(f"{k}: score must be 0-5")
            continue
        if not str(v.get("evidence", "")).strip():
            problems.append(f"{k}: evidence required (timestamp + what was observed)")
            continue
        scored[k] = float(s)
    if problems:
        raise StudioError(E_VALIDATION, "review rejected: scores need evidence", details={"problems": problems})
    not_scored = [r for r in rubric if r not in scored]
    mean = round(sum(scored.values()) / len(scored), 2) if scored else None
    crit = list(data.get("critical_failures") or [])
    issues = list(data.get("issues") or [])
    for i, it in enumerate(issues):
        for req in ("severity", "evidence", "fix"):
            if req not in it:
                raise StudioError(E_VALIDATION, f"issue #{i} missing {req!r}")
    major_open = [i for i in issues if i.get("severity") in ("critical", "major") and not i.get("resolved")]
    passed = bool(scored) and mean is not None and mean >= float(cfg["review"]["pass_threshold"]) and not crit and not major_open
    rec = {"schema": "rawcut.review/1", "project": project, "version": version, "recorded_at": now_iso(),
           "reviewer": data.get("reviewer", "claude (separate review pass)"), "basis": "judgment (not measurement)",
           "scores": scores, "mean": mean, "not_scored": not_scored, "critical_failures": crit, "issues": issues,
           "creative_pass": passed, "verdict": data.get("verdict") or ("pass" if passed else "revise")}
    rdir = ws.project_state_dir(project) / "reviews"
    n = len(list(rdir.glob(f"review_v{version:03d}_*.json"))) + 1
    write_json(rdir / f"review_v{version:03d}_{n}.json", rec)
    return rec
