"""Disposable view of the canonical folders. Refresh only changed file metadata."""

import hashlib
import os
import re
import shutil
import subprocess
import time
from collections import defaultdict
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

from ..errors import StudioError
from ..jsonio import read_json, read_jsonl, read_yaml, write_json
from ..paths import GLOBAL_REFS, MISC, OUT, RAW, REF, SHARED_MISC, validate_project_name
from ..probe import FORMATS, classify_ext, probe
from ..tools import ffmpeg_path
from .common import check, safe

FIELDS = (
    "title",
    "description",
    "platform",
    "aspect",
    "target_duration",
    "language",
    "brand",
    "audience",
    "captions",
    "tone",
    "objective",
)
EXPORTS = {".srt", ".vtt", ".ass", ".otio", ".edl", ".csv", ".md", ".json", ".txt", ".yaml", ".pdf"}
MEDIA = {"video", "audio", "image", "font"}


@lru_cache(maxsize=4096)
def metadata(path, signature):
    try:
        return probe(path, restricted=True, timeout=15)
    except (StudioError, OSError):
        return {}


@lru_cache(maxsize=512)
def tail_readable(path, key, duration):
    """An interrupted fast-start MP4 can expose a valid duration without a final frame."""
    cmd = [
        ffmpeg_path(),
        "-v",
        "error",
        "-nostdin",
        "-threads",
        "1",
        "-protocol_whitelist",
        "file",
        "-format_whitelist",
        FORMATS,
        "-ss",
        str(max(0, duration - 0.5)),
        "-i",
        str(path),
        "-frames:v",
        "1",
        "-vf",
        "scale=16:16",
        "-f",
        "rawvideo",
        "-",
    ]
    try:
        result = subprocess.run(cmd, check=False, timeout=20, capture_output=True)
        return result.returncode == 0 and bool(result.stdout) and not result.stderr
    except (OSError, subprocess.TimeoutExpired):
        return False


@lru_cache(maxsize=512)
def load(path, signature):
    if path.suffix == ".jsonl":
        return read_jsonl(path)
    return (read_yaml if path.suffix == ".yaml" else read_json)(path, {})


def get(ws, path, default=None):
    safe(ws, path)
    if not path.is_file():
        return {} if default is None else default
    st = path.stat()
    return load(path, (st.st_mtime_ns, st.st_size))


def fingerprint(path, st):
    return hashlib.sha256(f"{path}:{st.st_size}:{st.st_mtime_ns}".encode()).hexdigest()[:32]


def tree(ws, base):
    safe(ws, base)
    for root, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if not d.startswith(".") and not (Path(root) / d).is_symlink()]
        for f in files:
            path = Path(root) / f
            if not f.startswith(".") and not path.is_symlink() and path.is_file():
                yield path


def strings(obj):
    if isinstance(obj, dict):
        for v in obj.values():
            yield from strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from strings(v)
    elif isinstance(obj, str):
        yield obj


def project(ws, p, records, usage, inventory):
    base = ws.project_state_dir(p)
    state = get(ws, base / "state.json")
    versions = get(ws, base / "versions.json").get("versions", {})
    meta = get(ws, base / "dashboard.json")
    intake = {**get(ws, ws.raw_dir(p) / "project.yaml"), **get(ws, base / "intake.yaml")}
    for key, v in versions.items():
        tl = get(ws, base / "timelines" / f"timeline_v{int(key):03d}.json")
        fps = float(Fraction(tl.get("format", {}).get("fps", "30")))
        cuts = [x["tl_in"] / fps for x in tl.get("tracks", {}).get("video", []) if x.get("tl_in")]
        for ref in set(strings(tl)):
            if ref.startswith((RAW, REF, MISC, "a_")):
                usage[ref].add(f"{p} v{int(key):03d}")
        for render in v.get("renders", []):
            records[render["path"]] = {
                "quality": "Preview" if render.get("preview") else render.get("quality"),
                "registered": True,
                "version": int(key),
                "cuts": cuts,
            }
    for a in get(ws, base / "inventory.json").get("assets", []):
        for rel in a["paths"]:
            inventory[rel] = a
    dates = [
        x.stat().st_mtime
        for x in (ws.raw_dir(p), base / "state.json", base / "dashboard.json", base / "intake.yaml")
        if safe(ws, x).exists()
    ]
    return {
        "name": p,
        "meta": meta,
        "intake": {k: intake[k] for k in FIELDS if k in intake},
        "versions": list(versions.values()),
        "stages": state.get("stages", {}),
        "created": state.get("created"),
        "activity": get(ws, base / "events.jsonl", [])[-40:],
        "updated": max(dates, default=0),
        "style": get(ws, base / "style_profile.json").get("summary"),
        "brief": get(ws, base / "revision-brief.json").get("status"),
    }


def snapshot(ws):
    from .feedback import comments

    check((ws.root / RAW).is_dir(), "Workspace offline")
    records, inventory, projects, files, warnings = {}, {}, {}, [], []
    usage = defaultdict(set)
    for base in (RAW, REF, MISC, OUT, ".studio/projects", ".studio/knowledge"):
        safe(ws, ws.root / base)
    for p in ws.list_projects():
        try:
            projects[p] = project(ws, validate_project_name(p), records, usage, inventory)
        except (StudioError, ValueError, OSError, KeyError):
            warnings.append(f"Check project folders and metadata for {p}")
    labels = get(ws, ws.studio / "media.json")
    seen = set()
    cache_path = safe(ws, ws.cache_dir / "dashboard-probes.json")
    try:
        known = get(ws, cache_path)
    except ValueError:
        known = {}
    probes = {}
    hashes = get(ws, ws.cache_dir / "hashes.json")
    groups = defaultdict(list)
    for root, bucket in ((OUT, "Exports"), (RAW, "Footage"), (REF, "References"), (MISC, "Assets")):
        for path in tree(ws, ws.root / root):
            parts = path.relative_to(ws.root).parts
            if len(parts) < 3:
                continue
            name = parts[1]
            shared = name in SHARED_MISC or name == GLOBAL_REFS
            if not shared and name not in projects:
                continue
            kind = classify_ext(path)
            if kind not in MEDIA and (root != OUT or path.suffix.lower() not in EXPORTS):
                continue
            rel = str(path.relative_to(ws.root))
            seen.add(rel)
            st = path.stat()
            info = inventory.get(rel, {})
            digest = hashes.get(f"{rel}|{st.st_size}|{st.st_mtime_ns}")
            render = root == OUT and kind == "video" and parts[2] in ("Drafts", "Final")
            rec = records.get(rel, {})
            if render and not rec and (time.time() - st.st_mtime < 3 or ".tmp" in path.name):
                continue
            key = fingerprint(rel, st)
            if kind in ("video", "image", "audio"):
                data = (
                    (info.get("probe") if digest and digest == info.get("sha256") else None)
                    or known.get(key)
                    or metadata(path, (st.st_size, st.st_mtime_ns))
                )
                if data and not digest:
                    probes[key] = data
            else:
                data = {}
            if render and (
                not data.get("duration")
                or not data.get("video")
                or (not rec and not tail_readable(path, key, data["duration"]))
            ):
                warnings.append("Waiting for a readable render · " + path.name)
                continue
            if render and fingerprint(rel, path.stat()) != key:
                continue
            v = data.get("video") or {}
            a = data.get("audio") or {}
            side = get(ws, Path(str(path) + ".provenance.json")) if root == MISC else {}
            entry = dict(
                id=fingerprint(rel, st),
                path=rel,
                name=path.name,
                size=st.st_size,
                updated=st.st_mtime,
                project=None if shared else name,
                bucket=bucket,
                kind=kind,
                role=name if shared else info.get("role", parts[2] if root == OUT else kind),
                duration=data.get("duration"),
                width=v.get("display_width"),
                height=v.get("display_height"),
                fps=v.get("fps_float"),
                codec=v.get("codec") or a.get("codec"),
                channels=a.get("channels"),
                tags=labels.get(rel, {}),
                render=render,
                used=sorted(usage[rel] | usage[info.get("id")]),
                rights={
                    k: side[k]
                    for k in ("source", "license", "author", "attribution_required", "attribution", "pageURL")
                    if k in side
                },
                analysis="Probed" if data else info.get("status", "Unprobed"),
                **rec,
            )
            if render:
                match = re.search(r"(?:^|[/_-])v(\d+)", "/".join(parts[2:]), re.IGNORECASE)
                entry.setdefault("version", int(match[1]) if match else None)
                entry.setdefault(
                    "quality",
                    "Final"
                    if parts[2] == "Final"
                    else "External preview"
                    if "preview" in path.name.lower()
                    else "External",
                )
                if entry["version"]:
                    suffix = "_preview" if entry["quality"] == "Preview" else ""
                    report = get(
                        ws, ws.out_dir(name, "Reports") / f"qc_report_v{entry['version']:03d}{suffix}.json"
                    )
                    if report.get("render", report.get("file")) == rel:
                        entry["qc"] = report.get("technical_pass")
            if not shared:
                projects[name]["updated"] = max(projects[name]["updated"], st.st_mtime)
            if digest:
                groups[digest].append(entry)
            files.append(entry)
    for rel, rec in records.items():
        if rel not in seen:
            warnings.append("Missing registered render · " + Path(rel).name)
    for rel, info in inventory.items():
        parts = Path(rel).parts
        if rel not in seen and info["kind"] in MEDIA and len(parts) >= 3 and parts[0] in (RAW, MISC, REF):
            files.append(
                {
                    "path": rel,
                    "id": "missing-" + rel,
                    "name": parts[-1],
                    "missing": True,
                    "kind": info["kind"],
                    "role": info["role"],
                    "project": None if info["shared"] else parts[1],
                    "used": sorted(usage[rel]),
                    "updated": 0,
                    "tags": {},
                    "size": 0,
                    "bucket": {RAW: "Footage", REF: "References", MISC: "Assets"}[parts[0]],
                }
            )
    if probes != known:
        write_json(cache_path, probes)
    for group in groups.values():
        if len(group) > 1:
            for f in group:
                f["duplicate"] = True
    return {
        "workspace": str(ws.root),
        "projects": list(projects.values()),
        "files": sorted(files, key=lambda f: -f["updated"]),
        "comments": comments(ws),
        "settings": get(ws, ws.studio / "config/dashboard.json"),
        "warnings": warnings,
        "free": shutil.disk_usage(ws.root).free // 1000000000 * 1000000000,
        "size": sum(x["size"] for x in files),
    }
