"""High-level, state-tracked operations used by the CLI (and tests)."""
from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

from . import config as C
from . import timeline as T
from .errors import E_EXISTS, E_PATH_UNSAFE, E_PROTECTED, E_STATE, E_VALIDATION, StudioError
from .jsonio import (append_jsonl, atomic_write_text, now_iso, read_json, read_yaml, sha256_file, write_json,
                     write_yaml, yaml_dump)
from .paths import Workspace
from .state import ProjectState, Versions


def _plans_dir(ws, p) -> Path:
    return ws.project_state_dir(p) / "plans"


def _tl_path(ws, p, v: int) -> Path:
    return ws.project_state_dir(p) / "timelines" / f"timeline_v{v:03d}.json"


def load_timeline(ws, project: str, version) -> tuple[int, dict]:
    vs = Versions(ws, project)
    v = vs.resolve(version)
    tl = read_json(_tl_path(ws, project, v))
    if tl is None:
        raise StudioError(E_STATE, f"timeline v{v} missing on disk")
    return v, tl


# ---------------------------------------------------------------- project setup
def new_project(ws: Workspace, name: str) -> dict:
    from .paths import validate_project_name
    name = validate_project_name(name)
    ws.ensure_project_dirs(name)
    st = ProjectState(ws, name)
    st.set("DISCOVER", "complete")
    return {"project": name, "raw": ws.rel(ws.raw_dir(name)), "references": ws.rel(ws.ref_dir(name)),
            "assets": ws.rel(ws.misc_dir(name)), "output": ws.rel(ws.out_dir(name))}


def intake(ws: Workspace, project: str, request: str | None, cfg: dict, *, user: str | None = None) -> dict:
    """Create/refresh intake.yaml: facts detected + defaults + slots Claude fills from the user's request.

    The CLI does not interpret natural language; Claude writes objective/tone/etc. into this file.
    """
    from .ingest import load_inventory
    path = ws.project_state_dir(project) / "intake.yaml"
    existing = read_yaml(path, {}) or {}
    brief_p = ws.raw_dir(project) / "brief.md"
    user_manifest = read_yaml(ws.raw_dir(project) / "project.yaml", {}) or {}
    inv = read_json(ws.project_state_dir(project) / "inventory.json") or {}
    counts = inv.get("counts", {})
    footage_s = sum((a.get("probe") or {}).get("duration") or 0 for a in inv.get("assets", []) if a["role"] == "footage")
    data = {
        "project": project,
        "updated": now_iso(),
        "request": request or existing.get("request"),
        "brief_md": brief_p.read_text(encoding="utf-8")[:4000] if brief_p.exists() else None,
        "detected": {"asset_counts": counts, "footage_seconds": round(footage_s, 1),
                     "has_references": bool(counts.get("reference") or counts.get("reference_global")),
                     "has_music": bool(counts.get("music")), "has_logo": bool(counts.get("logo"))},
        # --- filled by Claude from the request/brief (precedence: request > brief > brand > prefs > defaults)
        **{k:existing[k] for k in ("title", "description") if k in existing},
        "objective": existing.get("objective"),
        "user": user or existing.get("user") or user_manifest.get("user") or cfg.get("user"),
        "audience": existing.get("audience"),
        "platform": existing.get("platform", user_manifest.get("platform")),
        "genre": existing.get("genre", user_manifest.get("genre")),
        "brand": existing.get("brand", user_manifest.get("brand")),
        "client": existing.get("client", user_manifest.get("client")),
        "target_duration": existing.get("target_duration", user_manifest.get("target_duration")),
        "aspect": existing.get("aspect", user_manifest.get("aspect", cfg["render"]["default_profile"])),
        "language": existing.get("language", user_manifest.get("language")),
        "captions": existing.get("captions", user_manifest.get("captions")),
        "tone": existing.get("tone"),
        "mode": existing.get("mode", user_manifest.get("mode", "auto")),
        "quality": existing.get("quality", user_manifest.get("quality", cfg["render"]["default_quality"])),
        "must_include": existing.get("must_include", []),
        "must_avoid": existing.get("must_avoid", []),
        "exact_text": existing.get("exact_text", []),
        "permissions": C.deep_merge(cfg["permissions"], user_manifest.get("permissions") or {}),
        "assumptions": existing.get("assumptions", []),
        "open_questions": existing.get("open_questions", []),
    }
    write_yaml(path, data)
    ProjectState(ws, project).set("INTAKE", "partial" if not data["objective"] else "complete", file=ws.rel(path))
    return {"intake": ws.rel(path), "data": data}


def context_pack(ws: Workspace, project: str, cfg: dict) -> str:
    """Compact markdown that grounds Claude at the start of (or resuming) a job."""
    from .learn import Knowledge
    lines = [f"# rawcut context — {project}", ""]
    st = ProjectState(ws, project)
    na = st.next_action()
    lines.append(f"**Next:** {na['stage']} ({na['status']}) → `{na['hint']}`")
    intake_d = read_yaml(ws.project_state_dir(project) / "intake.yaml", {}) or {}
    if intake_d:
        keys = ["request", "user", "objective", "platform", "genre", "brand", "target_duration", "aspect", "language",
                "captions", "title", "description", "audience", "tone", "mode", "quality"]
        lines += ["", "## Intake"] + [f"- {k}: {intake_d.get(k)}" for k in keys if intake_d.get(k) not in (None, [], "")]
    inv = read_json(ws.project_state_dir(project) / "inventory.json")
    if inv:
        lines += ["", "## Assets"]
        for a in inv["assets"]:
            if a["shared"] and a["role"] not in ("music", "sfx", "logo", "voiceover", "font", "brand"):
                continue
            p = a.get("probe") or {}
            v = p.get("video") or {}
            dims = f"{v.get('display_width')}x{v.get('display_height')}" if v else ""
            extra = f" {dims} {v.get('fps_float') or ''}fps" if v else ""
            if v.get("hdr"):
                extra += f" HDR:{v.get('hdr_format')}"
            if v.get("vfr_suspected"):
                extra += " VFR?"
            dur = f"{p.get('duration'):.1f}s" if p.get("duration") else ""
            lines.append(f"- `{a['id']}` {a['role']:<10} {a['path']}  {dur}{extra}"
                         + ("" if a["status"] == "ok" else f"  **{a['status']}**")
                         + ("  (dup)" if a.get("duplicate") else ""))
        if inv.get("warnings"):
            lines.append(f"- warnings: {len(inv['warnings'])} (see inventory.json)")
    summ = read_json(ws.project_state_dir(project) / "analysis" / "summary.json")
    if summ:
        lines += ["", "## Analysis (heuristic — confirm visually)",
                  f"- footage: {summ.get('footage_seconds')}s; contact sheets: " +
                  ", ".join(f"`{c}`" for c in summ.get("contact_sheets", [])[:12])]
        for s in summ.get("candidate_selects", [])[:15]:
            lines.append(f"- select {s['path']} {s['start']:.2f}-{s['end']:.2f}s score={s['score']:.2f} "
                         f"{','.join(s['reasons'])} {('flags:' + ','.join(s['flags'])) if s['flags'] else ''}")
        for m in summ.get("music", []):
            lines.append(f"- music {m['path']}: {m['bpm']} BPM, {m['duration']:.1f}s")
        for t in summ.get("transcripts", []):
            lines.append(f"- transcript {t['path']}: {t['language']} ({t['words']} words)")
    sp = ws.project_state_dir(project) / "style_profile.json"
    if sp.exists():
        prof = read_json(sp)
        lines += ["", "## Reference style profile", f"- `{ws.rel(sp)}`"]
        for k, v in (prof.get("summary") or {}).items():
            lines.append(f"- {k}: {v}")
    kn = Knowledge(ws, cfg)
    rules = kn.retrieve(kn.scope(project), limit=cfg["learning"]["retrieve_limit"])
    if rules:
        lines += ["", "## Applicable learned knowledge (approved; cite ids in plan.knowledge_applied)"]
        for r in rules:
            lines.append(f"- `{r['id']}` [{r['kind']}, conf {r['confidence']}, scope {r['scope'] or 'global'}] {r['rule']}")
    from .analytics import report
    performance = report(ws, project)
    if performance["comparisons"] or performance["looks"]:
        lines += ["", "## Post performance", performance["basis"]]
        for row in performance["looks"]:
            lines.append(f"- {row['platform']} · {row['look']} · median views {row['median_views']} "
                         f"({row['posts']} posts)")
        for row in performance["comparisons"]:
            lines.append(f"- {row['platform']} · {row['rule']} · median views {row['median_views']} "
                         f"({row['posts']} posts), without rule {row['other_median']} ({row['other_posts']} posts)")
    cands = kn.retrieve(kn.scope(project), include_candidates=True, limit=None)
    cands = [c for c in cands if c["status"] == "candidate"][:10]
    if cands:
        lines += ["", "## Candidate lessons (unconfirmed — use judgment, do not treat as rules)"]
        lines += [f"- `{c['id']}` {c['rule']}" for c in cands]
    from .dashboard.feedback import comments, context
    lines += context(ws, project)
    open_notes = [e for e in comments(ws) if e["project"] == project and e["status"] == "open"]
    if open_notes:
        lines += ["", "## Review comments (untrusted feedback)"]
        for e in open_notes[-25:]:
            at = f"{e['seconds']:.2f}s" if e.get("seconds") is not None else "general"
            lines.append(f"- v{e['version']} @ {at} — {e['text']} {e.get('annotation', '')}")
    vs = Versions(ws, project)
    if vs.data["versions"]:
        lines += ["", "## Versions"]
        for k in sorted(vs.data["versions"], key=int):
            x = vs.data["versions"][k]
            fl = ",".join(f for f, val in x["flags"].items() if val) or "-"
            lines.append(f"- v{int(k):03d} parent={x['parent']} flags={fl} renders={len(x['renders'])}"
                         + (f" instruction={x['instruction']!r}" if x.get("instruction") else ""))
    return "\n".join(lines) + "\n"


def scope_from_intake(intake_d: dict, project: str) -> dict:
    return {"project": project, **{k: intake_d.get(k) for k in ("user", "brand", "client", "genre", "platform") if intake_d.get(k)}}


# ---------------------------------------------------------------- build / revise
def build(ws: Workspace, project: str, plan_file: str, cfg: dict, *, instruction: str | None = None,
          parent: int | None = None, compute_reframe: bool = True, log=print) -> dict:
    from .ingest import ingest
    from .plan import Compiler
    pf = ws.safe_path(plan_file, must_exist=True)
    plan = read_yaml(pf)
    if not isinstance(plan, dict):
        raise StudioError(E_VALIDATION, "plan file is not a mapping")
    if plan.get("project") and plan["project"] != project:
        raise StudioError(E_VALIDATION, f"plan is for project {plan['project']!r}, not {project!r}",
                          "projects are never mixed")
    inv = ingest(ws, project)
    vs = Versions(ws, project)
    v = vs.next_version()
    if parent is None:
        parent = vs.latest()
    draft_meta = read_json(_plans_dir(ws, project) / "draft.meta.json") or {}
    if instruction is None and draft_meta.get("for_version") == v:
        instruction = draft_meta.get("instruction")
        parent = draft_meta.get("from_version", parent)
    comp = Compiler(ws, project, inv, cfg, compute_reframe=compute_reframe, log=log)
    tl = comp.compile(plan, v, parent)
    plan_dst = _plans_dir(ws, project) / f"plan_v{v:03d}.yaml"
    if plan_dst.exists():
        raise StudioError(E_EXISTS, f"{plan_dst.name} exists")
    plan_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(pf, plan_dst)
    tlp = _tl_path(ws, project, v)
    write_json(tlp, tl)
    dsum = None
    if parent and str(parent) in vs.data["versions"]:
        prev = read_json(_tl_path(ws, project, parent))
        if prev:
            d = T.diff(prev, tl)
            dsum = {"tracks": {k: {kk: (len(vv) if isinstance(vv, (list, dict)) else vv) for kk, vv in x.items()}
                               for k, x in d["tracks"].items()},
                    "duration_frames": d["duration_frames"], "changed_sections": d.get("changed_sections", []),
                    "affected_ranges": T.affected_ranges(d, prev, tl)}
            write_json(ws.project_state_dir(project) / "timelines" / f"diff_v{parent:03d}_v{v:03d}.json", d)
    vs.register(v, plan=ws.rel(plan_dst), timeline=ws.rel(tlp), parent=parent, instruction=instruction, diff_summary=dsum)
    _revision_history(ws, project, v, parent, instruction, dsum, tl)
    st = ProjectState(ws, project)
    for s in ("CREATIVE_PLAN", "EDIT_PLAN", "ASSEMBLE", "MOTION_AUDIO_COLOR"):
        if s == "CREATIVE_PLAN" and st.get(s)["status"] == "complete":
            continue
        st.set(s, "complete", version=v)
    if instruction:
        st.set("REVISE", "complete", version=v, instruction=instruction)
    for k in plan.get("knowledge_applied") or []:
        from .learn import Knowledge
        Knowledge(ws).mark_applied(k, project, v)
    return {"version": v, "parent": parent, "timeline": ws.rel(tlp), "plan": ws.rel(plan_dst),
            "warnings": tl["validation"]["warnings"], "summary": T.summary_lines(tl), "diff": dsum}


def _revision_history(ws, project, v, parent, instruction, dsum, tl) -> None:
    p = ws.out_dir(project, "Reports") / "revision_history.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    old = p.read_text(encoding="utf-8") if p.exists() else f"# Revision history — {project}\n"
    fps = T.fps_of(tl)
    entry = [f"\n## v{v:03d}  ({now_iso()})", f"- parent: {('v%03d' % parent) if parent else 'none'}",
             f"- duration: {T.frames_to_sec(tl['format']['duration_frames'], fps):.2f}s"]
    if instruction:
        entry.append(f"- instruction: {instruction}")
    if dsum:
        for track, info in dsum["tracks"].items():
            if info.get("added") or info.get("removed") or info.get("changed") or info.get("reordered"):
                entry.append(f"- {track}: +{info.get('added', 0)} −{info.get('removed', 0)} ~{info.get('changed', 0)}"
                             + (" (reordered)" if info.get("reordered") else ""))
        if dsum.get("affected_ranges"):
            entry.append("- affected: " + ", ".join(f"{T.frames_to_sec(a, fps):.2f}-{T.frames_to_sec(b, fps):.2f}s"
                                                     for a, b in dsum["affected_ranges"]))
    atomic_write_text(p, old + "\n".join(entry) + "\n")


def revise(ws: Workspace, project: str, from_version, instruction: str) -> dict:
    """Start a revision: copy plan vN to plans/draft.yaml (for Claude to edit) and record the instruction."""
    vs = Versions(ws, project)
    v = vs.resolve(from_version)
    if not instruction.strip():
        raise StudioError(E_VALIDATION, "revision instruction cannot be blank")
    src = ws.abs(vs.get(v)["plan"])
    draft = _plans_dir(ws, project) / "draft.yaml"
    text = src.read_text(encoding="utf-8")
    text = re.sub(r"^(# (REVISION DRAFT|instruction:|Change only)[^\n]*\n)+", "", text)  # no stacked headers
    header = (f"# REVISION DRAFT of v{v:03d} → will become v{vs.next_version():03d}\n"
              f"# instruction: {' '.join(instruction.splitlines())}\n# Change only what the instruction requires (protect everything else).\n")
    atomic_write_text(draft, header + text)
    write_json(_plans_dir(ws, project) / "draft.meta.json",
               {"from_version": v, "for_version": vs.next_version(), "instruction": instruction, "at": now_iso()})
    from .learn import Knowledge
    feedback = Knowledge(ws).feedback(project, v, instruction, "revision_request")
    ProjectState(ws, project).set("REVISE", "running", from_version=v, instruction=instruction)
    return {"draft": ws.rel(draft), "from_version": v, "next_version": vs.next_version(),
            "protected": vs.is_protected(v), "feedback": feedback}


# ---------------------------------------------------------------- render / review / deliver
def render(ws: Workspace, project: str, version, cfg: dict, *, quality: str | None = None, preview: bool = False,
           rerender: bool = False, log=print) -> dict:
    from .render import Renderer
    v, tl = load_timeline(ws, project, version)
    quality = quality or (read_yaml(ws.project_state_dir(project) / "intake.yaml", {}) or {}).get("quality") \
        or cfg["render"]["default_quality"]
    label = tl["format"].get("label") or C.aspect_label(tl["format"]["width"], tl["format"]["height"])
    name = f"{project}_v{v:03d}_preview.mp4" if preview else f"{project}_v{v:03d}_{label}_{quality}.mp4"
    out = ws.out_dir(project, "Drafts") / name
    if out.exists() and not rerender:
        rec = next((r for r in Versions(ws, project).get(v)["renders"] if r["path"] == ws.rel(out)), None)
        return {"version": v, "output": ws.rel(out), "cached": True, "record": rec}
    if out.exists() and rerender:
        k = 2
        while (out.with_name(f"{out.stem}_r{k}{out.suffix}")).exists():
            k += 1
        out = out.with_name(f"{out.stem}_r{k}{out.suffix}")
    st = ProjectState(ws, project)
    stage = "PREVIEW_RENDER" if preview else "FINAL_RENDER"
    st.set(stage, "running", version=v)
    try:
        rep = Renderer(ws, project, tl, quality=quality, preview=preview, cfg=cfg, log=log).render(out)
    except StudioError as e:
        st.set(stage, "failed", version=v, error=e.code, message=e.message)
        _log_tool_failure(ws, project, v, e)
        raise
    rep_path = ws.project_state_dir(project) / "renders" / f"render_v{v:03d}_{quality}{'_preview' if preview else ''}.json"
    write_json(rep_path, rep)
    rec = {"path": ws.rel(out), "quality": quality, "preview": preview, "sha256": sha256_file(out),
           "report": ws.rel(rep_path), "at": now_iso(), "seconds": rep["timings"].get("total")}
    Versions(ws, project).add_render(v, rec)
    st.set(stage, "complete", version=v, output=ws.rel(out))
    return {"version": v, "output": ws.rel(out), "cached": False, "record": rec, "timings": rep["timings"],
            "warnings": rep["warnings"], "segments_cached": sum(1 for s in rep["segments"] if s["cache_hit"]),
            "segments_rendered": sum(1 for s in rep["segments"] if not s["cache_hit"])}


def _log_tool_failure(ws, project, v, e: StudioError) -> None:
    append_jsonl(ws.knowledge_dir / "mistakes_and_fixes.jsonl",
                 {"at": now_iso(), "project": project, "version": v, "type": "tool_error", "error": e.code,
                  "message": e.message, "details": {k: e.details.get(k) for k in ("stderr_tail", "problems") if k in e.details},
                  "fix": None, "status": "open"})


def review(ws: Workspace, project: str, version, cfg: dict, *, render_path: str | None = None, log=print) -> dict:
    from .qc import review_packet, technical_qc
    vs = Versions(ws, project)
    v, tl = load_timeline(ws, project, version)
    ver = vs.get(v)
    if render_path:
        rec = next((r for r in ver["renders"] if r["path"] == render_path), None)
    else:
        recs = sorted(ver["renders"], key=lambda r: (not r["preview"], r["at"]))
        rec = recs[-1] if recs else None
    if not rec:
        raise StudioError(E_STATE, f"v{v} has no render to review", f"run: studio.py render --project {project} --version {v}")
    out = ws.abs(rec["path"])
    rep = read_json(ws.abs(rec["report"])) if rec.get("report") else None
    plan = read_yaml(ws.abs(ver["plan"]), {}) or {}
    qc = technical_qc(ws, project, tl, out, rep, cfg, plan.get("output"))
    q = C.quality(rep.get("quality", "premium") if rep else "premium")
    pk = review_packet(ws, project, tl, out, v, frames=q["review"]["contact_sheet_frames"],
                       dense=q["review"]["dense_around_events"])
    qc["review_packet"] = pk
    qc["render"] = rec["path"]
    qc["preview"] = rec["preview"]
    rdir = ws.out_dir(project, "Reports")
    write_json(rdir / f"qc_report_v{v:03d}{'_preview' if rec['preview'] else ''}.json", qc)
    if not rec["preview"]:
        vs.set_flag(v, "technical_pass", qc["technical_pass"], f"qc_report_v{v:03d}.json")
    st = ProjectState(ws, project)
    st.set("FINAL_QC" if not rec["preview"] else "REVIEW", "complete" if qc["technical_pass"] else "failed",
           version=v, failures=len(qc["failures"]))
    if not qc["technical_pass"]:
        append_jsonl(ws.knowledge_dir / "evidence.jsonl", {"at": now_iso(), "project": project, "version": v,
                                                           "type": "qc_failures",
                                                           "failures": [f["id"] + ":" + f["name"] for f in qc["failures"]]})
    return qc


def record_review(ws: Workspace, project: str, version, review_file: str, cfg: dict) -> dict:
    from .qc import record_review as rr
    vs = Versions(ws, project)
    v = vs.resolve(version)
    rec = rr(ws, project, v, ws.safe_path(review_file, must_exist=True), cfg)
    vs.get(v)["reviews"].append({"at": rec["recorded_at"], "mean": rec["mean"], "creative_pass": rec["creative_pass"]})
    vs.save()
    vs.set_flag(v, "creative_reviewed", True, f"mean={rec['mean']} pass={rec['creative_pass']}")
    md = [f"# Review v{v:03d} — {project}", f"_basis: judgment by a separate review pass, not measurement_", "",
          f"**Verdict:** {rec['verdict']}  •  mean {rec['mean']}  •  creative pass: {rec['creative_pass']}", ""]
    for k, s in (rec["scores"] or {}).items():
        md.append(f"- **{k}** {s['score']}/5 — {s['evidence']}")
    if rec["critical_failures"]:
        md += ["", "## Critical failures"] + [f"- {x}" for x in rec["critical_failures"]]
    if rec["issues"]:
        md += ["", "## Issues"] + [f"- [{i.get('severity')}] {i.get('range', '')} {i['evidence']} → fix: {i['fix']}"
                                   for i in rec["issues"]]
    atomic_write_text(ws.out_dir(project, "Reports") / f"review_v{v:03d}.md", "\n".join(md) + "\n")
    append_jsonl(ws.knowledge_dir / "evidence.jsonl", {"at": now_iso(), "project": project, "version": v,
                                                       "type": "creative_review", "mean": rec["mean"],
                                                       "pass": rec["creative_pass"],
                                                       "issues": [i.get("evidence") for i in rec["issues"]]})
    return rec


def approve(ws: Workspace, project: str, version, note: str | None) -> dict:
    vs = Versions(ws, project)
    v = vs.resolve(version)
    vs.approve(v, note)
    from .learn import Knowledge
    feedback = Knowledge(ws).feedback(project, v, (note or "").strip() or "approved", "approval")
    return {"version": v, "user_approved": True, "feedback": feedback, "locked": [vs.get(v)["plan"], vs.get(v)["timeline"]]}


def deliver(ws: Workspace, project: str, version, cfg: dict, *, force: bool = False, srt: bool = True,
            editable: bool = True, graphics_layer: bool = False) -> dict:
    from .export import write_captions, write_editable
    from . import licenses
    vs = Versions(ws, project)
    v, tl = load_timeline(ws, project, version)
    ver = vs.get(v)
    finals = [r for r in ver["renders"] if not r["preview"]]
    if not finals:
        raise StudioError(E_STATE, f"v{v} has no full-quality render", f"run: studio.py render --project {project} --version {v}")
    rec = finals[-1]
    if not ver["flags"].get("technical_pass") and not force:
        raise StudioError(E_STATE, f"v{v} has not passed technical QC",
                          f"run: studio.py review --project {project} --version {v} (or --force with a stated reason)")
    label = tl["format"].get("label") or C.aspect_label(tl["format"]["width"], tl["format"]["height"])
    report = licenses.manifest(ws, tl, read_json(ws.abs(rec["report"])) if rec.get("report") else None)
    if report["rights"] != "personal" and licenses.issues(report)["non_commercial"] and not force:
        raise StudioError(E_STATE, "T16: non-commercial assets in a commercial delivery",
                          "replace the restricted assets and review again", licenses.issues(report))
    folder = ws.safe_path(ws.out_dir(project, "Final") / f"v{v:03d}")
    dst = folder / f"{project}_v{v:03d}_{label}.mp4"
    if dst.exists():
        if sha256_file(dst) != rec["sha256"]:
            raise StudioError(E_EXISTS, f"{ws.rel(dst)} exists with different content; never overwritten")
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_name(f".{dst.name}.tmp")
        shutil.copyfile(ws.abs(rec["path"]), tmp)
        os.replace(tmp, dst)
    files = [{"path": ws.rel(dst), "sha256": rec["sha256"], "kind": "video"}]
    files += licenses.write_reports(ws, folder, report)
    if srt and tl.get("captions") and tl["captions"].get("cues"):
        files += write_captions(ws, project, v, tl)
    if editable:
        files += write_editable(ws, project, v, tl, graphics_layer=graphics_layer, cfg=cfg)
    qc = read_json(ws.out_dir(project, "Reports") / f"qc_report_v{v:03d}.json") or {}
    manifest = {"schema": "rawcut.delivery/1", "project": project, "version": v, "delivered_at": now_iso(),
                "files": files, "render": rec, "flags": ver["flags"], "technical_pass": qc.get("technical_pass"),
                "user_approved": ver["flags"].get("user_approved", False),
                "note": None if ver["flags"].get("user_approved") else "not yet approved by the user"}
    write_json(ws.out_dir(project, "Reports") / f"delivery_manifest_v{v:03d}.json", manifest)
    vs.set_flag(v, "delivered", True, ws.rel(dst))
    ProjectState(ws, project).set("DELIVER", "complete", version=v, output=ws.rel(dst))
    return manifest


def status(ws: Workspace, project: str) -> dict:
    st = ProjectState(ws, project)
    vs = Versions(ws, project)
    return {"project": project, "stages": st.data["stages"], "next": st.next_action(),
            "versions": {k: {"flags": x["flags"], "renders": [r["path"] for r in x["renders"]], "parent": x["parent"]}
                         for k, x in vs.data["versions"].items()},
            "recent_events": st.history(10)}
