"""Graphics engine: builds components from a canonical timeline and renders RGBA frames."""
from __future__ import annotations

from fractions import Fraction
from pathlib import Path

from PIL import Image

from ..config import deep_merge, platform
from ..errors import E_VALIDATION, StudioError
from ..jsonio import read_yaml
from ..paths import SKILL_DIR
from . import fonts as fontmod
from .components import REGISTRY, Ctx
from .text import record_fonts


def load_type_system(name: str | None, overrides: dict | None = None) -> dict:
    systems = read_yaml(SKILL_DIR / "templates" / "motion" / "type_systems.yaml", {}) or {}
    name = name or "editorial"
    if name not in systems:
        raise StudioError(E_VALIDATION, f"unknown type system {name!r}", f"choose one of {sorted(systems)}")
    ts = deep_merge(systems[name], overrides or {})
    ts["name"] = name
    return ts


class GraphicsEngine:
    def __init__(self, timeline: dict, *, W: int, H: int, scale: float = 1.0, subpixel: bool = True,
                 asset_resolver=None, font_dirs: list[Path] | None = None, typo_cfg: dict | None = None):
        if font_dirs:
            fontmod.registry([Path(d) for d in font_dirs])
        fmt = timeline["format"]
        self.fps = Fraction(fmt["fps"])
        self.W, self.H = W, H
        st = timeline.get("style", {}) or {}
        self.ts = load_type_system(st.get("type_system"), st.get("overrides"))
        safe = platform(st.get("platform")).get("safe_area", {})
        safe = dict(safe, **(st.get("safe_area") or {}))
        self.ctx = Ctx(W, H, self.ts, safe, scale=scale, subpixel=subpixel, asset_resolver=asset_resolver,
                       typo_cfg=typo_cfg)
        self.components = []
        self.font_paths: set[str] = set()
        self.errors: list[dict] = []
        video = timeline["tracks"].get("video", [])
        specs = list(timeline["tracks"].get("graphics", []))
        cap = timeline.get("captions")
        if cap and cap.get("burn_in") and cap.get("cues"):
            specs.append({"id": "captions", "component": "captions", "tl_in": 0, "tl_out": fmt["duration_frames"],
                          "z": 900, "props": dict(cap.get("props") or {}, style=cap.get("style") or
                                                  self.ts.get("caption", {}).get("style", "clean"),
                                                  cues=[{"start": float(c["start_frame"] / self.fps),
                                                         "end": float(c["end_frame"] / self.fps),
                                                         "text": c["text"], "words": [
                                                             dict(w, s=float(w["s_frame"] / self.fps), e=float(w["e_frame"] / self.fps))
                                                             for w in c.get("words", [])]}
                                                        for c in cap["cues"]])})
        specs.sort(key=lambda s: s.get("z", 100))
        for s in specs:
            cls = REGISTRY.get(s["component"])
            if cls is None:
                self.errors.append({"id": s.get("id"), "error": f"unknown component {s['component']!r}"})
                continue
            start = float(Fraction(s["tl_in"]) / self.fps)
            end = float(Fraction(s["tl_out"]) / self.fps)
            over = any(v["type"] == "video" and v["tl_in"] <= s["tl_in"] < v["tl_out"] for v in video)
            spec = {"id": s.get("id"), "start": start, "end": end, "props": s.get("props") or {}, "over_footage": over}
            try:
                with record_fonts(self.font_paths):
                    self.components.append(cls(spec, self.ctx))
            except StudioError:
                raise
            except Exception as e:  # report component build errors with context, don't crash silently
                raise StudioError(E_VALIDATION, f"graphics component {s.get('id')!r} ({s['component']}) failed: {e}",
                                  "check its props against modules/typography-and-layout.md") from e
        # layout rule: captions stay above concurrently visible lower thirds
        lts = [c for c in self.components if c.name == "lower_third"]
        for c in self.components:
            if c.name == "captions" and lts:
                c.avoid = [(l.start, l.end, min([b.bbox[1] for b in l.blocks] + [l.bar[1]])) for l in lts]

    @property
    def has_content(self) -> bool:
        return bool(self.components)

    def frame(self, n: int) -> Image.Image | None:
        t = float(n / self.fps)
        act = [c for c in self.components if c.active(t)]
        if not act:
            return None
        fr = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
        with record_fonts(self.font_paths):
            for c in act:
                c.draw(fr, t)
        return fr

    def report(self) -> dict:
        return {"type_system": self.ts.get("name"), "safe_area_px": [round(v, 1) for v in self.ctx.safe],
                "frame": [self.W, self.H], "components": [c.report() for c in self.components],
                "errors": self.errors, "font_paths": sorted(self.font_paths), "fonts_warnings": fontmod.registry().warnings}

    def render_to(self, write, total_frames: int, progress=None) -> dict:
        blank = bytes(self.W * self.H * 4)
        active_frames = 0
        for n in range(total_frames):
            im = self.frame(n)
            if im is None:
                write(blank)
            else:
                active_frames += 1
                write(im.tobytes())
            if progress and n % 30 == 0:
                progress(n, total_frames)
        return {"frames": total_frames, "frames_with_graphics": active_frames}
