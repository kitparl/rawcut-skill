"""Stock providers expose search(ws, query, ...) and fetch(ws, id, ...) with local workspace paths."""
from __future__ import annotations

from pathlib import Path
from typing import Protocol

from .. import config
from ..jsonio import read_json, read_yaml, write_json


class Provider(Protocol):
    def search(self, ws, query: str, *, project: str | None = None, kind: str = "video",
               orientation: str | None = None, min_duration: float = 0, min_width: int = 0,
               min_height: int = 0, per_page: int = 12) -> dict:
        """Return source, numbered candidates, count and workspace-relative contact_sheet."""
        ...

    def fetch(self, ws, asset_id: int, *, project: str | None = None, kind: str = "video") -> Path:
        """Save media and adjacent provenance, returning the local file."""
        ...


def output_size(ws, project: str | None) -> tuple[int, int]:
    profile = config.load(ws)["render"]["default_profile"]
    if project:
        state = ws.project_state_dir(project)
        draft = read_yaml(ws.safe_path(state / "plans/draft.yaml"), {}) or {}
        output = draft.get("output") or {}
        intake = read_yaml(ws.safe_path(state / "intake.yaml"), {}) or {}
        manifest = read_yaml(ws.safe_path(ws.raw_dir(project) / "project.yaml"), {}) or {}
        profile = (output if output.get("width") and output.get("height") else
                   output.get("profile") or intake.get("aspect") or manifest.get("aspect") or profile)
    if isinstance(profile, str):
        profile = {"9:16": "vertical", "16:9": "landscape", "horizontal": "landscape",
                   "1:1": "square", "4:5": "portrait"}.get(profile, profile)
    dims = config.frame_profile(profile)
    return dims["width"], dims["height"]


def record_selection(ws, project: str, path: Path, query: str) -> None:
    """A shared file retains its original provenance. Each project may find it differently."""
    dest = ws.safe_path(ws.project_state_dir(project) / "stock_selections.json")
    selections = read_json(dest, {})
    selections[ws.rel(path)] = query
    write_json(dest, selections)


def shots(ws, tl: dict) -> list[dict]:
    """Number selected stock in screen order and freeze the rationale in the version."""
    from .. import licenses, timeline
    from ..errors import E_VALIDATION, StudioError
    picture = [c for track in ("video", "overlay", "graphics") for c in tl["tracks"].get(track, [])]
    selections = read_json(ws.safe_path(ws.project_state_dir(tl["project"]) / "stock_selections.json"), {})
    fps = timeline.fps_of(tl)
    result, used = [], set()
    for clip in sorted(picture, key=lambda c: c["tl_in"]):
        path = clip.get("path") or (clip.get("props") or {}).get("path")
        if not path:
            continue
        info = licenses.resolve(ws, path, clip.get("type", "graphic"))
        if info["source"] not in ("pixabay", "pexels"):
            continue
        asset_id = info.get("id")
        if asset_id is not None and (info["source"], asset_id) in used:
            raise StudioError(E_VALIDATION, f"{info['source'].title()} ID {asset_id} appears more than once",
                              "pick a different shot or use motion graphics")
        used.add((info["source"], asset_id))
        result.append({"source": info["source"], "number": len(result) + 1, "query": selections.get(path, info.get("query")),
                       "id": asset_id, "why": clip.get("note"), "clip": clip["id"], "path": path,
                       "at": timeline.frames_to_sec(clip["tl_in"], fps), "pageURL": info["pageURL"]})
    return result
