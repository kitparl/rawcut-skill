"""Asset discovery and inventory with content hashes, stable IDs and change detection."""
from __future__ import annotations

import os
from pathlib import Path

from .errors import StudioError
from .jsonio import now_iso, read_json, sha256_file, write_json
from .paths import SHARED_MISC, Workspace
from .probe import classify_ext, probe

MEDIA_KINDS = {"video", "audio", "image"}
ROLE_BY_SHARED = {"Music": "music", "SFX": "sfx", "Voiceovers": "voiceover", "Fonts": "font", "Logos": "logo",
                  "Brand_Assets": "brand", "Stock_Assets": "stock"}


def asset_id_for(sha256: str) -> str:
    return "a_" + sha256[:12]


class HashCache:
    """Avoid re-hashing unchanged files: keyed by path + size + mtime_ns."""

    def __init__(self, ws: Workspace):
        self.path = ws.cache_dir / "hashes.json"
        self.data = read_json(self.path, {}) or {}
        self.dirty = False

    def get(self, fp: Path, rel: str) -> str:
        st = fp.stat()
        key = f"{rel}|{st.st_size}|{st.st_mtime_ns}"
        h = self.data.get(key)
        if h:
            return h
        h = sha256_file(fp)
        self.data[key] = h
        self.dirty = True
        return h

    def save(self) -> None:
        if self.dirty:
            write_json(self.path, self.data)


def _roots(ws: Workspace, project: str) -> list[tuple[Path, str, bool]]:
    """(directory, default role, shared?)"""
    roots = [
        (ws.raw_dir(project), "footage", False),
        (ws.ref_dir(project), "reference", False),
        (ws.global_ref_dir(), "reference_global", True),
        (ws.misc_dir(project), "misc", False),
    ]
    for name in SHARED_MISC:
        roots.append((ws.shared_misc_dir(name), ROLE_BY_SHARED[name], True))
    return roots


def _role_for(default_role: str, kind: str, rel_in_root: str) -> str:
    low = rel_in_root.lower()
    if default_role not in ("footage", "misc"):
        # shared libraries / references: only matching media kinds take the folder's role
        expect = {"music": {"audio", "video"}, "sfx": {"audio"}, "voiceover": {"audio"}, "font": {"font"},
                  "logo": {"image", "graphic", "video"}, "brand": None, "stock": None,
                  "reference": {"video", "image"}, "reference_global": {"video", "image"}}.get(default_role)
        if kind in ("document", "other"):
            return "document"
        if expect is not None and kind not in expect:
            return kind
        return default_role
    if default_role == "footage":
        if kind == "image":
            return "image"
        if kind == "audio":
            return "voiceover" if "voice" in low or low.startswith("vo") else "audio"
        if kind == "document":
            return "brief" if Path(low).name in ("brief.md", "brief.txt") else "document"
        if kind == "caption":
            return "caption"
        return "footage" if kind == "video" else kind
    if default_role == "misc":
        for key, role in (("music", "music"), ("sfx", "sfx"), ("voice", "voiceover"), ("logo", "logo"),
                          ("font", "font"), ("brand", "brand")):
            if key in low:
                return role
        if kind == "font":
            return "font"
        if kind == "audio":
            return "audio"
        if kind == "image":
            return "image"
        if kind == "video":
            return "broll"
        return kind
    return default_role


def ingest(ws: Workspace, project: str, *, probe_media: bool = True) -> dict:
    """Scan all of the project's roots and write .studio/projects/<P>/inventory.json."""
    ws.ensure_project_dirs(project)
    inv_path = ws.project_state_dir(project) / "inventory.json"
    previous = read_json(inv_path, {}) or {}
    prev_by_path = {p: a for a in previous.get("assets", []) for p in a.get("paths", [])}

    hc = HashCache(ws)
    assets: dict[str, dict] = {}
    warnings: list[dict] = []
    for root, default_role, shared in _roots(ws, project):
        files, warns = ws.walk_files(root)
        warnings.extend(warns)
        for fp in files:
            rel = ws.rel(fp)
            kind = classify_ext(fp)
            if kind == "other":
                warnings.append({"code": "W_UNKNOWN_TYPE", "path": rel, "msg": "unrecognized file type; ignored"})
                continue
            try:
                digest = hc.get(fp, rel)
            except OSError as e:
                warnings.append({"code": "W_UNREADABLE", "path": rel, "msg": str(e)})
                continue
            aid = asset_id_for(digest)
            if aid in assets:
                assets[aid]["paths"].append(rel)
                assets[aid]["duplicate"] = True
                continue
            rel_in_root = os.path.relpath(fp, root)
            role = _role_for(default_role, kind, rel_in_root)
            rec = {
                "id": aid, "kind": kind, "role": role, "shared": shared,
                "path": rel, "paths": [rel], "name": fp.name,
                "size_bytes": fp.stat().st_size, "sha256": digest,
                "status": "ok", "probe": None,
            }
            if probe_media and kind in MEDIA_KINDS:
                old = prev_by_path.get(rel)
                if old and old.get("sha256") == digest and old.get("probe"):
                    rec["probe"] = old["probe"]
                    rec["status"] = old.get("status", "ok")
                else:
                    try:
                        rec["probe"] = probe(fp)
                    except StudioError as e:
                        rec["status"] = "decode_error"
                        rec["error"] = e.to_dict()
            assets[aid] = rec
    hc.save()

    # change detection
    prev_ids = {a["id"] for a in previous.get("assets", [])}
    cur_ids = set(assets)
    prev_paths = {p: a["id"] for a in previous.get("assets", []) for p in a.get("paths", [])}
    cur_paths = {p: a["id"] for a in assets.values() for p in a["paths"]}
    modified = [p for p, aid in prev_paths.items() if p in cur_paths and cur_paths[p] != aid]
    inv = {
        "schema": "rawcut.inventory/1",
        "project": project,
        "generated_at": now_iso(),
        "assets": sorted(assets.values(), key=lambda a: (a["role"], a["path"])),
        "warnings": warnings,
        "changes": {
            "added": sorted(cur_ids - prev_ids),
            "removed": sorted(prev_ids - cur_ids),
            "modified_paths": sorted(modified),
        } if previous else {"initial": True},
        "counts": {},
    }
    counts: dict[str, int] = {}
    for a in assets.values():
        counts[a["role"]] = counts.get(a["role"], 0) + 1
    inv["counts"] = counts
    write_json(inv_path, inv)
    return inv


def load_inventory(ws: Workspace, project: str) -> dict:
    inv = read_json(ws.project_state_dir(project) / "inventory.json")
    if inv is None:
        from .errors import E_STATE
        raise StudioError(E_STATE, f"project {project!r} has no inventory yet", f"run: studio.py ingest --project {project!r}")
    return inv


def find_asset(ws: Workspace, project: str, inv: dict, ref: str) -> dict:
    """Resolve an asset reference: asset id, workspace-relative path, or path relative to a project root."""
    from .errors import E_MISSING_MEDIA, E_PROJECT_AMBIGUOUS
    ref = str(ref).strip()
    by_id = {a["id"]: a for a in inv["assets"]}
    if ref in by_id:
        return by_id[ref]
    ref_norm = ref[2:] if ref.startswith("./") else ref
    if ".." in Path(ref_norm).parts:
        from .errors import E_PATH_UNSAFE
        raise StudioError(E_PATH_UNSAFE, f"path traversal rejected in asset reference: {ref!r}")
    from .paths import MISC, REF
    bases = [ws.rel(r) for r, _r, _s in _roots(ws, project)] + [MISC, REF]
    # Content hashes merge duplicates. Preserve the requested alias for licensing and rendering.
    def at_path(asset, path):
        return asset if path == asset["path"] else dict(asset, path=path, name=Path(path).name)

    hits = []
    for a in inv["assets"]:
        for p in a["paths"]:
            if p == ref_norm:
                return at_path(a, p)
            if any(p == f"{b}/{ref_norm}" for b in bases):
                hits.append(at_path(a, p))
    uniq = {a["id"]: a for a in hits}
    if len(uniq) == 1:
        return next(iter(uniq.values()))
    if len(uniq) > 1:
        raise StudioError(E_PROJECT_AMBIGUOUS, f"asset reference {ref!r} is ambiguous",
                          "use the workspace-relative path or asset id", {"candidates": [a["path"] for a in uniq.values()]})
    # suffix match on file name as last resort (unique only)
    name_hits = [at_path(a, p) for a in inv["assets"] for p in a["paths"] if p.endswith("/" + ref_norm)]
    if len(name_hits) == 1:
        return name_hits[0]
    raise StudioError(E_MISSING_MEDIA, f"asset not found in inventory: {ref!r}",
                      "check the path, then re-run `studio.py ingest` if files were added")
