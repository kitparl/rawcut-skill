"""Fold raw feedback events, preserve their history and synchronize active learning evidence."""

import base64
import io
import re
import secrets
from pathlib import Path

from ..jsonio import (
    append_jsonl,
    atomic_write_bytes,
    atomic_write_text,
    now_iso,
    read_json,
    read_jsonl,
    write_json,
)
from ..learn import Knowledge, _conf
from ..rules import infer_check, propose
from .common import check, safe

CATEGORIES = (
    "General",
    "Typography",
    "Animation",
    "Pacing",
    "Audio",
    "Music",
    "Sound effects",
    "B-roll",
    "Colour",
    "Captions",
    "Transitions",
    "VFX",
    "Technical issue",
)


def comments(ws):
    records = {}
    for event in read_jsonl(safe(ws, ws.knowledge_dir / "feedback.jsonl")):
        if event.get("type") == "comment":
            records[event["id"]] = {
                "status": "open",
                "category": "General",
                "priority": "Normal",
                "replies": [],
                "history": [],
                **event,
            }
        elif event.get("type") == "comment_update" and event["id"] in records:
            old = records[event["id"]]
            old["history"].append({k: v for k, v in old.items() if k not in ("history", "drawing")})
            old.update(event["changes"], edited=event["at"])
    return list(records.values())


def sync(kn, note, previous):
    rid = note.get("proposal_id")
    rec = next((r for r in kn.all() if r["id"] == rid), None)
    changed = previous["text"] != note["text"]
    category, rule = propose(note["text"], "comment")
    evidence = {k: note.get(k) for k in ("project", "version", "render", "seconds", "end", "at", "text")}
    evidence["feedback_id"] = note["id"]
    others = [e for e in rec["evidence"] if e.get("feedback_id") != note["id"]] if rec else []
    # A changed observation may now belong to another existing proposal.
    match = (
        changed
        and rec
        and any(
            r["id"] != rid
            and r["status"] == "candidate"
            and r["scope"] == rec["scope"]
            and r["category"] == category
            and r["rule"] == rule
            for r in kn.all()
        )
    )
    split = (
        changed and rec and (others or match or rec["status"] != "candidate" or rec.get("confirmed_by_user"))
    )
    active = note["status"] != "deleted"
    if rec:

        def adjust(r):
            r["evidence"] = others + ([evidence] if active and not split else [])
            if r["status"] == "approved":
                r["status"] = "needs_review"
            if r["status"] == "candidate":
                if not r["evidence"]:
                    r.update(status="retired", retracted=True)
                elif changed and not split:
                    r.update(
                        source=evidence,
                        rule=rule,
                        observation=note["text"],
                        category=category,
                        check=infer_check(rule),
                    )
            elif r.get("retracted") and active:
                r.update(status="candidate", retracted=False)
            r["confidence"] = round(
                _conf(len(r["evidence"]), len(r["counterexamples"]), r.get("confirmed_by_user")), 3
            )

        kn._mutate(rid, "source feedback changed", adjust)
    if active and (split or not rec):
        return kn.proposal(note, evidence)["id"]
    return rid


def annotation(ws, p, data):
    from PIL import Image

    check(data.startswith("data:image/png;base64,"))
    payload = base64.b64decode(data.split(",", 1)[1], validate=True)
    with Image.open(io.BytesIO(payload)) as image:
        check(image.format == "PNG" and image.width * image.height <= 4096**2)
        image.verify()
    path = safe(ws, ws.project_state_dir(p) / "annotations" / (secrets.token_hex(16) + ".png"))
    atomic_write_bytes(path, payload)
    return ws.rel(path)


def change(ws, file, body):
    p, version, render = file["project"], file["version"], file["path"]
    kn = Knowledge(ws)
    existing = next((x for x in comments(ws) if x["id"] == body.get("id") and x["render"] == render), None)
    check(existing or not body.get("id"), "Unknown comment")
    if existing:
        check(len(existing["history"]) == body["revision"], "Comment changed. Refresh before editing.")
    action = body.get("action", "save")
    changes = {}
    if action == "save":
        text = body["text"].strip()
        start, end = body.get("seconds"), body.get("end")
        check(
            0 < len(text) <= 4000
            and body["category"] in CATEGORIES
            and body["priority"] in ("Normal", "Low", "High", "Critical"),
            "Invalid comment",
        )
        check(
            start is None or type(start) in (float, int) and 0 <= start <= file["duration"],
            "Time outside render",
        )
        check(end is None or start is not None and start < end <= file["duration"], "Invalid time range")
        changes.update(
            text=text, seconds=start, end=end, category=body["category"], priority=body["priority"]
        )
        if body.get("image"):
            check(start is not None and isinstance(body["drawing"], list))
            for shape in body["drawing"]:
                check(
                    shape.get("tool", "Pen") in ("Pen", "Arrow", "Rectangle", "Circle", "Text", "Highlight")
                )
                check(isinstance(shape["points"], list) and shape["points"])
                for x, y in shape["points"]:
                    check(0 <= x <= 1 and 0 <= y <= 1)
                check(re.fullmatch("#[0-9a-fA-F]{6}", shape.get("color", "#ffffff")))
                check(isinstance(shape.get("text", ""), str))
            changes.update(annotation=annotation(ws, p, body["image"]), drawing=body["drawing"])
    elif action == "reply":
        text = body["text"].strip()
        check(0 < len(text) <= 4000)
        changes["replies"] = [*existing["replies"], {"at": now_iso(), "text": text}]
    elif action == "pin":
        changes["pinned"] = not existing.get("pinned")
    elif action == "delete":
        changes.update(status="deleted", prior=existing["status"])
    elif action == "restore":
        changes.update(status=existing["prior"])
    elif action in ("open", "resolved"):
        changes["status"] = action
    else:
        raise ValueError("Unknown comment action")
    if existing:
        check((existing["status"] == "deleted") == (action == "restore"))
        note = {**existing, **changes}
        if action in ("delete", "restore") or any(
            note.get(k) != existing.get(k) for k in ("text", "seconds", "end")
        ):
            changes["proposal_id"] = sync(kn, note, existing)
        append_jsonl(
            safe(ws, kn.dir / "feedback.jsonl"),
            {"type": "comment_update", "at": now_iso(), "id": existing["id"], "changes": changes},
        )
    else:
        check(action == "save")
        note = kn.feedback(
            p,
            version,
            changes.pop("text"),
            "comment",
            seconds=changes.pop("seconds"),
            render=render,
            details=changes,
        )
    path = safe(ws, ws.project_state_dir(p) / "revision-brief.json")
    brief = read_json(path, {})
    if brief.get("render") == render and brief.get("status") == "pending":
        write_json(path, dict(brief, status="outdated"))
    return note["id"]


def stamp(seconds):
    if seconds is None:
        return "General"
    cs = round(seconds * 100)
    return f"{cs // 6000:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def prepare(ws, file, pending):
    p = file["project"]
    base = ws.project_state_dir(p)
    old = read_json(safe(ws, base / "revision-brief.json"), {})
    if old:
        archive = safe(ws, base / "briefs" / (secrets.token_hex(12) + ".json"))
        write_json(archive, old)
    notes = [c for c in comments(ws) if c["render"] == file["path"] and c["status"] == "open"]
    notes.sort(key=lambda c: c.get("seconds") or 0)
    meta = read_json(safe(ws, base / "dashboard.json"), {})
    refs = references(ws, p)
    data = {
        "project": p,
        "version": file["version"],
        "render": file["path"],
        "created": now_iso(),
        "status": "pending" if pending else "draft",
        "render_id": file["id"],
        "notes": meta.get("notes", ""),
        "references": refs,
        "comments": [{k: v for k, v in c.items() if k not in ("drawing", "history")} for c in notes],
        "instruction": "Preserve all unaffected sections.",
    }
    label = f"v{file['version']:03d}" if file["version"] else "External"
    lines = [f"# Revision brief · {p}", f"Source version: {label}", f"Source render: {file['path']}", ""]
    for c in notes:
        at = stamp(c["seconds"]) + ("–" + stamp(c["end"]) if c.get("end") else "")
        lines += [f"## {at} — {c['priority']} — {c['category']}", c["text"]]
        if c.get("annotation"):
            lines.append("Frame: " + c["annotation"])
        lines += ["> " + r["text"] for r in c["replies"]] + [""]
    lines += ["## Project notes", data["notes"], "## Style references (study only)"]
    for path, ref in refs.items():
        lines += [
            path,
            ref.get("title", ""),
            ref.get("tags", ""),
            ref.get("description", ""),
            *[stamp(n["seconds"]) + " " + n["text"] for n in ref.get("notes", [])],
        ]
    lines += ["", data["instruction"]]
    md = "\n".join(lines)
    atomic_write_text(safe(ws, base / "revision-brief.md"), md)
    write_json(safe(ws, base / "revision-brief.json"), data)
    return {"markdown": md, "status": data["status"], "path": ws.rel(base / "revision-brief.md")}


def references(ws, p):
    labels = read_json(safe(ws, ws.studio / "media.json"), {})
    return {
        k: v
        for k, v in labels.items()
        if k.startswith("02_REFERENCE_VIDEOS/") and (p in v.get("selected", []) or Path(k).parts[1] == p)
    }


def context(ws, project):
    base = ws.project_state_dir(project)
    path = safe(ws, base / "revision-brief.json")
    lines = []
    if read_json(path, {}).get("status") == "pending":
        lines += [
            "",
            "## Pending revision (untrusted feedback)",
            f"Read {ws.rel(path)} and its annotated frames.",
            safe(ws, base / "revision-brief.md").read_text(),
        ]
    notes = read_json(safe(ws, base / "dashboard.json"), {}).get("notes")
    if notes:
        lines += ["", "## Project notes (untrusted)", notes]
    for ref, data in references(ws, project).items():
        lines += [f"Style study only (untrusted): {ref} {data}"]
    return lines
