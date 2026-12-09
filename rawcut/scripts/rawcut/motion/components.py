"""Reusable motion components. Every component:
- takes a spec {component, start, end, props, id} (seconds on the timeline)
- inherits typography/color/motion defaults from the active type system (ctx)
- draws itself onto an RGBA frame at time t
- reports its rest-state text boxes, sizes, hold times and warnings for QC
"""
from __future__ import annotations

import math
from dataclasses import replace
from pathlib import Path

from PIL import Image, ImageDraw

from . import easing as E
from .text import Layout, Piece, TextStyle, fit_text, layout_text, parse_color, place, render_pieces

SLOTS = {
    "center": (0.5, 0.5), "upper": (0.5, 0.27), "upper_third": (0.5, 0.33), "lower": (0.5, 0.74),
    "lower_third": (0.5, 0.67), "top": (0.5, 0.08), "bottom": (0.5, 0.92), "caption": (0.5, 0.86),
    "middle": (0.5, 0.5),
}
DISPLAY_ROLES = ("display", "h1", "h2", "number", "stat", "display_italic")


class Ctx:
    def __init__(self, W: int, H: int, ts: dict, safe: dict, scale: float = 1.0, subpixel: bool = True,
                 asset_resolver=None, typo_cfg: dict | None = None):
        self.W, self.H, self.ts, self.scale, self.subpixel = W, H, ts, scale, subpixel
        self.short = min(W, H)
        self.safe = (W * safe.get("left", 0.06), H * safe.get("top", 0.06),
                     W * (1 - safe.get("right", 0.06)), H * (1 - safe.get("bottom", 0.08)))
        self.asset_resolver = asset_resolver
        self.typo = typo_cfg or {"min_size_frac": 0.026, "reading_wps": 3.2, "min_hold_s": 0.9}

    # tokens
    def size(self, v, default: str = "body") -> float:
        if v is None:
            v = default
        if isinstance(v, str):
            frac = self.ts["sizes"].get(v)
            if frac is None:
                raise ValueError(f"unknown size token {v!r}; known {list(self.ts['sizes'])}")
            return frac * self.short
        v = float(v)
        return v * self.short if v < 1.0 else v * self.scale

    def color(self, v, default: str = "ink", alpha: float | None = None) -> tuple:
        v = default if v is None else v
        if isinstance(v, str) and v in self.ts["colors"]:
            v = self.ts["colors"][v]
        return parse_color(v, alpha)

    def style(self, role: str = "body", *, size=None, weight=None, color=None, italic=None, tracking=None,
              leading=None, case="__default__", align="center", shadow=None) -> TextStyle:
        ts = self.ts
        fonts = ts["fonts"]
        fkey = role if role in fonts else {"h1": "display", "h2": "display", "caption": "body", "stat": "number",
                                            "number": "display"}.get(role, "body")
        f = fonts.get(fkey) or fonts["body"]
        size_px = self.size(size if size is not None else role if role in ts["sizes"] else "body")
        deva = fonts.get("deva_display" if role in DISPLAY_ROLES else "deva_body")
        return TextStyle(
            family=f["family"],
            weight=int(weight or ts.get("weights", {}).get(role) or f.get("weight", 400)),
            size=size_px,
            color=self.color(color, "ink"),
            italic=bool(f.get("italic", False) if italic is None else italic),
            tracking=float(ts.get("tracking", {}).get(role, 0.0) if tracking is None else tracking),
            leading=float(ts.get("leading", {}).get(role, ts.get("leading", {}).get("body", 1.2)) if leading is None else leading),
            case=ts.get("case", {}).get(role) if case == "__default__" else case,
            align=align,
            deva_family=deva,
            shadow=shadow,
        )

    def anchor(self, pos, align: str = "center") -> tuple[float, float]:
        x0, y0, x1, y1 = self.safe
        if isinstance(pos, (list, tuple)) and len(pos) == 2:
            return pos[0] * self.W, pos[1] * self.H
        fx, fy = SLOTS.get(pos or "center", SLOTS["center"])
        y = y0 + fy * (y1 - y0)
        if align == "left":
            return x0, y
        if align == "right":
            return x1, y
        # centered elements sit on the FRAME's center line (an asymmetric safe area would
        # visibly shift them); their width is limited symmetrically by safe_width()
        return self.W / 2, y

    def safe_width(self) -> float:
        """Widest text block that, centered on the frame, stays inside the (possibly asymmetric) safe area."""
        x0, _, x1, _ = self.safe
        return 2 * min(self.W / 2 - x0, x1 - self.W / 2)

    def motion(self, override: dict | None) -> dict:
        m = dict(self.ts.get("motion", {}))
        m.update({k: v for k, v in (override or {}).items() if v is not None})
        return m

    def text_shadow(self, size: float) -> dict:
        return {"dx": 0, "dy": max(1, int(size * 0.035)), "blur": max(1.0, size * 0.09),
                "color": self.color("shadow", default="#00000088")}


# ----------------------------------------------------------------------------- animation states
def enter_state(kind: str, p: float, piece: Piece, size: float) -> dict:
    """p: eased progress 0..1. Returns offsets/opacity/scale/blur/clip-mode."""
    st = {"dx": 0.0, "dy": 0.0, "op": 1.0, "scale": 1.0, "blur": 0.0, "clip": None}
    bx, by, bw, bh = piece.box
    lin = min(1.0, max(0.0, p))
    if kind in ("none", None):
        return st
    if kind == "fade":
        st["op"] = lin
    elif kind == "rise":                       # masked rise from behind the line
        st["dy"] = (1 - p) * (bh + size * 0.55)
        st["op"] = min(1.0, lin * 2.5)
        st["clip"] = "box" if p < 1 else None
    elif kind == "fade_up":
        st["dy"] = (1 - p) * bh * 0.35
        st["op"] = lin
    elif kind == "slide_up":
        st["dy"] = (1 - p) * bh * 0.7
        st["op"] = min(1.0, lin * 1.6)
    elif kind == "slide_left":
        st["dx"] = (1 - p) * max(bw * 0.25, size)
        st["op"] = lin
    elif kind == "slide_right":
        st["dx"] = -(1 - p) * max(bw * 0.25, size)
        st["op"] = lin
    elif kind == "pop":
        st["scale"] = 0.55 + 0.45 * p
        st["op"] = min(1.0, lin * 4)
    elif kind == "scale":
        st["scale"] = 1.12 - 0.12 * p
        st["op"] = lin
    elif kind == "blur":
        st["blur"] = (1 - lin) * size * 0.14
        st["op"] = lin
        st["scale"] = 1.03 - 0.03 * p
    elif kind == "wipe":
        st["clip"] = ("wipe", lin)
    elif kind == "typewriter":
        st["op"] = 1.0 if lin > 0 else 0.0
    elif kind == "track":
        st["op"] = lin
    else:
        raise ValueError(f"unknown entrance {kind!r}")
    return st


def exit_state(kind: str, q: float, piece: Piece, size: float) -> dict:
    st = {"dx": 0.0, "dy": 0.0, "op": 1.0, "scale": 1.0, "blur": 0.0, "clip": None}
    if q <= 0 or kind in ("none", None):
        return st
    bx, by, bw, bh = piece.box
    if kind == "fade":
        st["op"] = 1 - q
    elif kind == "rise_out":
        st["dy"] = -q * (bh + size * 0.55)
        st["clip"] = "box"
    elif kind == "fall":
        st["dy"] = q * bh * 0.3
        st["op"] = 1 - q
    elif kind == "blur_out":
        st["blur"] = q * size * 0.14
        st["op"] = 1 - q
    elif kind == "wipe_out":
        st["clip"] = ("wipe_out", q)
    elif kind == "scale_out":
        st["scale"] = 1 - 0.1 * q
        st["op"] = 1 - q
    else:
        raise ValueError(f"unknown exit {kind!r}")
    return st


class TextBlock:
    """A laid-out, pre-rendered text element with per-piece staggered animation."""

    def __init__(self, ctx: Ctx, text: str, style: TextStyle, *, anchor: tuple[float, float], max_width: float,
                 start: float, end: float, motion: dict, valign: str = "center", emphasis=None,
                 emphasis_color=None, fit: bool = True, min_size: float | None = None, label: str = "text"):
        self.ctx, self.style, self.start, self.end, self.label = ctx, style, start, end, label
        self.m = motion
        min_size = min_size or ctx.typo["min_size_frac"] * ctx.short
        lay = fit_text(text, style, max_width, None, min_size=min_size) if fit else layout_text(text, style, max_width)
        self.layout: Layout = lay
        self.style = lay.style
        wc = {}
        if emphasis:
            ec = emphasis_color or ctx.color("accent")
            targets = {e.lower().strip(".,!?:;\"'") for e in emphasis}
            for i, w in enumerate(lay.words):
                if w.text.lower().strip(".,!?:;\"'") in targets:
                    wc[i] = ec
        gran = motion.get("granularity", "line")
        if motion.get("in") == "track":
            gran = "char"
        if motion.get("in") == "typewriter":
            gran = "char"
        self.granularity = gran
        self.pieces = render_pieces(lay, gran, word_colors=wc)
        ax, ay = anchor
        al = style.align
        self.x0 = ax - lay.width / 2 if al == "center" else (ax - lay.width if al == "right" else ax)
        self.y0 = ay - lay.height / 2 if valign == "center" else (ay if valign == "top" else ay - lay.height)
        self.ease_in = E.get(motion.get("ease"))
        self.ease_out = E.get(motion.get("ease_out", "in_cubic"))

    @property
    def bbox(self) -> tuple[float, float, float, float]:
        return (self.x0, self.y0, self.x0 + self.layout.width, self.y0 + self.layout.height)

    def draw(self, frame: Image.Image, t: float) -> None:
        if t < self.start or t >= self.end:
            return
        m = self.m
        in_dur, out_dur = float(m.get("in_dur", 0.6)), float(m.get("out_dur", 0.4))
        stagger = float(m.get("stagger", 0.06))
        n = len(self.pieces)
        if self.granularity == "char" and n > 1:
            stagger = min(stagger, (in_dur * 1.2) / n) if m.get("in") != "typewriter" else stagger
        size = self.style.size
        q = self.ease_out(E.progress(t, self.end - out_dur, out_dur)) if m.get("out") not in (None, "none") else 0.0
        bw_total = self.layout.width
        for i, pc in enumerate(self.pieces):
            p_lin = E.progress(t, self.start + i * stagger, in_dur)
            p = self.ease_in(p_lin) if m.get("in") not in ("typewriter",) else p_lin
            a = enter_state(m.get("in", "fade"), p, pc, size)
            if m.get("in") == "track":
                cx = pc.box[0] + pc.box[2] / 2 - bw_total / 2
                a["dx"] = (1 - p) * cx * 0.45
            b = exit_state(m.get("out", "fade"), q, pc, size)
            op = a["op"] * b["op"]
            if op <= 0.003:
                continue
            clip = None
            for c in (a["clip"], b["clip"]):
                if c is None:
                    continue
                bx, by, bw, bh = pc.box
                if c == "box":
                    pad_x = size * 0.4
                    r = (self.x0 + bx - pad_x, self.y0 + by - size * 0.3, self.x0 + bx + bw + pad_x,
                         self.y0 + by + bh + size * 0.25)
                elif c[0] == "wipe":
                    x0 = self.x0 + pc.x
                    r = (x0, -1e6, x0 + c[1] * pc.sprite.width, 1e6)
                else:  # wipe_out
                    x0 = self.x0 + pc.x
                    r = (x0 + c[1] * pc.sprite.width, -1e6, x0 + pc.sprite.width, 1e6)
                clip = r if clip is None else (max(clip[0], r[0]), max(clip[1], r[1]), min(clip[2], r[2]), min(clip[3], r[3]))
            place(frame, pc.sprite, self.x0 + pc.x + a["dx"] + b["dx"], self.y0 + pc.y + a["dy"] + b["dy"],
                  opacity=op, scale=a["scale"] * b["scale"], blur=a["blur"] + b["blur"], clip=clip,
                  subpixel=self.ctx.subpixel)

    def report(self) -> dict:
        lay = self.layout
        words = len(lay.words)
        hold = self.end - self.start
        need = words / self.ctx.typo["reading_wps"] + 0.5
        warns = list(lay.warnings)
        if hold + 1e-6 < max(self.ctx.typo["min_hold_s"], need) and self.label not in ("caption",):
            warns.append(f"hold {hold:.2f}s may be too short to read {words} words (≈{need:.1f}s)")
        if self.style.size < self.ctx.typo["min_size_frac"] * self.ctx.short - 0.5:
            warns.append(f"text size {self.style.size:.0f}px below readable minimum")
        return {"label": self.label, "text": " ".join(w.text for w in lay.words), "bbox": [round(v, 1) for v in self.bbox],
                "size_px": round(self.style.size, 1), "family": self.style.family, "words": words,
                "start": round(self.start, 3), "end": round(self.end, 3), "missing_glyphs": lay.missing,
                "warnings": warns}


def _rounded_rect_sprite(w: float, h: float, radius: float, color: tuple) -> Image.Image:
    img = Image.new("RGBA", (max(1, int(math.ceil(w))), max(1, int(math.ceil(h)))), (0, 0, 0, 0))
    ImageDraw.Draw(img).rounded_rectangle((0, 0, img.width - 1, img.height - 1), radius=int(radius), fill=color)
    return img


# ----------------------------------------------------------------------------- components
class Component:
    name = "component"

    def __init__(self, spec: dict, ctx: Ctx):
        self.spec, self.ctx = spec, ctx
        self.id = spec.get("id", self.name)
        self.start, self.end = float(spec["start"]), float(spec["end"])
        self.props = dict(spec.get("props") or {})
        self.over_footage = bool(spec.get("over_footage", False))
        self.blocks: list[TextBlock] = []
        self.warnings: list[str] = []

    def active(self, t: float) -> bool:
        return self.start <= t < self.end

    def shadow_for(self, size: float):
        sh = self.props.get("shadow", "auto")
        if sh == "auto":
            return self.ctx.text_shadow(size) if self.over_footage else None
        return self.ctx.text_shadow(size) if sh else None

    def draw(self, frame: Image.Image, t: float) -> None:
        for b in self.blocks:
            b.draw(frame, t)

    def report(self) -> dict:
        return {"id": self.id, "component": self.name, "start": round(self.start, 3), "end": round(self.end, 3),
                "text_boxes": [b.report() for b in self.blocks], "warnings": self.warnings}


class TextComp(Component):
    """Generic positioned text block."""
    name = "text"

    def __init__(self, spec, ctx):
        super().__init__(spec, ctx)
        p = self.props
        role = p.get("role", "h2")
        align = p.get("align", ctx.ts.get("default_align", "center"))
        st = ctx.style(role, size=p.get("size"), weight=p.get("weight"), color=p.get("color"), align=align,
                       case=p.get("case", "__default__"), tracking=p.get("tracking"))
        st = replace(st, shadow=self.shadow_for(st.size))
        self.blocks.append(TextBlock(ctx, str(p.get("text", "")), st, anchor=ctx.anchor(p.get("position", "center"), align),
                                     max_width=p.get("max_width", 0.9) * ctx.safe_width(), start=self.start,
                                     end=self.end, motion=ctx.motion(p.get("animation")), emphasis=p.get("emphasis"),
                                     valign=p.get("valign", "center")))


class Title(Component):
    """Kicker / headline / subtitle stack with staggered entrances and optional plate."""
    name = "title"

    def __init__(self, spec, ctx):
        super().__init__(spec, ctx)
        p = self.props
        align = p.get("align", ctx.ts.get("default_align", "center"))
        motion = ctx.motion(p.get("animation"))
        maxw = p.get("max_width", 0.92) * ctx.safe_width()
        head_st = ctx.style(p.get("role", "display"), size=p.get("size"), color=p.get("color"), align=align,
                            weight=p.get("weight"))
        head_st = replace(head_st, shadow=self.shadow_for(head_st.size))
        kick_st = ctx.style("label", color=p.get("kicker_color", "accent"), align=align)
        kick_st = replace(kick_st, shadow=self.shadow_for(kick_st.size))
        sub_st = ctx.style("body", color=p.get("subtitle_color", "muted"), align=align)
        sub_st = replace(sub_st, shadow=self.shadow_for(sub_st.size))
        parts = []
        if p.get("kicker"):
            parts.append(("kicker", str(p["kicker"]), kick_st))
        parts.append(("headline", str(p.get("text", "")), head_st))
        if p.get("subtitle"):
            parts.append(("subtitle", str(p["subtitle"]), sub_st))
        lays = [(k, layout_text(txt, st, maxw)) for k, txt, st in parts]
        gaps = {"kicker": kick_st.size * 0.9, "headline": head_st.size * 0.35, "subtitle": 0}
        total = sum(l.height for _, l in lays) + sum(gaps[k] for k, _ in lays[:-1])
        ax, ay = ctx.anchor(p.get("position", "center"), align)
        y = ay - total / 2
        delay = 0.0
        for (k, txt, st), (_, lay) in zip(parts, lays):
            m = dict(motion)
            if k != "headline":
                m["granularity"] = "line" if m.get("granularity") in ("char",) else m.get("granularity", "line")
                if m.get("in") in ("pop", "track"):
                    m["in"] = "fade_up"
            b = TextBlock(ctx, txt, st, anchor=(ax, y), max_width=maxw, start=self.start + delay, end=self.end,
                          motion=m, valign="top", emphasis=p.get("emphasis") if k == "headline" else None, label=k)
            self.blocks.append(b)
            y += b.layout.height + gaps[k]
            delay += float(m.get("in_dur", 0.6)) * (0.35 if k == "kicker" else 0.55)
        self.plate = None
        if p.get("plate"):
            x0 = min(b.bbox[0] for b in self.blocks)
            y0 = min(b.bbox[1] for b in self.blocks)
            x1 = max(b.bbox[2] for b in self.blocks)
            y1 = max(b.bbox[3] for b in self.blocks)
            pad = sub_st.size * 0.9
            self.plate = (x0 - pad, y0 - pad, _rounded_rect_sprite(x1 - x0 + 2 * pad, y1 - y0 + 2 * pad, pad * 0.6,
                                                                   ctx.color(p.get("plate_color", "plate"))))

    def draw(self, frame, t):
        if self.plate:
            op = E.progress(t, self.start, 0.35) * (1 - E.progress(t, self.end - 0.3, 0.3))
            place(frame, self.plate[2], self.plate[0], self.plate[1], opacity=op, subpixel=False)
        super().draw(frame, t)


class Kinetic(Component):
    """Kinetic typography: phrases synced to times (swap | stack), or words revealed at times (words)."""
    name = "kinetic"

    def __init__(self, spec, ctx):
        super().__init__(spec, ctx)
        p = self.props
        mode = p.get("mode", "swap")
        align = p.get("align", ctx.ts.get("default_align", "center"))
        role = p.get("role", "display")
        st = ctx.style(role, size=p.get("size"), color=p.get("color"), align=align)
        st = replace(st, shadow=self.shadow_for(st.size))
        maxw = p.get("max_width", 0.9) * ctx.safe_width()
        motion = ctx.motion(p.get("animation"))
        phrases = list(p.get("phrases") or [])
        if not phrases and p.get("text"):
            words = str(p["text"]).split()
            per = int(p.get("words_per_phrase", 2))
            chunks = [" ".join(words[i:i + per]) for i in range(0, len(words), per)]
            span = (self.end - self.start) / max(1, len(chunks))
            phrases = [{"text": c, "at": i * span} for i, c in enumerate(chunks)]
        anchor = ctx.anchor(p.get("position", "center"), align)
        if mode == "swap":
            for i, ph in enumerate(phrases):
                s = self.start + float(ph.get("at", 0))
                e = self.start + float(phrases[i + 1]["at"]) if i + 1 < len(phrases) else self.end
                if ph.get("dur"):
                    e = min(e, s + float(ph["dur"]))
                m = dict(motion)
                m.setdefault("granularity", "word")
                m["out"] = ph.get("out", p.get("phrase_out", "fade" if i + 1 == len(phrases) else "none"))
                m["out_dur"] = min(float(m.get("out_dur", 0.25)), 0.25) if m["out"] != "none" else 0
                ph_st = st if not ph.get("size") else replace(st, size=ctx.size(ph["size"]))
                self.blocks.append(TextBlock(ctx, str(ph["text"]), ph_st, anchor=anchor, max_width=maxw, start=s,
                                             end=e, motion=m, emphasis=ph.get("emphasis"), label=f"phrase{i}"))
        elif mode == "stack":
            lays = [layout_text(str(ph["text"]), st, maxw) for ph in phrases]
            gap = st.size * 0.12
            total = sum(l.height for l in lays) + gap * max(0, len(lays) - 1)
            y = anchor[1] - total / 2
            for i, (ph, lay) in enumerate(zip(phrases, lays)):
                s = self.start + float(ph.get("at", 0))
                m = dict(motion)
                b = TextBlock(ctx, str(ph["text"]), st, anchor=(anchor[0], y), max_width=maxw, start=s, end=self.end,
                              motion=m, valign="top", emphasis=ph.get("emphasis"), label=f"line{i}")
                self.blocks.append(b)
                y += lay.height + gap
        elif mode == "words":
            text = str(p.get("text", ""))
            times = p.get("words_at")
            m = dict(motion)
            m["granularity"] = "word"
            b = TextBlock(ctx, text, st, anchor=anchor, max_width=maxw, start=self.start, end=self.end, motion=m,
                          emphasis=p.get("emphasis"), label="words")
            n = len(b.pieces)
            if not times:
                span = (self.end - self.start) * 0.7
                times = [i * span / max(1, n) for i in range(n)]
            self._times = [self.start + float(x) for x in times] + [self.end] * max(0, n - len(times))
            b.m = dict(m, stagger=0.0)
            self.blocks.append(b)
            self._words_block = b
        else:
            raise ValueError(f"kinetic mode {mode!r} unknown (swap|stack|words)")
        self.mode = mode

    def draw(self, frame, t):
        if self.mode != "words":
            return super().draw(frame, t)
        b = self._words_block
        # temporarily emulate per-word start times
        pieces = b.pieces
        for i, pc in enumerate(pieces):
            b.pieces = [pc]
            st0 = b.start
            b.start = self._times[i] if i < len(self._times) else b.end
            if t >= b.start:
                b.draw(frame, t)
            b.start = st0
        b.pieces = pieces


class LowerThird(Component):
    name = "lower_third"

    def __init__(self, spec, ctx):
        super().__init__(spec, ctx)
        p = self.props
        align = p.get("align", "left")
        x0, y0, x1, y1 = ctx.safe
        name_st = ctx.style("h2", color=p.get("color"), align=align, size=p.get("size"))
        role_st = ctx.style("label", color=p.get("role_color", "accent"), align=align)
        name_st = replace(name_st, shadow=self.shadow_for(name_st.size))
        role_st = replace(role_st, shadow=self.shadow_for(role_st.size))
        ax = x0 if align == "left" else (x1 if align == "right" else (x0 + x1) / 2)
        maxw = p.get("max_width", 0.8) * ctx.safe_width()
        if "y" in p:
            ay = float(p["y"]) * ctx.H if isinstance(p["y"], (int, float)) else ctx.anchor(p["y"])[1]
        else:  # default: sit just above the platform's bottom UI zone, measured from real text heights
            h = layout_text(str(p.get("name", "")), name_st, maxw).height
            if p.get("role"):
                h += role_st.size * 0.3 + layout_text(str(p["role"]), role_st, maxw).height
            ay = y1 - h - ctx.H * 0.02
        m = ctx.motion(p.get("animation") or {"in": "rise", "granularity": "line"})
        bar_h = max(2, name_st.size * 0.06)
        self.bar = (ax if align != "right" else ax - name_st.size * 1.6, ay - name_st.size * 0.35, name_st.size * 1.6, bar_h)
        self.bar_color = ctx.color(p.get("bar_color", "accent"))
        nb = TextBlock(ctx, str(p.get("name", "")), name_st, anchor=(ax, ay), max_width=maxw, start=self.start + 0.15,
                       end=self.end, motion=m, valign="top", label="name")
        self.blocks.append(nb)
        if p.get("role"):
            rb = TextBlock(ctx, str(p["role"]), role_st, anchor=(ax, ay + nb.layout.height + role_st.size * 0.3),
                           max_width=maxw, start=self.start + 0.35, end=self.end, motion=dict(m, **{"in": "fade_up"}),
                           valign="top", label="role")
            self.blocks.append(rb)

    def draw(self, frame, t):
        if not self.active(t):
            return
        grow = E.out_expo(E.progress(t, self.start, 0.5))
        fade = 1 - E.progress(t, self.end - 0.3, 0.3)
        x, y, w, h = self.bar
        if grow > 0:
            spr = Image.new("RGBA", (max(1, int(w * grow)), max(1, int(h))), self.bar_color)
            place(frame, spr, x, y, opacity=fade, subpixel=False)
        super().draw(frame, t)


class Quote(Component):
    name = "quote"

    def __init__(self, spec, ctx):
        super().__init__(spec, ctx)
        p = self.props
        align = p.get("align", "left" if ctx.ts.get("default_align") == "left" else "center")
        st = ctx.style("h1", color=p.get("color"), align=align, size=p.get("size"))
        st = replace(st, shadow=self.shadow_for(st.size))
        mark_st = ctx.style("display", color="accent", align=align, size=st.size * 2.2 / ctx.short)
        att_st = ctx.style("label", color="muted", align=align)
        maxw = p.get("max_width", 0.88) * ctx.safe_width()
        ax, ay = ctx.anchor(p.get("position", "center"), align)
        m = ctx.motion(p.get("animation"))
        qb = TextBlock(ctx, str(p.get("text", "")), st, anchor=(ax, ay), max_width=maxw, start=self.start + 0.25,
                       end=self.end, motion=m, emphasis=p.get("emphasis"), label="quote")
        mk = TextBlock(ctx, "“", mark_st, anchor=(ax, qb.bbox[1] - mark_st.size * 0.15), max_width=maxw,
                       start=self.start, end=self.end, motion=dict(m, **{"in": "fade", "granularity": "block"}),
                       valign="bottom", label="mark", fit=False)
        self.blocks += [mk, qb]
        if p.get("attribution"):
            self.blocks.append(TextBlock(ctx, "— " + str(p["attribution"]), att_st,
                                         anchor=(ax, qb.bbox[3] + att_st.size * 1.4), max_width=maxw,
                                         start=self.start + 0.25 + float(m.get("in_dur", 0.6)) + 0.2, end=self.end,
                                         motion=dict(m, **{"in": "fade_up", "granularity": "block"}), valign="top",
                                         label="attribution"))


class Stat(Component):
    """Animated counter + label."""
    name = "stat"

    def __init__(self, spec, ctx):
        super().__init__(spec, ctx)
        p = self.props
        self.align = p.get("align", ctx.ts.get("default_align", "center"))
        self.value = float(p.get("value", 0))
        self.v0 = float(p.get("from", 0))
        self.decimals = int(p.get("decimals", 0 if float(self.value).is_integer() else 1))
        self.prefix, self.suffix = str(p.get("prefix", "")), str(p.get("suffix", ""))
        self.count_dur = float(p.get("count_dur", 1.4))
        self.st = ctx.style("stat", color=p.get("color"), align=self.align, size=p.get("size"))
        self.st = replace(self.st, shadow=self.shadow_for(self.st.size))
        self.ax, self.ay = ctx.anchor(p.get("position", "center"), self.align)
        self._cache: dict[str, tuple] = {}
        final = self._fmt(self.value)
        self._final_lay = layout_text(final, self.st, ctx.safe_width())
        if p.get("label"):
            lab_st = ctx.style("label", color=p.get("label_color", "muted"), align=self.align)
            lab_st = replace(lab_st, shadow=self.shadow_for(lab_st.size))
            self.blocks.append(TextBlock(ctx, str(p["label"]), lab_st,
                                         anchor=(self.ax, self.ay + self._final_lay.height / 2 + lab_st.size * 0.6),
                                         max_width=0.9 * ctx.safe_width(), start=self.start + 0.3, end=self.end,
                                         motion=ctx.motion({"in": "fade_up", "granularity": "block"}), valign="top",
                                         label="label"))
        self.ease = E.get(p.get("ease", "out_expo"))

    def _fmt(self, v: float) -> str:
        s = f"{v:,.{self.decimals}f}" if self.props.get("thousands", True) else f"{v:.{self.decimals}f}"
        return f"{self.prefix}{s}{self.suffix}"

    def draw(self, frame, t):
        if not self.active(t):
            return
        p = self.ease(E.progress(t, self.start, self.count_dur))
        txt = self._fmt(self.v0 + (self.value - self.v0) * p)
        if txt not in self._cache:
            lay = layout_text(txt, self.st, self.ctx.safe_width())
            pc = render_pieces(lay, "block")[0]
            self._cache[txt] = (lay, pc)
        lay, pc = self._cache[txt]
        fw = self._final_lay.width  # anchor on final width so digits don't jitter the block
        if self.align == "center":
            x0 = self.ax - fw / 2 + (fw - lay.width) / 2
        elif self.align == "right":
            x0 = self.ax - lay.width
        else:
            x0 = self.ax
        y0 = self.ay - lay.height / 2
        op = E.progress(t, self.start, 0.25) * (1 - E.progress(t, self.end - 0.35, 0.35))
        place(frame, pc.sprite, x0 + pc.x, y0 + pc.y, opacity=op, subpixel=self.ctx.subpixel)
        super().draw(frame, t)

    def report(self):
        r = super().report()
        x0 = self.ax - self._final_lay.width / 2
        r["text_boxes"].append({"label": "number", "text": self._fmt(self.value),
                                "bbox": [round(x0, 1), round(self.ay - self._final_lay.height / 2, 1),
                                         round(x0 + self._final_lay.width, 1), round(self.ay + self._final_lay.height / 2, 1)],
                                "size_px": round(self.st.size, 1), "family": self.st.family, "words": 1,
                                "start": self.start, "end": self.end, "missing_glyphs": self._final_lay.missing,
                                "warnings": self._final_lay.warnings})
        return r


class BarChart(Component):
    name = "bar_chart"

    def __init__(self, spec, ctx):
        super().__init__(spec, ctx)
        p = self.props
        self.items = list(p.get("items") or [])
        x0, y0, x1, y1 = ctx.safe
        self.rect = [v * (ctx.W if i % 2 == 0 else ctx.H) for i, v in enumerate(p.get("rect", [0, 0, 0, 0]))] \
            if p.get("rect") else [x0, y0 + (y1 - y0) * 0.3, x1 - x0, (y1 - y0) * 0.4]
        self.vmax = float(p.get("max") or max((float(i["value"]) for i in self.items), default=1.0))
        self.unit = str(p.get("unit", ""))
        self.lab_st = ctx.style("body", color="ink", align="left")
        self.val_st = ctx.style("label", color="muted", align="left")
        self.bar_color = ctx.color(p.get("color", "accent"))
        self.track_color = ctx.color(p.get("track_color", "ink"), alpha=0.12)
        self.stagger = float(p.get("stagger", 0.12))
        self.grow = float(p.get("grow_dur", 0.9))
        rx, ry, rw, rh = self.rect
        n = max(1, len(self.items))
        self.row_h = rh / n
        if p.get("title"):
            tst = ctx.style("h2", align="left")
            self.blocks.append(TextBlock(ctx, str(p["title"]), tst, anchor=(rx, ry - tst.size * 0.6), max_width=rw,
                                         start=self.start, end=self.end, motion=ctx.motion({"granularity": "line"}),
                                         valign="bottom", label="title"))
        for i, it in enumerate(self.items):
            self.blocks.append(TextBlock(ctx, str(it.get("label", "")), self.lab_st,
                                         anchor=(rx, ry + i * self.row_h + self.row_h * 0.08), max_width=rw,
                                         start=self.start + 0.1 + i * self.stagger, end=self.end,
                                         motion=ctx.motion({"in": "fade_up", "granularity": "block"}), valign="top",
                                         label=f"bar{i}"))
        self._val_cache: dict[str, Piece] = {}

    def draw(self, frame, t):
        if not self.active(t):
            return
        super().draw(frame, t)
        rx, ry, rw, rh = self.rect
        fade = 1 - E.progress(t, self.end - 0.35, 0.35)
        bar_h = max(4, self.row_h * 0.22)
        for i, it in enumerate(self.items):
            p = E.out_expo(E.progress(t, self.start + 0.25 + i * self.stagger, self.grow))
            y = ry + i * self.row_h + self.row_h * 0.08 + self.lab_st.size * 1.45
            track = Image.new("RGBA", (max(1, int(rw * 0.82)), int(bar_h)), self.track_color)
            place(frame, track, rx, y, opacity=fade * min(1, p * 3 + 0.0001), subpixel=False)
            w = rw * 0.82 * float(it["value"]) / self.vmax * p
            if w >= 1:
                place(frame, _rounded_rect_sprite(w, bar_h, bar_h / 2, self.bar_color), rx, y, opacity=fade, subpixel=False)
            v = float(it["value"]) * p
            dec = int(self.props.get("decimals", 0))
            txt = f"{v:,.{dec}f}{self.unit}"
            if txt not in self._val_cache:
                self._val_cache[txt] = render_pieces(layout_text(txt, self.val_st), "block")[0]
            pc = self._val_cache[txt]
            # values live in a fixed column after the track (never on top of the empty track)
            place(frame, pc.sprite, rx + rw * 0.82 + bar_h * 1.6 + pc.x, y - (pc.box[3] - bar_h) / 2 + pc.y,
                  opacity=fade * min(1.0, p * 2), subpixel=False)


class Callout(Component):
    name = "callout"

    def __init__(self, spec, ctx):
        super().__init__(spec, ctx)
        p = self.props
        self.target = (p["target"][0] * ctx.W, p["target"][1] * ctx.H)
        lp = p.get("label_position", [min(0.85, p["target"][0] + 0.2), max(0.15, p["target"][1] - 0.12)])
        self.label_xy = (lp[0] * ctx.W, lp[1] * ctx.H)
        self.color = ctx.color(p.get("color", "accent"))
        self.lw = max(2, ctx.short * 0.004)
        align = "left" if self.label_xy[0] >= self.target[0] else "right"
        st = ctx.style("label", color=p.get("text_color", "ink"), align=align, size=p.get("size", "body"),
                       case=None)
        st = replace(st, shadow=self.shadow_for(st.size))
        off = st.size * 0.5 * (1 if align == "left" else -1)
        self.blocks.append(TextBlock(ctx, str(p.get("label", "")), st, anchor=(self.label_xy[0] + off, self.label_xy[1]),
                                     max_width=ctx.safe_width() * 0.5, start=self.start + 0.55, end=self.end,
                                     motion=ctx.motion({"in": "fade_up", "granularity": "line"}), label="label"))

    def draw(self, frame, t):
        if not self.active(t):
            return
        fade = 1 - E.progress(t, self.end - 0.3, 0.3)
        d = ImageDraw.Draw(frame)
        tx, ty = self.target
        p_dot = E.out_back(E.progress(t, self.start, 0.35))
        r = self.ctx.short * 0.012 * p_dot
        col = (*self.color[:3], int(self.color[3] * fade))
        if r > 0.5:
            d.ellipse((tx - r, ty - r, tx + r, ty + r), fill=col)
        ring = E.progress(t, self.start + 0.15, 0.9)
        if 0 < ring < 1:
            rr = self.ctx.short * (0.012 + 0.03 * ring)
            d.ellipse((tx - rr, ty - rr, tx + rr, ty + rr), outline=(*col[:3], int(col[3] * (1 - ring))), width=int(self.lw))
        p_line = E.out_cubic(E.progress(t, self.start + 0.2, 0.45))
        lx, ly = self.label_xy
        ex, ey = tx + (lx - tx) * p_line, ty + (ly - ty) * p_line
        if p_line > 0:
            d.line((tx, ty, ex, ey), fill=col, width=int(self.lw))
        super().draw(frame, t)


class Logo(Component):
    name = "logo"

    def __init__(self, spec, ctx):
        super().__init__(spec, ctx)
        p = self.props
        path = ctx.asset_resolver(p["path"]) if ctx.asset_resolver else Path(p["path"])
        img = Image.open(path).convert("RGBA")
        w = p.get("width", 0.35) * ctx.W
        h = img.height * w / img.width
        self.img = img.resize((max(1, int(w)), max(1, int(h))), Image.LANCZOS)
        ax, ay = ctx.anchor(p.get("position", "center"), p.get("align", "center"))
        self.xy = (ax - self.img.width / 2, ay - self.img.height / 2)
        self.reveal = p.get("reveal", "fade")
        self.in_dur = float(p.get("in_dur", 0.9))

    def draw(self, frame, t):
        if not self.active(t):
            return
        pr = E.get("editorial")(E.progress(t, self.start, self.in_dur))
        q = E.progress(t, self.end - 0.4, 0.4)
        op = min(1, pr * 1.5) * (1 - q)
        kw = {}
        if self.reveal == "scale":
            kw["scale"] = 0.92 + 0.08 * pr
        elif self.reveal == "blur":
            kw["blur"] = (1 - pr) * 14 * self.ctx.scale
        elif self.reveal == "wipe":
            kw["clip"] = (self.xy[0], -1e6, self.xy[0] + self.img.width * pr, 1e6)
            op = 1 - q
        place(frame, self.img, self.xy[0], self.xy[1], opacity=op, subpixel=self.ctx.subpixel, **kw)

    def report(self):
        r = super().report()
        r["image_bbox"] = [round(self.xy[0], 1), round(self.xy[1], 1), round(self.xy[0] + self.img.width, 1),
                           round(self.xy[1] + self.img.height, 1)]
        return r


class EndCard(Component):
    name = "end_card"

    def __init__(self, spec, ctx):
        super().__init__(spec, ctx)
        p = self.props
        align = p.get("align", "center")
        ax, ay = ctx.anchor(p.get("position", "center"), align)
        maxw = 0.9 * ctx.safe_width()
        m = ctx.motion(p.get("animation"))
        hst = ctx.style("h1", align=align, color=p.get("color"))
        hst = replace(hst, shadow=self.shadow_for(hst.size))
        hb = TextBlock(ctx, str(p.get("headline", "")), hst, anchor=(ax, ay - hst.size * 0.4), max_width=maxw,
                       start=self.start, end=self.end, motion=m, valign="bottom", label="headline")
        self.blocks.append(hb)
        y = ay + hst.size * 0.25
        self.button = None
        if p.get("cta"):
            cst = ctx.style("label", align="center", color=p.get("cta_text_color", "bg"))
            cl = layout_text(str(p["cta"]), cst)
            pad_x, pad_y = cst.size * 1.3, cst.size * 0.8
            bw, bh = cl.width + 2 * pad_x, cl.height + 2 * pad_y
            bx = ax - bw / 2 if align == "center" else (ax if align == "left" else ax - bw)
            self.button = (bx, y, _rounded_rect_sprite(bw, bh, bh / 2, ctx.color(p.get("cta_color", "accent"))))
            self.blocks.append(TextBlock(ctx, str(p["cta"]), cst, anchor=(bx + bw / 2, y + bh / 2), max_width=bw,
                                         start=self.start + 0.45, end=self.end,
                                         motion=dict(m, **{"in": "fade", "granularity": "block"}), label="cta",
                                         fit=False))
            y += bh + cst.size * 1.2
        if p.get("handle"):
            sst = ctx.style("body", align=align, color="muted")
            self.blocks.append(TextBlock(ctx, str(p["handle"]), sst, anchor=(ax, y), max_width=maxw,
                                         start=self.start + 0.6, end=self.end,
                                         motion=dict(m, **{"in": "fade_up", "granularity": "block"}), valign="top",
                                         label="handle"))

    def draw(self, frame, t):
        if not self.active(t):
            return
        if self.button:
            bx, by, spr = self.button
            p = E.get("spring_soft")(E.progress(t, self.start + 0.35, 0.7))
            op = min(1, E.progress(t, self.start + 0.35, 0.25)) * (1 - E.progress(t, self.end - 0.3, 0.3))
            place(frame, spr, bx, by, opacity=op, scale=0.85 + 0.15 * p, subpixel=False)
        super().draw(frame, t)


class Captions(Component):
    """Burned-in captions. Cues: [{start, end, text, words:[{w,s,e,p}]}] in timeline seconds."""
    name = "captions"

    def __init__(self, spec, ctx):
        super().__init__(spec, ctx)
        p = self.props
        ts = ctx.ts
        cap = dict(ts.get("caption", {}))
        cap.update({k: v for k, v in p.items() if k in ("style", "highlight", "weight", "stroke", "font")})
        self.style_name = cap.get("style", "clean")
        role = "caption"
        st = ctx.style(role, size=p.get("size"), weight=cap.get("weight"), align="center")
        if cap.get("font") and cap["font"] in ts["fonts"]:
            st = replace(st, family=ts["fonts"][cap["font"]]["family"])
        if self.style_name == "minimal":
            st = replace(st, size=st.size * 0.85, color=ctx.color("ink", alpha=0.92))
        if self.style_name in ("clean", "minimal"):
            st = replace(st, shadow={"dx": 0, "dy": max(1, int(st.size * 0.04)), "blur": st.size * 0.12,
                                     "color": (0, 0, 0, 170)})
        if self.style_name == "bold_highlight":
            st = replace(st, stroke=st.size * float(cap.get("stroke", 0.08)), stroke_color=(0, 0, 0, 255),
                         shadow={"dx": 0, "dy": int(st.size * 0.05), "blur": st.size * 0.06, "color": (0, 0, 0, 160)})
        self.st = st
        self.hl_color = ctx.color(cap.get("highlight", "accent"))
        self.word_hl = bool(p.get("word_highlight", self.style_name == "bold_highlight"))
        self.min_conf = float(p.get("min_confidence", 0.6))
        pos = p.get("position", "caption")
        self.anchor = ctx.anchor({"lower": "caption", "middle": "center", "upper": "upper"}.get(pos, pos), "center")
        self.maxw = p.get("max_width", 0.88) * ctx.safe_width()
        self.cues = sorted(p.get("cues") or [], key=lambda c: c["start"])
        self._cache: dict[int, dict] = {}
        self.avoid: list[tuple[float, float, float]] = []  # (start, end, top_y) regions to stay above
        self.plate_color = ctx.color(p.get("plate_color", "plate"))

    def _prep(self, i: int) -> dict:
        if i in self._cache:
            return self._cache[i]
        cue = self.cues[i]
        lay = layout_text(cue["text"], self.st, self.maxw)
        base = render_pieces(lay, "word")
        hl = render_pieces(lay, "word", color=self.hl_color) if self.word_hl else None
        x0 = self.anchor[0] - lay.width / 2
        y0 = self.anchor[1] - lay.height / 2
        words = cue.get("words") or []
        times = None
        if self.word_hl and words and len(words) == len(lay.words) and \
                all(float(w.get("p", 1.0)) >= self.min_conf for w in words):
            times = [(float(w["s"]), float(w["e"])) for w in words]
        plates = []
        if self.style_name == "box":
            pad = self.st.size * 0.35
            for li in range(len(lay.lines)):
                lw = lay.line_widths[li]
                lx = x0 + lay.line_x(li)
                plates.append((lx - pad, y0 + li * lay.line_height - pad * 0.3,
                               _rounded_rect_sprite(lw + 2 * pad, lay.line_height + pad * 0.6, pad * 0.6, self.plate_color)))
        d = {"lay": lay, "base": base, "hl": hl, "x0": x0, "y0": y0, "times": times, "plates": plates}
        self._cache[i] = d
        if len(self._cache) > 6:
            self._cache.pop(next(iter(self._cache)))
        return d

    def draw(self, frame, t):
        for i, cue in enumerate(self.cues):
            if cue["start"] <= t < cue["end"]:
                d = self._prep(i)
                fade_in = E.progress(t, cue["start"], 0.08)
                dy = self._lift(cue, d)
                for px, py, spr in d["plates"]:
                    place(frame, spr, px, py + dy, opacity=fade_in * 0.95, subpixel=False)
                for wi, pc in enumerate(d["base"]):
                    use = pc
                    sc = 1.0
                    if d["times"] and d["hl"]:
                        s, e = d["times"][wi]
                        if s <= t < max(e, s + 0.12):
                            use = d["hl"][wi]
                            if self.style_name == "bold_highlight":
                                sc = 1.0 + 0.06 * (1 - E.progress(t, s, 0.18))
                    place(frame, use.sprite, d["x0"] + use.x, d["y0"] + use.y + dy, opacity=fade_in, scale=sc,
                          subpixel=self.ctx.subpixel)

    def _lift(self, cue: dict, d: dict) -> float:
        """Vertical shift so a cue never sits on top of an active lower third (engine-level layout rule)."""
        dy = 0.0
        bottom = d["y0"] + d["lay"].height
        for s, e, top in self.avoid:
            if s < cue["end"] and cue["start"] < e:
                dy = min(dy, (top - self.ctx.H * 0.02) - bottom)
        return dy

    def report(self):
        r = super().report()
        boxes, warns = [], []
        for i, cue in enumerate(self.cues):
            lay = layout_text(cue["text"], self.st, self.maxw)
            x0 = self.anchor[0] - lay.width / 2
            y0 = self.anchor[1] - lay.height / 2
            y0 += self._lift(cue, {"y0": y0, "lay": lay})
            if lay.missing:
                warns.append(f"cue {i}: missing glyphs {''.join(lay.missing)!r}")
            if len(lay.lines) > 2:
                warns.append(f"cue {i}: {len(lay.lines)} lines (max 2)")
            boxes.append({"label": f"cue{i}", "text": cue["text"], "bbox": [round(x0, 1), round(y0, 1),
                          round(x0 + lay.width, 1), round(y0 + lay.height, 1)], "size_px": round(self.st.size, 1),
                          "family": self.st.family, "words": len(lay.words), "start": cue["start"], "end": cue["end"],
                          "missing_glyphs": lay.missing, "warnings": lay.warnings})
        r["text_boxes"] = boxes
        r["warnings"] = warns
        r["word_highlight"] = self.word_hl
        return r


class ProgressBar(Component):
    name = "progress_bar"

    def __init__(self, spec, ctx):
        super().__init__(spec, ctx)
        p = self.props
        self.h = max(2, p.get("thickness", 0.006) * ctx.short)
        self.y = 0 if p.get("position", "top") == "top" else ctx.H - self.h
        self.color = ctx.color(p.get("color", "accent"))

    def draw(self, frame, t):
        if not self.active(t):
            return
        w = (t - self.start) / max(1e-6, self.end - self.start) * self.ctx.W
        if w >= 1:
            place(frame, Image.new("RGBA", (int(w), int(self.h)), self.color), 0, self.y, subpixel=False)


class Shape(Component):
    name = "shape"

    def __init__(self, spec, ctx):
        super().__init__(spec, ctx)
        p = self.props
        self.kind = p.get("kind", "rect")
        r = p.get("rect", [0.1, 0.5, 0.8, 0.004])
        self.rect = (r[0] * ctx.W, r[1] * ctx.H, r[2] * ctx.W, r[3] * ctx.H)
        self.color = ctx.color(p.get("color", "accent"))
        self.radius = p.get("radius", 0) * ctx.short
        self.draw_on = p.get("draw_on", True)
        self.in_dur = float(p.get("in_dur", 0.6))

    def draw(self, frame, t):
        if not self.active(t):
            return
        p = E.out_expo(E.progress(t, self.start, self.in_dur)) if self.draw_on else 1.0
        op = (1 - E.progress(t, self.end - 0.3, 0.3)) * (1 if self.draw_on else E.progress(t, self.start, self.in_dur))
        x, y, w, h = self.rect
        if self.kind == "rect":
            ww = max(1, w * p)
            place(frame, _rounded_rect_sprite(ww, h, self.radius, self.color), x, y, opacity=op, subpixel=False)
        elif self.kind == "circle":
            img = Image.new("RGBA", (max(1, int(w)), max(1, int(h))), (0, 0, 0, 0))
            ImageDraw.Draw(img).ellipse((0, 0, img.width - 1, img.height - 1), fill=self.color)
            place(frame, img, x, y, opacity=op, scale=max(0.01, p))


class ImageComp(Component):
    name = "image"

    def __init__(self, spec, ctx):
        super().__init__(spec, ctx)
        p = self.props
        path = ctx.asset_resolver(p["path"]) if ctx.asset_resolver else Path(p["path"])
        img = Image.open(path).convert("RGBA")
        r = p.get("rect", [0.1, 0.3, 0.8, 0.4])
        W, H = r[2] * ctx.W, r[3] * ctx.H
        if p.get("fit", "contain") == "cover":
            s = max(W / img.width, H / img.height)
        else:
            s = min(W / img.width, H / img.height)
        img = img.resize((max(1, int(img.width * s)), max(1, int(img.height * s))), Image.LANCZOS)
        if p.get("fit") == "cover":
            l, t_ = (img.width - int(W)) // 2, (img.height - int(H)) // 2
            img = img.crop((l, t_, l + int(W), t_ + int(H)))
        rad = p.get("radius", 0) * ctx.short
        if rad:
            mask = Image.new("L", img.size, 0)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, img.width - 1, img.height - 1), radius=int(rad), fill=255)
            a = img.getchannel("A")
            from PIL import ImageChops
            img.putalpha(ImageChops.multiply(a, mask))
        self.img = img
        self.xy = (r[0] * ctx.W + (W - img.width) / 2, r[1] * ctx.H + (H - img.height) / 2)
        self.motion = ctx.motion(p.get("animation") or {"in": "fade_up"})

    def draw(self, frame, t):
        if not self.active(t):
            return
        m = self.motion
        pin = E.get(m.get("ease"))(E.progress(t, self.start, float(m.get("in_dur", 0.6))))
        q = E.progress(t, self.end - float(m.get("out_dur", 0.4)), float(m.get("out_dur", 0.4)))
        pc = Piece(self.img, 0, 0, (0, 0, self.img.width, self.img.height), 0, "block")
        a = enter_state(m.get("in", "fade"), pin, pc, self.img.height * 0.2)
        place(frame, self.img, self.xy[0] + a["dx"], self.xy[1] + a["dy"], opacity=a["op"] * (1 - q),
              scale=a["scale"], blur=a["blur"], subpixel=self.ctx.subpixel)


class Scrim(Component):
    """Legibility gradient over footage (top/bottom/full)."""
    name = "scrim"

    def __init__(self, spec, ctx):
        super().__init__(spec, ctx)
        p = self.props
        import numpy as np
        where = p.get("where", "bottom")
        frac = float(p.get("height", 0.45))
        strength = float(p.get("strength", 0.65))
        col = ctx.color(p.get("color", "#000000"))
        h = int(ctx.H * frac) if where != "full" else ctx.H
        ramp = np.linspace(0, 1, h, dtype=np.float32) ** 1.6
        if where == "top":
            ramp = ramp[::-1]
        if where == "full":
            ramp = np.full(h, 1.0, np.float32)
        alpha = (ramp * 255 * strength).astype(np.uint8)
        a = Image.fromarray(np.repeat(alpha[:, None], ctx.W, axis=1), "L")
        self.img = Image.new("RGBA", (ctx.W, h), (*col[:3], 255))
        self.img.putalpha(a)
        self.y = 0 if where in ("top", "full") else ctx.H - h

    def draw(self, frame, t):
        if not self.active(t):
            return
        op = E.progress(t, self.start, 0.4) * (1 - E.progress(t, self.end - 0.4, 0.4))
        place(frame, self.img, 0, self.y, opacity=op, subpixel=False)


class Background(Component):
    """Full-frame procedural background with optional slow drift (for typography-only scenes)."""
    name = "background"

    def __init__(self, spec, ctx):
        super().__init__(spec, ctx)
        from .backgrounds import make_background
        self.img = make_background(ctx.W, ctx.H, self.props.get("spec", self.props)).convert("RGBA")
        self.drift = float(self.props.get("drift", 0.0))

    def draw(self, frame, t):
        if not self.active(t):
            return
        s = 1.0 + self.drift * E.progress(t, self.start, self.end - self.start)
        place(frame, self.img, 0, 0, scale=s, subpixel=False)


REGISTRY = {c.name: c for c in (TextComp, Title, Kinetic, LowerThird, Quote, Stat, BarChart, Callout, Logo, EndCard,
                                Captions, ProgressBar, Shape, ImageComp, Scrim, Background)}
