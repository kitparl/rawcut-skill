"""Explicit allowlist of Studio operations. No browser-provided filesystem paths or commands."""

import os
import re
import subprocess
from pathlib import Path

from .. import analytics, config, licenses, ops, reference, timeline
from ..ingest import ingest
from ..jsonio import now_iso, read_json, read_jsonl, read_yaml, write_json, write_yaml
from ..learn import SCOPE_KEYS, Knowledge
from ..paths import validate_project_name
from ..sound import library, synth
from ..stock import local, pexels, pixabay
from ..tools import capability_report
from . import feedback, index
from .common import check, safe
from .media import destinations


def audit(ws, *paths):
    for path in paths:
        safe(ws, path)
        for base, dirs, files in os.walk(path):
            check(
                not any((Path(base) / f).is_symlink() for f in dirs + files),
                "Remove symlinks from managed folders first",
            )


def text(v):
    check(isinstance(v, str) and len(v) <= 20000 and "\0" not in v)
    v.encode()
    return v.strip()


def update_rule(ws, b):
    kn = Knowledge(ws)
    rid, action = b["id"], b["action"]
    rec = kn.get(rid)
    check(re.fullmatch(r"kr_[\w-]+", rid))
    if action == "approve":
        check(rec["evidence"] or not rec.get("retracted"))
        return kn.promote(rid, "Confirmed in Studio", confirmed=True)
    if action in ("retire", "reject"):
        return kn.retire(rid, "Rejected in Studio" if action == "reject" else "Retired in Studio")
    if action == "rollback":
        check(
            rec["history"] and rec["history"][-1]["change"] in ("edit", "retire", "promote"),
            "Only manual decisions can be rolled back",
        )
        return kn.rollback(rid)
    check(action == "edit")
    scope = {k: text(v) for k, v in b["scope"].items() if k in SCOPE_KEYS and text(v)}
    return kn.edit(rid, rule=text(b["rule"]), check=b.get("check"), scope=scope)


def run(studio, action, b):
    ws = studio.ws
    p = b.get("project")
    settings = safe(ws, ws.studio / "config/dashboard.json")
    cache = safe(ws, ws.cache_dir / "dashboard")
    safe(ws, ws.studio / "config/studio.yaml")
    if action == "doctor":
        return dict(
            **capability_report(),
            cache=sum(x.stat().st_size for x in index.tree(ws, cache)),
            port=studio.server_port,
            profiles=config.export_profiles()["profiles"],
        )
    if action == "settings":
        check(
            b["proxy"] in (480, 720, 1080) and b["thumbnail"] in (320, 480, 720) and 1 <= b["port"] <= 65535
        )
        # Older clients save a workspace default. Personal overrides stay in the browser.
        theme = b.get("theme", read_json(settings, {}).get("theme", "Light"))
        check(theme in ("Light", "Charcoal", "Midnight") and b["aspect"] in config.export_profiles()["profiles"])
        prefs = {k: b[k] for k in ("proxy", "thumbnail", "port", "aspect")}
        write_json(settings, {**prefs, "theme": theme})
        return
    if action == "cleanup":
        for path in cache.glob("*"):
            if re.fullmatch(r"[a-f0-9]{32}-(thumb|wave|strip|proxy)-\d+-\d+\.(jpg|png|mp4|m4a)", path.name):
                safe(ws, path).unlink(missing_ok=True)
        return
    if action == "workspace":
        return subprocess.run(["open", str(ws.root)], check=True).returncode
    if action == "create":
        p = validate_project_name(text(p))
        check(p.casefold() not in [n.casefold() for n in ws.list_projects()], "Project already exists")
        check(
            p.casefold()
            not in (
                "music",
                "sfx",
                "fonts",
                "voiceovers",
                "logos",
                "stock_assets",
                "brand_assets",
                "global_style_references",
            )
        )
        for dest in (*destinations(ws, p).values(), ws.project_state_dir(p), ws.out_dir(p)):
            safe(ws, dest)
        audit(ws, ws.project_state_dir(p), ws.raw_dir(p), ws.out_dir(p))
        ops.new_project(ws, p)
        cfg = config.load(ws)
        cfg["render"]["default_profile"] = read_json(settings, {}).get(
            "aspect", cfg["render"]["default_profile"]
        )
        ops.intake(ws, p, None, cfg)
        return p
    if action == "sounds":
        return {"library": [library.metadata(k) for k in library.CATALOG], "synth": synth.NAMES}
    if action == "sound":
        audit(ws, ws.shared_misc_dir("Music"), ws.shared_misc_dir("SFX"))
        name = b["name"]
        if b.get("synth"):
            check(name in synth.NAMES and 0.1 <= b["duration"] <= 120)
            path = synth.ensure_sound(ws, name, b["duration"])
        else:
            path = library.install(ws, name)
        return ws.rel(path)
    audit(ws, ws.knowledge_dir)
    if action == "rules":
        return Knowledge(ws).all()
    if action == "rule":
        return update_rule(ws, b)
    if action == "history":
        return read_jsonl(ws.knowledge_dir / "analytics.jsonl")
    if action in ("media", "reveal", "rights", "fileText"):
        f = studio.file(b["file"])
        path = safe(ws, ws.root / f["path"])
        if action == "reveal":
            return subprocess.run(["open", "-R", str(path)], check=True).returncode
        if action == "rights":
            for side in (
                path.with_suffix(".provenance.json"),
                Path(str(path) + ".provenance.json"),
                path.parent / "LICENSES.md",
            ):
                safe(ws, side)
            return licenses.resolve(ws, path, f["kind"])
        if action == "fileText":
            check(path.suffix.lower() in index.EXPORTS - {".pdf"})
            with path.open(errors="replace") as stream:
                return stream.read(200000)
        store = safe(ws, ws.studio / "media.json")
        labels = read_json(store, {})
        entry = labels.setdefault(f["path"], {})
        for k in ("title", "description", "tags", "licenseNote"):
            if k in b:
                entry[k] = text(b[k])
        if "favourite" in b:
            entry["favourite"] = bool(b["favourite"])
        if b.get("note"):
            check(f["bucket"] == "References" and 0 <= b["seconds"] <= (f["duration"] or 0))
            entry.setdefault("notes", []).append(
                {"seconds": b["seconds"], "text": text(b["note"]), "at": now_iso()}
            )
        if "selected" in b:
            check(f["bucket"] == "References" and set(b["selected"]) <= set(ws.list_projects()))
            entry["selected"] = b["selected"]
        write_json(store, labels)
        return
    p = validate_project_name(p)
    check(p in ws.list_projects(), "Project unavailable")
    base = safe(ws, ws.project_state_dir(p))
    safe(ws, ws.raw_dir(p) / "project.yaml")
    safe(ws, base / "intake.yaml")
    safe(ws, base / "versions.json")
    if action == "folder":
        return subprocess.run(["open", str(safe(ws, ws.raw_dir(p)))], check=True).returncode
    if action == "project":
        path = safe(ws, base / "dashboard.json")
        data = read_json(path, {})
        for k in ("archived", "pinned", "notes", "status"):
            if k in b:
                data[k] = bool(b[k]) if k in ("archived", "pinned") else text(b[k])
        if "intake" in b:
            path_intake = base / "intake.yaml"
            if not path_intake.exists():
                safe(ws, ws.raw_dir(p) / "brief.md")
                safe(ws, base / "inventory.json")
                safe(ws, base / "state.json")
                safe(ws, base / "events.jsonl")
                ops.intake(ws, p, None, config.load(ws))
            intake = read_yaml(path_intake)
            for k, value in b["intake"].items():
                check(
                    k in index.FIELDS
                    and (isinstance(value, str) or k == "captions" and isinstance(value, (dict, bool)))
                )
                if k == "aspect" and value:
                    check(
                        value in config.export_profiles()["profiles"]
                        or value in ("9:16", "16:9", "1:1", "4:5"),
                        "Use a Rawcut aspect profile, e.g. vertical or landscape",
                    )
                intake[k] = text(value) if isinstance(value, str) else value
            intake["updated"] = now_iso()
            write_yaml(path_intake, intake)
        write_json(path, data)
        return
    if action == "briefRead":
        return {
            "markdown": safe(ws, base / "revision-brief.md").read_text(),
            "status": read_json(safe(ws, base / "revision-brief.json"))["status"],
        }
    if action in ("comment", "brief", "approve", "qc", "diff"):
        f = studio.file(b["file"])
        check(f["render"] and f["project"] == p)
        v = f["version"]
        if action == "comment":
            return feedback.change(ws, f, b)
        if action == "brief":
            return feedback.prepare(ws, f, b["pending"] is True)
        if action == "approve":
            check(f.get("registered") and b["confirm"] == f"Approve v{v:03d}")
            ver = ops.Versions(ws, p).get(v)
            check(
                not ver["flags"].get("user_approved") and any(r["path"] == f["path"] for r in ver["renders"])
            )
            for field, folder in (("plan", "plans"), ("timeline", "timelines")):
                path = safe(ws, ws.root / ver[field])
                check(path.parent == base / folder and path.is_file() and path.stat().st_nlink == 1)
            return ops.approve(ws, p, v, "approved")
        if action == "qc":
            for path in safe(ws, ws.out_dir(p, "Reports")).glob("qc_report_v*.json"):
                data = read_json(safe(ws, path))
                if data.get("render", data.get("file")) == f["path"]:
                    return {
                        k: data[k]
                        for k in ("checks", "detections", "technical_pass", "measured_audio", "checked_at")
                        if k in data
                    }
            return {}
        second = studio.file(b["second"])
        check(second["project"] == p and second["render"])
        safe(ws, base / "timelines")
        a, c = [ops.load_timeline(ws, p, x)[1] for x in (v, second["version"])]
        d = timeline.diff(a, c)
        return dict(**d, ranges=timeline.affected_ranges(d, a, c))
    if action in ("analytics", "record"):
        if action == "analytics":
            return analytics.report(ws, p)
        version = int(b["version"])
        safe(ws, base / "timelines" / f"timeline_v{version:03d}.json")
        return analytics.record(
            ws, p, version, b["platform"], b["media_id"], None if b.get("refresh") else b["metrics"]
        )
    if action in ("analyze", "search", "fetch"):
        audit(ws, base, *destinations(ws, p).values())
        safe(ws, ws.cache_dir / "hashes.json")
        if action == "analyze":
            ingest(ws, p)
            return reference.style_profile(ws, p, config.load(ws), log=studio.log)
        provider = {"local": local, "pixabay": pixabay, "pexels": pexels}[b["provider"]]
        kind = b["kind"]
        check(kind in ("image", "video"))
        audit(ws, ws.cache_dir / "stock", ws.cache_dir / "clip-vit-b32-v1")
        if action == "fetch":
            check(provider != local)
            path = provider.fetch(ws, int(b["asset"]), project=p, kind=kind)
            ingest(ws, p)
            return ws.rel(path)
        result = provider.search(ws, text(b["query"]), project=p, kind=kind, orientation="any")
        sheet = result.get("contact_sheet")
        if sheet:
            path = safe(ws, ws.root / sheet)
            check(path.is_relative_to(ws.cache_dir) and path.suffix == ".png")
            key = index.fingerprint(sheet, path.stat())
            studio.sheets[key] = path
            result["sheet"] = key
        return result
    raise ValueError("Unknown action")
