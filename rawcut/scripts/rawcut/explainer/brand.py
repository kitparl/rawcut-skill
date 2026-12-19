"""Brand / series identity for explainers (workspace 03_MISC_ASSETS/brand.yaml, else placeholder template)."""
from __future__ import annotations

from ..config import skill_path
from ..errors import E_VALIDATION, StudioError
from ..jsonio import read_yaml

THEMES = ("mono-dot", "neon-hud", "sunset", "blueprint", "orchid")


def load_brand(ws) -> dict:
    p = ws.root / "03_MISC_ASSETS" / "brand.yaml"
    b = read_yaml(p, None) if p.exists() else None
    b = b or read_yaml(skill_path("templates", "brand", "brand.yaml"), {})
    if not isinstance(b.get("series"), dict) or not b["series"]:
        raise StudioError(E_VALIDATION, "brand.yaml needs at least one entry under `series:`")
    for k, s in b["series"].items():
        if s.get("theme", "neon-hud") not in THEMES:
            raise StudioError(E_VALIDATION, f"brand series {k!r}: unknown theme {s.get('theme')!r}",
                              f"use one of {', '.join(THEMES)}")
    return b
