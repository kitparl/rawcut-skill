"""Procedural backgrounds: solid, linear/radial gradients, grain, vignette (numpy)."""
from __future__ import annotations

import math

import numpy as np
from PIL import Image

from .text import parse_color


def _stops(stops: list) -> list[tuple[float, np.ndarray]]:
    out = []
    n = len(stops)
    for i, s in enumerate(stops):
        if isinstance(s, dict):
            pos, col = float(s.get("at", i / max(1, n - 1))), s["color"]
        else:
            pos, col = i / max(1, n - 1), s
        out.append((pos, np.array(parse_color(col)[:3], dtype=np.float32)))
    return sorted(out, key=lambda x: x[0])


def _interp(t: np.ndarray, stops) -> np.ndarray:
    out = np.zeros(t.shape + (3,), np.float32)
    pos = [p for p, _ in stops]
    cols = np.stack([c for _, c in stops])
    for ch in range(3):
        out[..., ch] = np.interp(t, pos, cols[:, ch])
    return out


def make_background(w: int, h: int, spec: dict | str | None, seed: int = 7) -> Image.Image:
    """spec: "#hex" | {color} | {gradient: {type: linear|radial, angle, stops, center, radius}, grain, vignette}"""
    if spec is None:
        spec = {"color": "#000000"}
    if isinstance(spec, str):
        spec = {"color": spec}
    if "gradient" in spec:
        g = spec["gradient"]
        stops = _stops(g.get("stops", ["#1a1a1a", "#050505"]))
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        if g.get("type", "linear") == "radial":
            cx, cy = g.get("center", [0.5, 0.42])
            r = g.get("radius", 0.9) * math.hypot(w, h) / 2
            t = np.clip(np.hypot(xx - cx * w, yy - cy * h) / r, 0, 1)
        else:
            ang = math.radians(g.get("angle", 180))  # 180 = top->bottom
            dx, dy = math.sin(ang), -math.cos(ang)
            proj = (xx - w / 2) * dx + (yy - h / 2) * dy
            half = abs(w / 2 * dx) + abs(h / 2 * dy)
            t = np.clip((proj + half) / (2 * half), 0, 1)
        rgb = _interp(t, stops)
    else:
        col = np.array(parse_color(spec.get("color", "#000000"))[:3], np.float32)
        rgb = np.broadcast_to(col, (h, w, 3)).copy()
    vig = float(spec.get("vignette", 0) or 0)
    if vig:
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        d = np.hypot((xx - w / 2) / (w / 2), (yy - h / 2) / (h / 2)) / math.sqrt(2)
        rgb *= (1 - vig * np.clip(d, 0, 1) ** 2)[..., None]
    grain = float(spec.get("grain", 0) or 0)
    if grain:
        rng = np.random.default_rng(seed)
        rgb += rng.normal(0, 255 * grain, (h, w, 1)).astype(np.float32)
    # ordered dither to avoid banding on smooth gradients
    rng = np.random.default_rng(seed + 1)
    rgb += rng.uniform(-0.5, 0.5, (h, w, 1)).astype(np.float32)
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB")
