"""Workspace layout, project resolution and path safety.

Workspace:
    01_RAW_CLIPS/<Project>/...        user footage, images, brief.md, project.yaml (optional)
    02_REFERENCE_VIDEOS/<Project>/... references; Global_Style_References/ shared
    03_MISC_ASSETS/<Project>/...      project assets; Music/ SFX/ Voiceovers/ Fonts/ Logos/ Brand_Assets/ Stock_Assets/ shared
    04_OUTPUT/<Project>/{Drafts,Final,Editable_Project,Captions,Reports}
    .studio/                          system-managed state (never edited by hand unless desired)

Safety: every path the engine reads or writes is resolved and checked to lie inside the
workspace (or the skill directory for bundled assets). Symlinks escaping the workspace are rejected.
"""
from __future__ import annotations

import os
import re
import unicodedata
from pathlib import Path

from .errors import E_NOT_FOUND, E_PATH_UNSAFE, E_PROJECT_AMBIGUOUS, E_VALIDATION, StudioError
from .jsonio import read_json, write_json

RAW = "01_RAW_CLIPS"
REF = "02_REFERENCE_VIDEOS"
MISC = "03_MISC_ASSETS"
OUT = "04_OUTPUT"
STUDIO = ".studio"
GLOBAL_REFS = "Global_Style_References"
SHARED_MISC = ["Music", "SFX", "Voiceovers", "Fonts", "Logos", "Brand_Assets", "Stock_Assets"]
OUTPUT_SUBDIRS = ["Drafts", "Final", "Editable_Project", "Captions", "Reports"]
STUDIO_SUBDIRS = ["config", "projects", "cache", "knowledge", "templates", "logs", "backups"]
KNOWLEDGE_SUBDIRS = ["brand_profiles", "project_memory", "style_library", "editing_patterns", "motion_patterns",
                     "sound_patterns", "candidate_improvements", "evaluations", "user_preferences"]

SKILL_DIR = Path(__file__).resolve().parents[2]  # .../rawcut (skill root)
USER_CONFIG = Path(os.environ.get("RAWCUT_USER_CONFIG", Path.home() / ".config" / "rawcut" / "config.json"))

_PROJECT_RE = re.compile(r"^[^/\\\x00-\x1f]{1,100}$")


def validate_project_name(name: str) -> str:
    name = unicodedata.normalize("NFC", (name or "").strip())
    if not _PROJECT_RE.match(name) or name in (".", "..") or name.startswith(".") or ".." in name:
        raise StudioError(E_VALIDATION, f"invalid project name: {name!r}",
                          "use a plain folder name (letters, digits, spaces, _ - are fine; no slashes or dots prefix)")
    if name in SHARED_MISC or name == GLOBAL_REFS:
        raise StudioError(E_VALIDATION, f"{name!r} is a reserved shared-asset folder name")
    return name


def is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _norm_key(s: str) -> str:
    s = unicodedata.normalize("NFC", s).casefold()
    return re.sub(r"[\s_\-]+", "", s)


class Workspace:
    def __init__(self, root: Path):
        self.root = Path(root).expanduser().resolve()

    # ---------- discovery ----------
    @classmethod
    def resolve(cls, explicit: str | None = None) -> "Workspace":
        cands: list[Path] = []
        if explicit:
            cands.append(Path(explicit))
        if os.environ.get("RAWCUT_WORKSPACE"):
            cands.append(Path(os.environ["RAWCUT_WORKSPACE"]))
        # cwd and parents
        cwd = Path.cwd()
        for p in [cwd, *cwd.parents]:
            if (p / RAW).is_dir() and (p / OUT).is_dir():
                cands.append(p)
                break
            if (p / "Video_Editing_Workspace" / RAW).is_dir():
                cands.append(p / "Video_Editing_Workspace")
                break
        cfg = read_json(USER_CONFIG, {}) or {}
        if cfg.get("workspace"):
            cands.append(Path(cfg["workspace"]))
        for c in cands:
            c = c.expanduser()
            if (c / RAW).is_dir():
                return cls(c)
            if explicit and c == Path(explicit):
                raise StudioError(E_NOT_FOUND, f"not a rawcut workspace: {c}",
                                  f"run: studio.py init --workspace {c}")
        raise StudioError(E_NOT_FOUND, "no rawcut workspace found",
                          "run: studio.py init --workspace /path/to/Video_Editing_Workspace  "
                          "(or set RAWCUT_WORKSPACE)")

    @classmethod
    def init(cls, root: Path, remember: bool = True) -> "Workspace":
        ws = cls(root)
        ws.root.mkdir(parents=True, exist_ok=True)
        for d in (RAW, REF, MISC, OUT):
            (ws.root / d).mkdir(exist_ok=True)
        (ws.root / REF / GLOBAL_REFS).mkdir(exist_ok=True)
        for d in SHARED_MISC:
            (ws.root / MISC / d).mkdir(exist_ok=True)
        for d in STUDIO_SUBDIRS:
            (ws.studio / d).mkdir(parents=True, exist_ok=True)
        for d in KNOWLEDGE_SUBDIRS:
            (ws.knowledge_dir / d).mkdir(parents=True, exist_ok=True)
        ws._write_readmes()
        if remember:
            USER_CONFIG.parent.mkdir(parents=True, exist_ok=True)
            cfg = read_json(USER_CONFIG, {}) or {}
            cfg["workspace"] = str(ws.root)
            write_json(USER_CONFIG, cfg)
        return ws

    def _write_readmes(self) -> None:
        notes = {
            RAW: "Put raw footage here, one folder per project: 01_RAW_CLIPS/<Project>/ (subfolders like footage/ "
                 "and images/ are optional). Optional: brief.md (what you want) and project.yaml (settings).\n",
            REF: "Reference videos per project: 02_REFERENCE_VIDEOS/<Project>/. Style references for every "
                 "project: Global_Style_References/. References are studied for style, never copied.\n",
            MISC: "Project assets: 03_MISC_ASSETS/<Project>/. Shared libraries: Music/ SFX/ Voiceovers/ Fonts/ "
                  "Logos/ Brand_Assets/ Stock_Assets/. Only use music/assets you have rights to; note licenses in "
                  "a LICENSES.md next to them.\n",
            OUT: "Generated deliverables appear here: 04_OUTPUT/<Project>/Drafts, Final, Editable_Project, "
                 "Captions, Reports. Originals are never modified; versions are never overwritten.\n",
        }
        for d, text in notes.items():
            p = self.root / d / "README.txt"
            if not p.exists():
                p.write_text(text, encoding="utf-8")

    # ---------- layout ----------
    @property
    def studio(self) -> Path:
        return self.root / STUDIO

    @property
    def knowledge_dir(self) -> Path:
        return self.studio / "knowledge"

    @property
    def cache_dir(self) -> Path:
        return self.studio / "cache"

    @property
    def logs_dir(self) -> Path:
        return self.studio / "logs"

    def raw_dir(self, project: str) -> Path:
        return self.root / RAW / project

    def ref_dir(self, project: str) -> Path:
        return self.root / REF / project

    def global_ref_dir(self) -> Path:
        return self.root / REF / GLOBAL_REFS

    def misc_dir(self, project: str) -> Path:
        return self.root / MISC / project

    def shared_misc_dir(self, name: str) -> Path:
        return self.root / MISC / name

    def out_dir(self, project: str, sub: str | None = None) -> Path:
        p = self.root / OUT / project
        return p / sub if sub else p

    def project_state_dir(self, project: str) -> Path:
        return self.studio / "projects" / project

    def ensure_project_dirs(self, project: str) -> None:
        project = validate_project_name(project)
        self.raw_dir(project).mkdir(parents=True, exist_ok=True)
        self.ref_dir(project).mkdir(parents=True, exist_ok=True)
        self.misc_dir(project).mkdir(parents=True, exist_ok=True)
        for s in OUTPUT_SUBDIRS:
            self.out_dir(project, s).mkdir(parents=True, exist_ok=True)
        psd = self.project_state_dir(project)
        for s in ("plans", "timelines", "analysis", "transcripts", "renders", "reviews", "cache"):
            (psd / s).mkdir(parents=True, exist_ok=True)

    # ---------- projects ----------
    def list_projects(self) -> list[str]:
        names: set[str] = set()
        for base in (self.root / RAW, self.root / REF, self.root / MISC, self.root / OUT, self.studio / "projects"):
            if not base.is_dir():
                continue
            for p in base.iterdir():
                if p.is_dir() and not p.name.startswith(".") and p.name not in SHARED_MISC and p.name != GLOBAL_REFS:
                    names.add(unicodedata.normalize("NFC", p.name))
        return sorted(names)

    def resolve_project(self, name: str) -> str:
        name = unicodedata.normalize("NFC", (name or "").strip())
        projects = self.list_projects()
        if name in projects:
            return name
        key = _norm_key(name)
        matches = [p for p in projects if _norm_key(p) == key]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise StudioError(E_PROJECT_AMBIGUOUS, f"project name {name!r} matches several projects: {matches}",
                              "pass the exact folder name")
        partial = [p for p in projects if key and key in _norm_key(p)]
        if len(partial) == 1:
            return partial[0]
        if len(partial) > 1:
            raise StudioError(E_PROJECT_AMBIGUOUS, f"project {name!r} is ambiguous: {partial}",
                              "pass the exact folder name; projects are never mixed")
        raise StudioError(E_NOT_FOUND, f"project not found: {name!r}", f"known projects: {projects or 'none'}; "
                          f"create with: studio.py new-project {name!r}")

    # ---------- safety ----------
    def safe_path(self, path: str | Path, base: Path | None = None, must_exist: bool = False) -> Path:
        """Resolve `path` (absolute or relative to base/root) and guarantee it stays inside the workspace."""
        base = base or self.root
        p = Path(path)
        if not p.is_absolute():
            parts = Path(path).parts
            if any(part == ".." for part in parts):
                raise StudioError(E_PATH_UNSAFE, f"path traversal rejected: {path}")
            p = base / p
        resolved = p.resolve()
        allowed = [self.root, SKILL_DIR]
        if not any(is_within(resolved, a) for a in allowed):
            raise StudioError(E_PATH_UNSAFE, f"path outside workspace rejected: {path}",
                              "only files inside the workspace (or the skill's bundled assets) are used")
        if must_exist and not resolved.exists():
            raise StudioError(E_NOT_FOUND, f"file not found: {path}")
        return resolved

    def rel(self, path: Path) -> str:
        try:
            return str(Path(path).resolve().relative_to(self.root))
        except ValueError:
            return str(path)

    def abs(self, rel: str) -> Path:
        return self.safe_path(rel)

    def walk_files(self, base: Path) -> tuple[list[Path], list[dict]]:
        """Recursively list regular files under base. Skips hidden files and unsafe symlinks."""
        files: list[Path] = []
        warnings: list[dict] = []
        if not base.is_dir():
            return files, warnings
        for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
            dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
            for dn in list(dirnames):
                dp = Path(dirpath) / dn
                if dp.is_symlink():
                    if not is_within(dp, self.root):
                        warnings.append({"code": E_PATH_UNSAFE, "path": self.rel(dp), "msg": "symlinked dir escapes workspace; skipped"})
                        dirnames.remove(dn)
            for fn in sorted(filenames):
                if fn.startswith(".") or fn in ("README.txt",):
                    continue
                fp = Path(dirpath) / fn
                if fp.is_symlink():
                    target = fp.resolve()
                    if not is_within(target, self.root):
                        warnings.append({"code": E_PATH_UNSAFE, "path": self.rel(fp), "msg": "symlink escapes workspace; skipped"})
                        continue
                    if not target.is_file():
                        warnings.append({"code": E_NOT_FOUND, "path": self.rel(fp), "msg": "broken symlink; skipped"})
                        continue
                if fp.is_file():
                    files.append(fp)
        return files, warnings
