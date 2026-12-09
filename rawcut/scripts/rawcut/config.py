"""Configuration loading with explicit precedence.

skill config/*.yaml  <  workspace .studio/config/studio.yaml  <  project manifest  <  plan / CLI
"""
from __future__ import annotations

import copy
from functools import lru_cache
from pathlib import Path

from .jsonio import read_yaml
from .paths import SKILL_DIR, Workspace


def deep_merge(base: dict, override: dict | None) -> dict:
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


@lru_cache(maxsize=1)
def _skill_defaults() -> dict:
    return read_yaml(SKILL_DIR / "config" / "defaults.yaml", {}) or {}


@lru_cache(maxsize=1)
def export_profiles() -> dict:
    return read_yaml(SKILL_DIR / "config" / "export_profiles.yaml", {}) or {}


@lru_cache(maxsize=1)
def quality_profiles() -> dict:
    return read_yaml(SKILL_DIR / "config" / "quality_profiles.yaml", {}) or {}


def quality(name: str) -> dict:
    q = quality_profiles()
    if name not in q:
        from .errors import E_VALIDATION, StudioError
        raise StudioError(E_VALIDATION, f"unknown quality {name!r}", f"choose one of {sorted(q)}")
    return q[name]


def load(ws: Workspace | None = None) -> dict:
    cfg = copy.deepcopy(_skill_defaults())
    if ws is not None:
        cfg = deep_merge(cfg, read_yaml(ws.studio / "config" / "studio.yaml", {}) or {})
    return cfg


def frame_profile(name_or_dims) -> dict:
    """Return {'width','height','label'} for a profile name or explicit dims dict."""
    if isinstance(name_or_dims, dict):
        w, h = int(name_or_dims["width"]), int(name_or_dims["height"])
        return {"width": w, "height": h, "label": name_or_dims.get("label") or aspect_label(w, h)}
    prof = export_profiles().get("profiles", {})
    if name_or_dims not in prof:
        from .errors import E_VALIDATION, StudioError
        raise StudioError(E_VALIDATION, f"unknown frame profile {name_or_dims!r}", f"choose one of {sorted(prof)}")
    return dict(prof[name_or_dims])


def aspect_label(w: int, h: int) -> str:
    from math import gcd
    g = gcd(w, h)
    a, b = w // g, h // g
    known = {(9, 16): "9x16", (16, 9): "16x9", (1, 1): "1x1", (4, 5): "4x5", (5, 4): "5x4", (4, 3): "4x3"}
    return known.get((a, b), f"{w}x{h}")


def orientation(w: int, h: int) -> str:
    r = w / h
    if r < 0.7:
        return "vertical"
    if r < 0.95:
        return "portrait"
    if r <= 1.05:
        return "square"
    return "landscape"


def platform(name: str | None) -> dict:
    plats = export_profiles().get("platforms", {})
    return dict(plats.get(name or "generic") or plats.get("generic") or
                {"safe_area": {"top": 0.06, "bottom": 0.08, "left": 0.06, "right": 0.06}})


def skill_path(*parts: str) -> Path:
    return SKILL_DIR.joinpath(*parts)
