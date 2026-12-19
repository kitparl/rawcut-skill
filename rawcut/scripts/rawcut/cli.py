"""Command-line interface. Deterministic execution only — creative reasoning is Claude's job.

Every command prints a short human summary, or JSON with --json. Errors are structured
({error, message, hint, details}) and exit with code 2.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from . import config as C
from .errors import StudioError
from .jsonio import dumps, now_iso, read_json, write_json


def _out(args, obj, human: str | None = None) -> None:
    if args.json or human is None:
        print(dumps(obj))
    else:
        print(human)


def _ws(args):
    from .paths import Workspace
    from . import proc
    ws = Workspace.resolve(getattr(args, "workspace", None))
    proc.set_command_log(ws.logs_dir / "commands.log")
    return ws


def _proj(ws, args) -> str:
    return ws.resolve_project(args.project)


def _log(args):
    return (lambda *a, **k: None) if args.json or getattr(args, "quiet", False) else (lambda m: print(m, file=sys.stderr))


# ------------------------------------------------------------------ commands
def cmd_doctor(args):
    from .tools import capability_report
    from .paths import SKILL_DIR
    tested = (read_json(SKILL_DIR / "tests" / "last_run.json", {}) or {}).get("adapters", {})
    rep = capability_report(tested)
    rep["skill_dir"] = str(SKILL_DIR)
    rep["engine"] = __version__
    rep["checked_at"] = now_iso()
    required_ok = rep["capabilities"]["ffmpeg"]["available"] and rep["capabilities"]["pillow"]["available"]
    rep["ready"] = required_ok
    try:
        ws = _ws(args)
        write_json(ws.studio / "config" / "capabilities.json", rep)
        rep["workspace"] = str(ws.root)
    except StudioError:
        rep["workspace"] = None
    if args.json:
        return _out(args, rep)
    lines = [f"rawcut {__version__}  ready={required_ok}  workspace={rep['workspace']}",
             f"platform: {rep['platform']['system']} {rep['platform']['machine']} python {rep['platform']['python']} "
             f"hw_accel={rep['platform']['hw_accel']}"]
    for k, c in rep["capabilities"].items():
        mark = "OK " if c["available"] else "-- "
        t = f" tested:{c['tested']}" if c.get("tested") else ""
        lim = f"  [{'; '.join(c['limitations'][:2])}]" if c["limitations"] else ""
        lines.append(f"  {mark}{k:<20} {c.get('version') or '':<10} {c['use'][:52]}{t}{lim}")
    print("\n".join(lines))


def cmd_init(args):
    from .paths import Workspace
    ws = Workspace.init(Path(args.workspace), remember=not args.no_remember)
    _out(args, {"workspace": str(ws.root)}, f"workspace ready: {ws.root}\n  drop footage in 01_RAW_CLIPS/<Project>/, "
                                            f"references in 02_REFERENCE_VIDEOS/<Project>/, assets in 03_MISC_ASSETS/")


def cmd_list_projects(args):
    ws = _ws(args)
    ps = ws.list_projects()
    _out(args, {"projects": ps}, "\n".join(ps) or "(no projects)")


def cmd_new_project(args):
    from .ops import new_project
    ws = _ws(args)
    r = new_project(ws, args.name)
    _out(args, r, "\n".join(f"{k}: {v}" for k, v in r.items()))


def cmd_fixtures(args):
    from .fixtures import make_all
    from .ops import new_project
    ws = _ws(args)
    new_project(ws, args.project)
    made = make_all(ws.root, args.project, with_speech=not args.no_speech)
    _out(args, made, "synthetic fixtures:\n" + "\n".join(f"  {k}: {ws.rel(Path(v))}" for k, v in made.items()))


def cmd_ingest(args):
    from .ingest import ingest
    from .state import ProjectState
    ws = _ws(args)
    p = _proj(ws, args)
    inv = ingest(ws, p)
    st = ProjectState(ws, p)
    st.set("DISCOVER", "complete")
    bad = [a for a in inv["assets"] if a["status"] != "ok"]
    st.set("INVENTORY", "complete" if not bad else "partial", assets=len(inv["assets"]), unusable=len(bad))
    lines = [f"{len(inv['assets'])} assets: " + ", ".join(f"{k}={v}" for k, v in sorted(inv["counts"].items()))]
    for a in bad:
        lines.append(f"  UNUSABLE {a['path']}: {(a.get('error') or {}).get('message')}")
    for w in inv["warnings"][:10]:
        lines.append(f"  warning {w['path']}: {w['msg']}")
    ch = inv.get("changes", {})
    if not ch.get("initial"):
        lines.append(f"  changes: +{len(ch.get('added', []))} -{len(ch.get('removed', []))} ~{len(ch.get('modified_paths', []))}")
    _out(args, {"counts": inv["counts"], "unusable": [a["path"] for a in bad], "warnings": inv["warnings"],
                "changes": ch}, "\n".join(lines))


def cmd_analyze(args):
    from .analyze import analyze_asset, analyze_project
    from .ingest import find_asset, load_inventory
    from .state import ProjectState
    ws = _ws(args)
    p = _proj(ws, args)
    cfg = C.load(ws)
    level = args.level or C.quality(args.quality)["analysis_level"]
    st = ProjectState(ws, p)
    st.set("ANALYZE", "running", level=level)
    if args.asset:
        inv = load_inventory(ws, p)
        a = find_asset(ws, p, inv, args.asset)
        s = e = None
        if args.range:
            s, e = (float(x) for x in args.range.split("-"))
        r = analyze_asset(ws, p, a, level=level, cfg=cfg, force=args.force, start=s, end=e)
        st.set("ANALYZE", "complete", level=level)
        return _out(args, {k: r.get(k) for k in ("asset_id", "contact_sheet", "waveform", "shots", "beats", "events")},
                    f"analyzed {a['path']} ({len(r.get('shots', []))} shots) contact sheet: {r.get('contact_sheet')}")
    summ = analyze_project(ws, p, level=level, cfg=cfg, force=args.force, transcribe=args.transcribe,
                           quality=args.quality, language=args.language, log=_log(args))
    st.set("ANALYZE", "complete" if not summ["errors"] else "partial", level=level, errors=len(summ["errors"]))
    lines = [f"analyzed {summ['assets_analyzed']} assets ({summ['footage_seconds']}s footage), "
             f"{len(summ['candidate_selects'])} candidate selects (heuristic)"]
    lines += [f"  contact sheet: {c}" for c in summ["contact_sheets"]]
    lines += [f"  music: {m['path']} {m['bpm']} BPM" for m in summ["music"]]
    lines += [f"  transcript: {t['path']} [{t['language']}] {t['words']} words" for t in summ["transcripts"]]
    lines += [f"  ERROR {e.get('asset', '')}: {e.get('message')}" for e in summ["errors"]]
    lines.append("next: look at the contact sheets (they are images) before choosing shots")
    _out(args, summ, "\n".join(lines))


def cmd_reference(args):
    from .reference import record_qualitative, style_profile
    ws = _ws(args)
    p = _proj(ws, args)
    cfg = C.load(ws)
    if args.record:
        prof = record_qualitative(ws, p, ws.safe_path(args.record, must_exist=True))
        return _out(args, prof, f"recorded qualitative observations into {ws.rel(ws.project_state_dir(p) / 'style_profile.json')}")
    prof = style_profile(ws, p, cfg, log=_log(args))
    lines = [f"style profile: {ws.rel(ws.project_state_dir(p) / 'style_profile.json')}"]
    lines += [f"  {k}: {v}" for k, v in prof.get("summary", {}).items()]
    lines += [f"  contact sheet: {r.get('contact_sheet')}" for r in prof.get("references", [])]
    lines.append("next: view the contact sheets and record typography/motion/sound observations with --record")
    _out(args, prof, "\n".join(lines))


def cmd_intake(args):
    from .ops import intake
    ws = _ws(args)
    p = _proj(ws, args)
    r = intake(ws, p, args.request, C.load(ws), user=args.user)
    _out(args, r, f"intake file: {r['intake']}  (fill objective/platform/tone/etc. from the request, then continue)")


def cmd_context(args):
    from .ops import context_pack
    ws = _ws(args)
    p = _proj(ws, args)
    txt = context_pack(ws, p, C.load(ws))
    _out(args, {"context": txt}, txt)


def cmd_autoplan(args):
    from .autoplan import autoplan
    from .jsonio import write_yaml
    ws = _ws(args)
    p = _proj(ws, args)
    plan = autoplan(ws, p, C.load(ws), style=args.style, duration=args.duration, profile=args.profile,
                    type_system=args.type_system, title=args.title)
    out = ws.safe_path(args.out) if args.out else ws.project_state_dir(p) / "plans" / "draft.yaml"
    write_yaml(out, plan)
    _out(args, {"plan": ws.rel(out)}, f"heuristic draft plan: {ws.rel(out)}\n  (a starting point — review and improve "
                                      f"it with creative judgment before building)")


def cmd_build(args):
    from .ops import build
    ws = _ws(args)
    p = _proj(ws, args)
    r = build(ws, p, args.plan, C.load(ws), instruction=args.instruction, compute_reframe=not args.no_reframe,
              log=_log(args))
    lines = [f"built v{r['version']:03d} → {r['timeline']}"] + r["summary"]
    lines += [f"  warning: {w}" for w in r["warnings"]]
    if r.get("diff"):
        lines.append(f"  diff vs v{r['parent']:03d}: affected {r['diff'].get('affected_ranges')}")
    _out(args, r, "\n".join(lines))


def cmd_validate(args):
    from .ingest import ingest
    from .jsonio import read_yaml
    from .plan import Compiler
    ws = _ws(args)
    p = _proj(ws, args)
    inv = ingest(ws, p)
    tl = Compiler(ws, p, inv, C.load(ws), compute_reframe=False).compile(read_yaml(ws.safe_path(args.plan, must_exist=True)), 0)
    from .timeline import summary_lines
    _out(args, {"valid": True, "warnings": tl["validation"]["warnings"]},
         "\n".join(["plan is valid"] + summary_lines(tl) + [f"  warning: {w}" for w in tl["validation"]["warnings"]]))


def cmd_render(args):
    from .ops import render
    ws = _ws(args)
    p = _proj(ws, args)
    r = render(ws, p, args.version, C.load(ws), quality=args.quality, preview=args.preview, rerender=args.rerender,
               log=_log(args))
    if r.get("cached"):
        return _out(args, r, f"already rendered: {r['output']} (use --rerender for a new file)")
    lines = [f"rendered v{r['version']:03d} → {r['output']}",
             f"  timings: {r['timings']}  segments: {r['segments_rendered']} new, {r['segments_cached']} cached"]
    lines += [f"  warning: {w}" for w in r["warnings"]]
    lines.append(f"next: studio.py review --project {p!r} --version {r['version']}")
    _out(args, r, "\n".join(lines))


def cmd_review(args):
    from .ops import record_review, review
    ws = _ws(args)
    p = _proj(ws, args)
    cfg = C.load(ws)
    if args.serve:
        from .review_server import serve
        return serve(ws, p, args.version, args.render, args.port)
    if args.record:
        r = record_review(ws, p, args.version, args.record, cfg)
        return _out(args, r, f"review recorded: mean {r['mean']} creative_pass={r['creative_pass']} "
                             f"verdict={r['verdict']} not_scored={r['not_scored']}")
    qc = review(ws, p, args.version, cfg, render_path=args.render, log=_log(args))
    lines = [f"technical_pass={qc['technical_pass']}  ({qc['file']})"]
    for c in qc["checks"]:
        if c["status"] != "pass":
            lines.append(f"  {c['status'].upper()} [{c['severity']}] {c['id']} {c['name']}: measured={json.dumps(c['measured'], ensure_ascii=False)[:160]} expected={c['expected']}")
    m = qc["measured_audio"]
    lines.append(f"  audio: {m.get('integrated_lufs')} LUFS, TP {m.get('true_peak_dbfs')} dBTP, LRA {m.get('lra_lu')}")
    pk = qc["review_packet"]
    lines.append("  review images (LOOK at these before scoring):")
    lines += [f"    {k}: {v}" for k, v in pk.items() if k not in ("dir", "stock_shots")]
    if pk.get("stock_shots"):
        lines.append(f"  Stock shots: {pk['stock_shots']}")
        for shot in read_json(ws.abs(pk["stock_shots"])):
            lines.append(f"    shot {shot['number']} · {shot['query'] or 'direct lookup'} · "
                         f"{shot.get('source', 'pixabay').title()} ID {shot['id']} · {shot['why'] or 'no note'}")
    lines.append("next: write a review YAML (templates/delivery/review_template.yaml) and run review --record <file>")
    _out(args, qc, "\n".join(lines))


def cmd_revise(args):
    from .ops import revise
    ws = _ws(args)
    p = _proj(ws, args)
    r = revise(ws, p, args.from_version, args.instruction)
    _out(args, r, f"revision draft: {r['draft']} (from v{r['from_version']:03d} → v{r['next_version']:03d})\n"
                  f"candidate {r['feedback']['proposal_id']} · edit only what the instruction needs, then: studio.py build --project {p!r} --plan {r['draft']}")


def cmd_diff(args):
    from .ops import load_timeline
    from .timeline import diff
    ws = _ws(args)
    p = _proj(ws, args)
    _, a = load_timeline(ws, p, args.a)
    _, b = load_timeline(ws, p, args.b)
    _out(args, diff(a, b))


def cmd_timeline(args):
    from .ops import load_timeline
    from .timeline import summary_lines
    ws = _ws(args)
    p = _proj(ws, args)
    v, tl = load_timeline(ws, p, args.version)
    _out(args, tl, "\n".join(summary_lines(tl)))


def cmd_approve(args):
    from .ops import approve
    ws = _ws(args)
    p = _proj(ws, args)
    r = approve(ws, p, args.version, args.note)
    _out(args, r, f"v{r['version']:03d} marked user-approved and locked · candidate {r['feedback']['proposal_id']}")


def cmd_deliver(args):
    from .ops import deliver
    ws = _ws(args)
    p = _proj(ws, args)
    r = deliver(ws, p, args.version, C.load(ws), force=args.force, editable=not args.no_editable,
                graphics_layer=args.graphics_layer)
    _out(args, r, "delivered:\n" + "\n".join(f"  {f['kind']}: {f['path']}" for f in r["files"]) +
         (f"\n  note: {r['note']}" if r.get("note") else ""))


def cmd_status(args):
    from .ops import status
    ws = _ws(args)
    p = _proj(ws, args)
    s = status(ws, p)
    lines = [f"{p}: next → {s['next']['stage']} ({s['next']['status']}): {s['next']['hint']}"]
    for k, v in s["stages"].items():
        lines.append(f"  {k:<20} {v['status']}")
    for k, v in sorted(s["versions"].items(), key=lambda x: int(x[0])):
        lines.append(f"  v{int(k):03d} flags={','.join(f for f, x in v['flags'].items() if x) or '-'} renders={len(v['renders'])}")
    _out(args, s, "\n".join(lines))


def cmd_presets(args):
    from .color import preset_names
    from .jsonio import read_yaml
    from .motion.components import REGISTRY
    from .paths import SKILL_DIR
    from .plan import LAYOUTS
    from .timeline import TRANSITIONS
    ts = read_yaml(SKILL_DIR / "templates" / "motion" / "type_systems.yaml", {})
    from .explainer.brand import THEMES
    d = {"themes": THEMES, "type_systems": {k: v.get("description") for k, v in ts.items()}, "grades": preset_names(),
         "components": sorted(REGISTRY), "transitions": sorted(TRANSITIONS), "overlay_layouts": sorted(LAYOUTS),
         "profiles": C.export_profiles().get("profiles"), "platforms": sorted(C.export_profiles().get("platforms", {})),
         "qualities": sorted(C.quality_profiles())}
    _out(args, d, "\n".join(f"{k}: {v}" for k, v in d.items()))


def cmd_fonts(args):
    from .motion.fonts import registry
    from .motion.text import TextStyle, layout_text
    reg = registry()
    if args.text:
        st = TextStyle(family=args.family or "Inter", size=64, deva_family=args.deva_family)
        lay = layout_text(args.text, st)
        runs = [{"word": w.text, "runs": [(r.text, r.family) for r in w.runs]} for w in lay.words]
        from .tools import raqm_available
        return _out(args, {"raqm_shaping": raqm_available(), "missing": lay.missing, "runs": runs, "warnings": lay.warnings})
    fams = {k: {"license": f.license, "scripts": list(f.scripts), "faces": len(f.faces)} for k, f in reg.families.items()}
    _out(args, fams, "\n".join(f"{k:<24} {v['license']:<7} {','.join(v['scripts'])}" for k, v in fams.items()))


def cmd_motion_preview(args):
    """Render sample frames of a component on a background — fast typography iteration."""
    from PIL import Image
    from .motion.backgrounds import make_background
    from .motion.engine import GraphicsEngine
    ws = _ws(args)
    W, H = (int(x) for x in args.size.split("x"))
    props = json.loads(args.props)
    tl = {"format": {"fps": "30/1", "duration_frames": int(args.duration * 30), "width": W, "height": H},
          "style": {"type_system": args.type_system, "platform": args.platform},
          "tracks": {"video": [], "graphics": [{"id": "preview", "component": args.component, "tl_in": 0,
                                                "tl_out": int(args.duration * 30), "props": props}]}}
    eng = GraphicsEngine(tl, W=W, H=H, asset_resolver=lambda p: ws.safe_path(p, must_exist=True))
    bg = make_background(W, H, {"gradient": {"type": "radial", "stops": [eng.ts["colors"]["bg2"], eng.ts["colors"]["bg"]]}})
    times = [float(t) for t in args.at.split(",")]
    tiles = []
    for t in times:
        fr = bg.convert("RGBA")
        g = eng.frame(int(t * 30))
        if g:
            fr.alpha_composite(g)
        tiles.append(fr.convert("RGB"))
    from .analyze import contact_sheet
    out = ws.safe_path(args.out) if args.out else ws.studio / "cache" / f"motion_preview_{args.component}.jpg"
    contact_sheet(tiles, [f"t={t:.2f}s" for t in times], out, cols=len(tiles), tile_h=min(H, 720),
                  title=f"{args.component} • {args.type_system}")
    _out(args, {"preview": ws.rel(out), "report": eng.report()}, f"preview: {ws.rel(out)}")


def cmd_tts(args):
    from .fixtures import speech
    from .voice import synth
    ws = _ws(args)
    p = _proj(ws, args)
    if bool(args.text) == bool(args.file):
        raise StudioError("E_VALIDATION", "give the narration with --text or --file")
    text = args.text or ws.safe_path(args.file, must_exist=True).read_text(encoding="utf-8-sig")
    engine = args.engine
    if engine == "auto":
        neural = args.voice in [None, *synth.VOICES["hi"], *synth.VOICES["en"]]
        engine = "kokoro" if neural and synth.available() else "say"
    if engine == "kokoro":
        r = synth.narrate(ws, p, text, voice=args.voice, speed=args.speed)
        return _out(args, r, f"synthetic narration ({r['voice']}, {r['seconds']}s, disclose): {r['path']}")
    args.voice = args.voice or "Samantha"
    out = ws.misc_dir(p) / f"voiceover_PLACEHOLDER_{args.voice}_{now_iso()[:19].replace(':', '')}.wav"
    out.parent.mkdir(parents=True, exist_ok=True)
    r = speech(out, text, args.voice)
    if not r:
        raise StudioError("E_TOOL_MISSING", "local TTS (macOS `say`) unavailable",
                          "record a voiceover or authorize a TTS adapter")
    write_json(out.with_suffix(".provenance.json"), {"synthetic": True, "engine": "macOS say", "voice": args.voice,
                                                     "text": text, "created": now_iso(),
                                                     "note": "placeholder narration — disclose; replace before publishing"})
    _out(args, {"path": ws.rel(out)}, f"placeholder voiceover (synthetic, disclose): {ws.rel(out)}")


def cmd_dub(args):
    from .voice.synth import dub
    ws = _ws(args)
    r = dub(ws, _proj(ws, args), args.srt, voice=args.voice)
    late = "".join(f"\n  line {x['line']} starts {x['late_s']}s late: {x['text']}" for x in r["late"])
    _out(args, r, f"dub track ({r['voice']}, {r['lines']} lines, {r['sped_up']} sped up, disclose): {r['path']}"
         + (f"\nshorten these translations and dub again:{late}" if late else ""))


def cmd_image(args):
    from .local_image import generate
    ws = _ws(args)
    _out(args, generate(ws, _proj(ws, args), args.prompt, size=args.size, seed=args.seed))


def cmd_upscale(args):
    from .upscale import make
    ws = _ws(args)
    _out(args, make(ws, _proj(ws, args), args.asset, scale=args.scale, start=args.start, end=args.end,
                    max_seconds=args.max_seconds))


def cmd_multicam(args):
    from .multicam import make
    ws = _ws(args)
    _out(args, make(ws, _proj(ws, args), args.cam, C.load(ws), audio=args.audio, switch=args.switch, wide=args.wide,
                    min_shot=args.min_shot, max_shot=args.max_shot, profile=args.profile))


def cmd_capture(args):
    from .capture import make
    ws = _ws(args)
    _out(args, make(ws, _proj(ws, args), args.url, steps_file=args.steps, view=args.view, own=args.own))


def cmd_words(args):
    from .explainer.words import add_correction, word_list
    ws = _ws(args)
    p = _proj(ws, args)
    aid = _transcript_asset(ws, p, args.asset)
    for fx in args.fix or []:
        try:
            left, new = fx.split("=", 1)
            old, at = left.rsplit("@", 1)
            add_correction(ws, p, aid, old=old, at=float(at), new=new)
        except ValueError as e:
            raise StudioError("E_VALIDATION", f"bad --fix {fx!r}", 'use --fix "OLD@SECONDS=NEW"') from e
    from .explainer.words import unapplied_corrections
    words = word_list(ws, p, aid)
    low = [w.i for w in words if w.prob < 0.5]
    lost = unapplied_corrections(ws, p, aid)
    obj = {"asset": aid, "words": [{"i": w.i, "roman": w.roman, "text": w.text, "start": w.start, "end": w.end,
                                    "prob": w.prob} for w in words], "low_confidence": low,
           "unapplied_corrections": lost}
    lines = [f"{w.i:>4}  {w.start:7.2f}  {w.roman:<20} {w.text}{'   LOW' if w.prob < 0.5 else ''}" for w in words]
    lines.append(f"{len(low)} low-confidence word(s); fix with --fix \"OLD@SECONDS=NEW\"")
    lines += [f"NOT APPLIED: {u['old_norm']!r}@{u['at']} -> {u['new']!r} (word not found; re-add with --fix)" for u in lost]
    _out(args, obj, "\n".join(lines))


def _transcript_asset(ws, project: str, ref: str | None) -> str:
    if ref:
        if ref.startswith("a_"):
            return ref
        from .ingest import load_inventory
        from .ingest import find_asset
        return find_asset(ws, project, load_inventory(ws, project), ref)["id"]
    d = ws.project_state_dir(project) / "transcripts"
    ids = sorted({f.name.split(".")[0] for f in d.glob("*.json")}) if d.is_dir() else []
    if len(ids) != 1:
        raise StudioError("E_VALIDATION" if ids else "E_NOT_FOUND",
                          f"{len(ids)} transcribed assets in {project}",
                          "pass --asset <id or path>" if ids else f"run: rawcut analyze -p {project} --transcribe")
    return ids[0]


def cmd_sync_check(args):
    from .explainer.sync import measure_sync
    from .explainer.words import word_list
    ws = _ws(args)
    p = _proj(ws, args)
    aid = _transcript_asset(ws, p, args.asset)
    from .ingest import load_inventory
    a = next((x for x in load_inventory(ws, p)["assets"] if x["id"] == aid), None)
    if not a:
        raise StudioError("E_NOT_FOUND", f"asset {aid} not in inventory", f"run: rawcut ingest -p {p}")
    fps = float(args.fps or C.load(ws)["render"]["fps"])
    res = measure_sync(ws.abs(a["path"]), word_list(ws, p, aid), fps=fps)
    res["frames"] = {"fps": fps, "median": round((res["median_ms"] or 0) / 1000 * fps, 2),
                     "p90": round((res["p90_ms"] or 0) / 1000 * fps, 2)}
    write_json(ws.project_state_dir(p) / "explainer" / f"sync_{aid}.json", dict(res, measured_at=now_iso()))
    _out(args, res, f"words measured {res['n']} (no clear onset: {res['missed']}); |error| median {res['median_ms']} ms, "
                    f"p90 {res['p90_ms']} ms, bias {res['bias_ms']} ms\n{res['verdict']}")


def cmd_studio_preview(args):
    import subprocess
    from .explainer.remotion import REMOTION_DIR, studio_command
    from .ops import load_timeline
    ws = _ws(args)
    p = _proj(ws, args)
    v, tl = load_timeline(ws, p, args.version)
    v1 = tl["tracks"]["video"]
    if not v1 or v1[0]["type"] != "explainer":
        raise StudioError("E_VALIDATION", f"v{v:03d} is not an explainer version", "studio-preview is for explainer plans")
    pf = REMOTION_DIR / "public" / "props" / f"{p}_v{v:03d}.json"
    pf.parent.mkdir(parents=True, exist_ok=True)
    pf.write_text(dumps(v1[0]["props"]))
    cmd = studio_command(pf)
    obj = {"version": v, "props_file": str(pf), "command": " ".join(cmd),
           "url": "http://localhost:3000 (Remotion picks the next free port if 3000 is busy; see its output)",
           "started": False}
    if not args.dry_run:
        subprocess.Popen(cmd, cwd=REMOTION_DIR, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
        obj["started"] = True
    _out(args, obj, f"Remotion Studio for v{v:03d}: {obj['url']} (scrub only; edits happen in the plan)"
                    + ("" if obj["started"] else f"\nrun: {obj['command']}"))


def cmd_voice(args):
    from .voice.edit import build_clean_voice
    ws = _ws(args)
    p = _proj(ws, args)
    joined = None
    if args.take:
        from .voice.takes import join_takes
        if args.asset:
            raise StudioError("E_VALIDATION", "use --asset or --take, not both")
        joined = join_takes(ws, p, [_transcript_asset(ws, p, t) for t in args.take])
        aid = joined["asset_id"]
    elif args.asset:
        aid = _transcript_asset(ws, p, args.asset)
    else:
        d = ws.project_state_dir(p) / "transcripts"
        ids = sorted({f.name.split(".")[0] for f in d.glob("*.json")
                      if not (read_json(f) or {}).get("derived_from")}) if d.is_dir() else []
        if len(ids) != 1:
            raise StudioError("E_VALIDATION" if ids else "E_NOT_FOUND", f"{len(ids)} transcribed original takes in {p}",
                              "pass --asset <id or path>, or --take once per take to join them" if ids else
                              f"run: rawcut analyze -p {p} --transcribe")
        aid = ids[0]
    r = build_clean_voice(ws, p, aid, denoise=args.denoise, approve=args.approve or [], reject=args.reject or [],
                          restore=args.restore or [])
    lines = [f"clean voice: {r['asset']}  ({r['duration_s']}s, {r['removed_s']}s removed; original untouched)",
             f"denoise: {'applied (DeepFilterNet)' if r['denoise']['applied'] else 'not applied'} — {r['denoise']['reason']}"]
    if joined:
        r["joined"] = joined
        lines[0:0] = [f"joined {len(joined['takes'])} takes: {joined['asset']}"] + [
            f"  {t['at']:7.2f}s  {t['path']}" + ("" if t["channel"] == "both" else
                                                f"  (only the {t['channel']} mic: L+R would cancel)")
            for t in joined["takes"]]
    if r["denoise"].get("warning"):
        lines.append(f"WARNING: {r['denoise']['warning']}")
    lines.append(" #  kind     from    to      status    note")
    for c in r["cuts"]:
        lines.append(f"{c['id']:>2}  {c['kind']:<7} {c['start']:7.2f} {c['end']:7.2f}  {c['status']:<9} {c['note']}")
    for i in r["pending"]:
        c = next(x for x in r["cuts"] if x["id"] == i)
        lines.append(f"QUESTION #{i}: {c['note']}  → cut it: --approve {i}   keep both: --reject {i}")
    lines.append("undo an automatic cut: --restore <#>")
    _out(args, r, "\n".join(lines))


def cmd_generate(args):
    from .generation import generate
    ws = _ws(args)
    _out(args, generate(ws, _proj(ws, args), args.prompt, args.max_usd, execute=args.execute))


def cmd_analytics(args):
    from .analytics import record, report
    ws = _ws(args)
    project = _proj(ws, args)
    if args.action == "report":
        return _out(args, report(ws, project))
    metrics = {k: getattr(args, k) for k in ("views", "likes", "comments", "shares", "saved")
               if getattr(args, k) is not None}
    if args.action == "pull" and metrics:
        raise StudioError("E_VALIDATION", "use analytics record for manual metrics")
    _out(args, record(ws, project, args.version, args.platform, args.id,
                      metrics if args.action == "record" else None))


def cmd_vfx(args):
    from .vfx import make
    ws = _ws(args)
    _out(args, make(ws, _proj(ws, args), args.action, args.asset, box=args.box, text=args.text, y=args.y))


def cmd_stock(args):
    from .stock import local, pexels, pixabay
    provider = {"pexels": pexels, "pixabay": pixabay, "local": local}[args.source]
    from .ingest import ingest, find_asset
    ws = _ws(args)
    projects = ws.list_projects()
    project = _proj(ws, args) if args.project else (projects[0] if len(projects) == 1 else None)
    if args.action == "search":
        r = provider.search(ws, args.query, project=project, kind=args.type, orientation=args.orientation,
                           min_duration=args.min_duration, min_width=args.min_width,
                           min_height=args.min_height, per_page=args.per_page)
        lines = [f"{r.get('credit', args.source.title())} · {r['count']} results"]
        for c in r["candidates"]:
            if args.source == "local":
                lines.append(f"  #{c['number']} {c['path']} @ {c['at']}s · CLIP {c['score']}")
                continue
            duration = f"{c['duration']}s" if args.type == "video" else "still"
            lines.append(f"  #{c['number']} ID {c['id']} {duration} {c['width']}x{c['height']} "
                         f"{c['orientation']} · {c['tags']} · {c['author']} · {c['pageURL']}")
        if r["contact_sheet"]:
            lines.append(f"contact sheet: {r['contact_sheet']}")
        return _out(args, r, "\n".join(lines))
    if args.source == "local":
        raise StudioError("E_VALIDATION", "use the returned local path and time directly in the plan")
    path = provider.fetch(ws, args.query, project=project, kind=args.type)
    rel = ws.rel(path)
    if project:
        asset = find_asset(ws, project, ingest(ws, project), rel)
        if asset["status"] != "ok":
            raise StudioError("E_MEDIA_DECODE", "stock asset could not be probed", details=asset.get("error"))
    else:
        # Shared, unscoped download. Each build ingests shared roots without touching other projects.
        from .probe import probe
        probe(path)
    _out(args, {"source": args.source, "path": rel, "provenance": rel + ".provenance.json"},
         f"{args.source.title()} {args.type} saved: {rel} (provenance next to it)")


def cmd_sound(args):
    ws = _ws(args)
    if args.action == "library":
        from .sound.library import CATALOG, install, metadata
        if args.query:
            return _out(args, [dict(metadata(k), path=ws.rel(install(ws, k))) for k in args.query])
        return _out(args, [metadata(k) for k in CATALOG])
    if args.action == "list":
        from .sound.synth import AMBIENCE, BEDS, UI
        return _out(args, {"ui": UI, "ambience": AMBIENCE, "bed": BEDS},
                    f"ui: {', '.join(UI)}\nambience: {', '.join(AMBIENCE)}\nbed: {', '.join(BEDS)}\n"
                    "(all synthesized by rawcut: no third-party license)")
    from .sound.freesound import fetch
    p = fetch(ws, " ".join(args.query), max_duration=args.max_duration)
    _out(args, {"path": ws.rel(p)}, f"CC0 sound (non-commercial API) saved: {ws.rel(p)} (provenance next to it)")


def cmd_learn(args):
    from .learn import Knowledge
    ws = _ws(args)
    cfg = C.load(ws)
    kn = Knowledge(ws, cfg)
    sub = args.learn_cmd

    def scope_from(a):
        sc = {}
        for k in ("user", "brand", "client", "genre", "platform", "project"):
            v = getattr(a, f"scope_{k}", None)
            if v:
                sc[k] = v
        return sc

    if sub == "feedback":
        p = ws.resolve_project(args.project)
        r = kn.feedback(p, args.version, args.text, kind="approval" if args.approved else ("rejection" if args.rejected else "feedback"))
        return _out(args, r, f"feedback {r['id']} → candidate {r['proposal_id']}")
    if sub == "propose":
        r = kn.add(kind=args.kind, category=args.category, rule=args.rule, check=args.check, observation=args.observation or "",
                   scope=scope_from(args), evidence=args.evidence or [], confirmed=args.confirmed,
                   source={"project": args.source_project, "version": args.source_version})
        return _out(args, r, f"{r['id']} [{r['status']}] conf={r['confidence']}" +
                    (f"\n  check possible conflicts: {r['possible_conflicts']}" if r.get("possible_conflicts") else ""))
    if sub == "list":
        rs = kn.all()
        if args.status:
            rs = [r for r in rs if r["status"] == args.status]
        return _out(args, [{k: r[k] for k in ("id", "status", "kind", "category", "scope", "confidence", "rule")} for r in rs],
                    "\n".join(f"{r['id']} [{r['status']}] {r['category']}/{r['kind']} {r['scope'] or 'global'} "
                              f"conf={r['confidence']}: {r['rule']}" for r in rs) or "(no knowledge yet)")
    if sub == "show":
        return _out(args, kn.get(args.id))
    if sub == "evidence":
        r = kn.add_evidence(args.id, args.evidence, counter=args.counter)
        return _out(args, r, f"{r['id']} [{r['status']}] conf={r['confidence']}")
    if sub == "promote":
        r = kn.promote(args.id, args.reason, confirmed=args.confirmed)
        return _out(args, r, f"{r['id']} → approved")
    if sub == "retire":
        r = kn.retire(args.id, args.reason)
        return _out(args, r, f"{r['id']} → retired")
    if sub == "edit":
        r = kn.edit(args.id, rule=args.rule, check=args.check, observation=args.observation,
                    scope=scope_from(args) or None)
        return _out(args, r, f"{r['id']} edited")
    if sub == "rollback":
        r = kn.rollback(args.id)
        return _out(args, r, f"{r['id']} rolled back to previous revision")
    if sub == "delete":
        kn.delete(args.id)
        return _out(args, {"deleted": args.id}, f"deleted {args.id}")
    if sub == "retrieve":
        sc = scope_from(args)
        if args.project:
            p = ws.resolve_project(args.project)
            sc = {**kn.scope(p), **sc}
        rs = kn.retrieve(sc, include_candidates=args.include_candidates, limit=cfg["learning"]["retrieve_limit"])
        return _out(args, rs, "\n".join(f"{r['id']} [{r['status']}] {r['scope'] or 'global'}: {r['rule']}" for r in rs)
                    or "(nothing applicable)")
    if sub == "review":
        return _out(args, kn.review_candidates())
    if sub == "stats":
        s = kn.stats()
        if args.snapshot:
            s["snapshot"] = str(kn.snapshot_stats())
        return _out(args, s)
    if sub == "fix":
        p = ws.resolve_project(args.project)
        return _out(args, kn.log_fix(p, args.issue, args.fix, args.condition, args.test))
    if sub == "export":
        return _out(args, {"exported": str(kn.export(ws.safe_path(args.out)))})
    if sub == "import":
        return _out(args, {"imported": kn.import_(ws.safe_path(args.src, must_exist=True))})
    if sub == "reset":
        if not args.yes:
            raise StudioError("E_PERMISSION", "reset needs --yes (it is reversible: knowledge is moved to .studio/backups/)")
        return _out(args, {"backup": str(kn.reset())})


# ------------------------------------------------------------------ parser
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="studio.py", description="rawcut video studio — deterministic engine")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--workspace", help="workspace root (default: env RAWCUT_WORKSPACE / cwd / ~/.config/rawcut)")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--version", action="version", version=f"rawcut {__version__}")
    sp = ap.add_subparsers(dest="cmd", required=True)

    def P(name, fn, help_, project=True):
        p = sp.add_parser(name, help=help_)
        p.set_defaults(fn=fn)
        if project:
            p.add_argument("--project", "-p", required=True)
        return p

    from .dashboard.launcher import launch
    p = P("dashboard", launch, "open Rawcut Studio (preview [PROJECT])", project=False)
    p.add_argument("project", nargs="?")
    p.add_argument("--port", type=int, help="preferred loopback port, defaults to 8787")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--status", action="store_true")
    group.add_argument("--stop", action="store_true")
    group.add_argument("--host", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--no-open", action="store_true", help="print URL without launching the browser")
    P("doctor", cmd_doctor, "capability report (tools, versions, limitations)", project=False)
    p = P("init", cmd_init, "create/adopt a workspace (non-destructive)", project=False)
    p.add_argument("--workspace", dest="workspace", required=True)
    p.add_argument("--no-remember", action="store_true")
    P("list-projects", cmd_list_projects, "list projects", project=False)
    p = P("new-project", cmd_new_project, "create project folders", project=False)
    p.add_argument("name")
    p = P("fixtures", cmd_fixtures, "generate original synthetic test media into a project")
    p.add_argument("--no-speech", action="store_true")
    P("ingest", cmd_ingest, "inventory assets (hash, probe, change detection)")
    p = P("analyze", cmd_analyze, "measure footage: shots, quality, faces, loudness, beats, contact sheets")
    p.add_argument("--level", choices=["quick", "standard", "deep"])
    p.add_argument("--quality", default="standard", choices=["draft", "standard", "premium", "master"])
    p.add_argument("--transcribe", action="store_true")
    p.add_argument("--language", help="force ASR language (e.g. hi, en)")
    p.add_argument("--force", action="store_true")
    p.add_argument("--asset", help="analyze one asset (id or path)")
    p.add_argument("--range", help="start-end seconds for focused analysis of long footage")
    p = P("reference", cmd_reference, "build a style profile from reference videos")
    p.add_argument("--record", help="YAML of qualitative observations (after viewing contact sheets)")
    p = P("intake", cmd_intake, "create/refresh intake.yaml (Claude fills it from the request)")
    p.add_argument("--user", help="stable preference profile for this project")
    p.add_argument("--request", help="the user's instruction, verbatim")
    P("context", cmd_context, "compact project context for Claude (assets, analysis, knowledge, versions)")
    p = P("autoplan", cmd_autoplan, "heuristic draft plan (starting point, not creative judgment)")
    p.add_argument("--style", default="montage", choices=["montage", "talking_head", "typography"])
    p.add_argument("--duration", type=float, default=30)
    p.add_argument("--profile", default="vertical")
    p.add_argument("--type-system", default="editorial")
    p.add_argument("--title")
    p.add_argument("--out")
    p = P("build", cmd_build, "compile an edit plan into a new timeline version")
    p.add_argument("--plan", required=True)
    p.add_argument("--instruction", help="revision instruction this version answers")
    p.add_argument("--no-reframe", action="store_true", help="skip auto-reframe computation")
    p = P("validate", cmd_validate, "validate a plan without creating a version")
    p.add_argument("--plan", required=True)
    p = P("render", cmd_render, "render a version (preview or full quality)")
    p.add_argument("--version", default="latest")
    p.add_argument("--quality", choices=["draft", "standard", "premium", "master"])
    p.add_argument("--preview", action="store_true")
    p.add_argument("--rerender", action="store_true")
    p = P("review", cmd_review, "technical QC + review packet; or --record a creative review")
    p.add_argument("--version", default="latest")
    p.add_argument("--render", help="specific render path (default: latest render)")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--serve", action="store_true", help="serve a private browser review on localhost")
    p.add_argument("--port", type=int, default=0)
    mode.add_argument("--record", help="review YAML with rubric scores + evidence")
    p = P("revise", cmd_revise, "start a revision from a version (creates plans/draft.yaml)")
    p.add_argument("--from", dest="from_version", default="latest")
    p.add_argument("--instruction", required=True)
    p = P("diff", cmd_diff, "structural diff between two versions")
    p.add_argument("--a", required=True)
    p.add_argument("--b", required=True)
    p = P("timeline", cmd_timeline, "print a timeline summary")
    p.add_argument("--version", default="latest")
    p = P("approve", cmd_approve, "record EXPLICIT user approval (never infer it)")
    p.add_argument("--version", required=True)
    p.add_argument("--note")
    p = P("deliver", cmd_deliver, "copy QC-passed render to Final/ with captions, editable handoff, manifest")
    p.add_argument("--version", default="latest")
    p.add_argument("--force", action="store_true")
    p.add_argument("--no-editable", action="store_true")
    p.add_argument("--graphics-layer", action="store_true", help="also export graphics as ProRes 4444 alpha")
    P("status", cmd_status, "stage states, versions, next action")
    P("resume", cmd_status, "same as status: shows the next action to resume")
    P("presets", cmd_presets, "list type systems, grades, components, transitions, profiles", project=False)
    p = P("fonts", cmd_fonts, "list fonts, or check shaping/coverage for --text", project=False)
    p.add_argument("--text")
    p.add_argument("--family")
    p.add_argument("--deva-family")
    p = P("motion-preview", cmd_motion_preview, "render sample frames of one component", project=False)
    p.add_argument("--component", required=True)
    p.add_argument("--props", default="{}")
    p.add_argument("--type-system", default="editorial")
    p.add_argument("--platform", default="instagram_reels")
    p.add_argument("--size", default="1080x1920")
    p.add_argument("--duration", type=float, default=4.0)
    p.add_argument("--at", default="0.2,0.6,1.5,3.0")
    p.add_argument("--out")
    p = P("words", cmd_words, "Roman Hinglish word list of a transcript (times, low-confidence); --fix corrections")
    p.add_argument("--asset", help="asset id or path (default: the only transcribed asset)")
    p.add_argument("--fix", action="append", help='correction "OLD@SECONDS=NEW" (repeatable)')
    p = P("sync-check", cmd_sync_check, "measure transcript word-time error against the audio (explainer sync)")
    p.add_argument("--asset", help="asset id or path (default: the only transcribed asset)")
    p.add_argument("--fps", type=float, help="frame rate for the 2-frame verdict (default: render.fps)")
    p = P("studio-preview", cmd_studio_preview, "open Remotion Studio on an explainer version to scrub it")
    p.add_argument("--version", default="latest")
    p.add_argument("--dry-run", action="store_true", help="write props and print the command; don't start it")
    p = P("voice", cmd_voice, "clean a recorded voiceover: AI denoise when noisy, cut pauses/fillers, ask about retakes")
    p.add_argument("--asset", help="original take (id or path; default: the only transcribed original)")
    p.add_argument("--take", action="append", help="join several transcribed takes in this order (repeat per take)")
    p.add_argument("--denoise", choices=["auto", "on", "off"], default="auto")
    p.add_argument("--approve", type=int, action="append", help="cut this repeated line (#)")
    p.add_argument("--reject", type=int, action="append", help="keep this repeated line (#)")
    p.add_argument("--restore", type=int, action="append", help="undo an automatic cut (#)")
    p = P("generate", cmd_generate, "quote one fal image, or reserve budget and run with --execute")
    p.add_argument("--prompt", required=True)
    p.add_argument("--max-usd", required=True, help="cumulative project ceiling")
    p.add_argument("--execute", action="store_true", help="authorize one paid request within budget")
    p = P("analytics", cmd_analytics, "record, pull or compare post metrics for applied rules")
    p.add_argument("action", choices=["record", "pull", "report"])
    p.add_argument("--version", default="latest")
    p.add_argument("--platform", choices=["youtube", "instagram"])
    p.add_argument("--id", help="published video or media ID")
    for key in ("views", "likes", "comments", "shares", "saved"):
        p.add_argument("--" + key, type=int)
    p = P("vfx", cmd_vfx, "track an object, isolate a speaker or place text behind them")
    p.add_argument("action", choices=["track", "cutout", "behind"])
    p.add_argument("--asset", required=True)
    p.add_argument("--box", nargs=4, type=int, metavar=("X", "Y", "W", "H"))
    p.add_argument("--text")
    p.add_argument("--y", type=float, default=0.34)
    p = P("stock", cmd_stock, "search local footage by meaning, Pixabay or Pexels", project=False)
    p.add_argument("action", choices=["search", "fetch"])
    p.add_argument("query", help="search phrase or numeric stock id")
    p.add_argument("--source", choices=["pixabay", "pexels", "local"], default="pixabay")
    p.add_argument("--project", "-p", help="use this project's output size and inventory")
    p.add_argument("--type", choices=["video", "image"], default="video")
    p.add_argument("--orientation", choices=["vertical", "horizontal", "any"])
    p.add_argument("--min-duration", type=float, default=0)
    p.add_argument("--min-width", type=int, default=0)
    p.add_argument("--min-height", type=int, default=0)
    p.add_argument("--per-page", type=int, default=12)
    p.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
    p = P("sound", cmd_sound, "browse or install licensed library sounds, list synths, or fetch a CC0 sound from Freesound", project=False)
    p.add_argument("action", choices=["list", "library", "fetch"])
    p.add_argument("query", nargs="*")
    p.add_argument("--max-duration", type=float, default=20)
    p = P("tts", cmd_tts, "local synthetic narration: Kokoro voices (Hindi, English), or macOS say as a placeholder")
    p.add_argument("--text")
    p.add_argument("--file", help="text file inside the workspace")
    p.add_argument("--voice", help="hf_alpha, hf_beta, hm_omega, hm_psi, af_heart, am_michael, bf_emma, bm_george ...")
    p.add_argument("--speed", type=float, default=1.0)
    p.add_argument("--engine", choices=["auto", "kokoro", "say"], default="auto")
    p = P("dub", cmd_dub, "turn translated, timed subtitles into a voice track aligned to the original")
    p.add_argument("--srt", required=True, help="translated SRT inside the workspace, original timings")
    p.add_argument("--voice")
    p = P("image", cmd_image, "free local text-to-image on Apple Silicon (no upload, no cost)")
    p.add_argument("--prompt", required=True)
    p.add_argument("--size", choices=["vertical", "square", "landscape"], default="vertical")
    p.add_argument("--seed", type=int, default=1)
    p = P("upscale", cmd_upscale, "AI upscale a still or a short clip 2x or 4x, locally")
    p.add_argument("--asset", required=True)
    p.add_argument("--scale", type=int, choices=[2, 4], default=2)
    p.add_argument("--in", dest="start", type=float, default=0.0)
    p.add_argument("--out", dest="end", type=float)
    p.add_argument("--max-seconds", type=float, default=30.0)
    p = P("multicam", cmd_multicam, "sync cameras by sound and draft a plan that switches angles")
    p.add_argument("--cam", action="append", required=True, help="camera asset, repeat per camera (first = main)")
    p.add_argument("--audio", help="separate recorder to use as the sound")
    p.add_argument("--switch", choices=["auto", "speaker", "cadence"], default="auto")
    p.add_argument("--wide", type=int, help="number of the wide camera, used to break up long turns")
    p.add_argument("--min-shot", type=float, default=2.0)
    p.add_argument("--max-shot", type=float, default=9.0)
    p.add_argument("--profile", default="vertical")
    p = P("capture", cmd_capture, "record a website or local app as a product-demo clip")
    p.add_argument("--url", required=True)
    p.add_argument("--steps", help="YAML list of wait, scroll, click, type and zoom steps")
    p.add_argument("--view", choices=["phone", "desktop", "desktop-vertical"], default="phone")
    p.add_argument("--own", action="store_true", help="the page is yours, clear it for commercial use")

    lp = sp.add_parser("learn", help="persistent knowledge: feedback, lessons, retrieval, stats")
    lp.set_defaults(fn=cmd_learn)
    ls = lp.add_subparsers(dest="learn_cmd", required=True)
    x = ls.add_parser("feedback")
    x.add_argument("--project", required=True)
    x.add_argument("--version", type=int)
    x.add_argument("--text", required=True)
    outcome = x.add_mutually_exclusive_group()
    outcome.add_argument("--approved", action="store_true")
    outcome.add_argument("--rejected", action="store_true")
    x = ls.add_parser("propose")
    x.add_argument("--kind", required=True, choices=sorted(["explicit_preference", "inferred_preference", "principle",
                                                             "tool_workaround", "project_constraint"]))
    x.add_argument("--category", required=True, choices=["preference", "editing", "motion", "sound", "style", "project", "tool", "brand"])
    x.add_argument("--rule", required=True)
    x.add_argument("--check", help="QC threshold such as min_text_px=60")
    x.add_argument("--observation")
    x.add_argument("--evidence", action="append")
    x.add_argument("--confirmed", action="store_true", help="the user explicitly stated this as a lasting preference")
    x.add_argument("--source-project")
    x.add_argument("--source-version", type=int)
    for k in ("user", "brand", "client", "genre", "platform", "project"):
        x.add_argument(f"--scope-{k}")
    x = ls.add_parser("list")
    x.add_argument("--status")
    x = ls.add_parser("show")
    x.add_argument("id")
    x = ls.add_parser("evidence")
    x.add_argument("id")
    x.add_argument("--evidence", required=True)
    x.add_argument("--counter", action="store_true")
    x = ls.add_parser("promote")
    x.add_argument("id")
    x.add_argument("--reason", required=True)
    x.add_argument("--confirmed", action="store_true")
    x = ls.add_parser("retire")
    x.add_argument("id")
    x.add_argument("--reason", required=True)
    x = ls.add_parser("edit")
    x.add_argument("id")
    x.add_argument("--rule")
    x.add_argument("--check", help="QC threshold such as min_text_px=60")
    x.add_argument("--observation")
    for k in ("user", "brand", "client", "genre", "platform", "project"):
        x.add_argument(f"--scope-{k}", help="replace scope with supplied scope flags")
    x = ls.add_parser("rollback")
    x.add_argument("id")
    x = ls.add_parser("delete")
    x.add_argument("id")
    x = ls.add_parser("retrieve")
    x.add_argument("--project")
    x.add_argument("--include-candidates", action="store_true")
    for k in ("user", "brand", "client", "genre", "platform"):
        x.add_argument(f"--scope-{k}")
    ls.add_parser("review")
    x = ls.add_parser("stats")
    x.add_argument("--snapshot", action="store_true")
    x = ls.add_parser("fix")
    x.add_argument("--project", required=True)
    x.add_argument("--issue", required=True)
    x.add_argument("--fix", required=True)
    x.add_argument("--condition")
    x.add_argument("--test")
    x = ls.add_parser("export")
    x.add_argument("--out", required=True)
    x = ls.add_parser("import")
    x.add_argument("--src", required=True)
    x = ls.add_parser("reset")
    x.add_argument("--yes", action="store_true")
    return ap


def main(argv: list[str]) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    try:
        from .dashboard.common import cli_job
        with cli_job(args):
            args.fn(args)
        return 0
    except StudioError as e:
        print(dumps(e.to_dict()), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print('{"error": "E_CANCELLED", "message": "interrupted"}', file=sys.stderr)
        return 130
