"""Easing curves and springs. All functions map progress p in [0,1] -> [0,1] (overshoot allowed)."""
from __future__ import annotations

import math
import re
from functools import lru_cache


def clamp01(x: float) -> float:
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def linear(p): return p
def in_quad(p): return p * p
def out_quad(p): return 1 - (1 - p) ** 2
def in_cubic(p): return p ** 3
def out_cubic(p): return 1 - (1 - p) ** 3
def in_out_cubic(p): return 4 * p ** 3 if p < 0.5 else 1 - (-2 * p + 2) ** 3 / 2
def out_quart(p): return 1 - (1 - p) ** 4
def out_quint(p): return 1 - (1 - p) ** 5
def in_out_quint(p): return 16 * p ** 5 if p < 0.5 else 1 - (-2 * p + 2) ** 5 / 2
def in_out_sine(p): return -(math.cos(math.pi * p) - 1) / 2
def out_sine(p): return math.sin(p * math.pi / 2)
def out_expo(p): return 1.0 if p >= 1 else 1 - 2 ** (-10 * p)
def in_expo(p): return 0.0 if p <= 0 else 2 ** (10 * p - 10)


def in_out_expo(p):
    if p <= 0:
        return 0.0
    if p >= 1:
        return 1.0
    return 2 ** (20 * p - 10) / 2 if p < 0.5 else (2 - 2 ** (-20 * p + 10)) / 2


def out_back(p, s: float = 1.70158):
    p -= 1
    return 1 + (s + 1) * p ** 3 + s * p ** 2


def in_back(p, s: float = 1.70158):
    return (s + 1) * p ** 3 - s * p ** 2


def spring_curve(stiffness: float = 180.0, damping: float = 22.0, mass: float = 1.0):
    """Damped spring step response; returned fn maps p in [0,1] over the spring's settle time."""
    w0 = math.sqrt(stiffness / mass)
    zeta = damping / (2 * math.sqrt(stiffness * mass))
    # settle time to ~0.1% of amplitude
    settle = 6.9 / (zeta * w0) if zeta < 1 else 6.9 / w0 * (1 + zeta)

    def x(t: float) -> float:
        if t <= 0:
            return 0.0
        if zeta < 1:
            wd = w0 * math.sqrt(1 - zeta * zeta)
            return 1 - math.exp(-zeta * w0 * t) * (math.cos(wd * t) + zeta * w0 / wd * math.sin(wd * t))
        return 1 - math.exp(-w0 * t) * (1 + w0 * t)

    def f(p: float) -> float:
        if p >= 1:
            return 1.0
        return x(p * settle)

    f.settle_time = settle  # type: ignore[attr-defined]
    return f


@lru_cache(maxsize=64)
def cubic_bezier(x1: float, y1: float, x2: float, y2: float):
    def bez(t, a, b):
        return 3 * (1 - t) ** 2 * t * a + 3 * (1 - t) * t ** 2 * b + t ** 3

    def dbez(t, a, b):
        return 3 * (1 - t) ** 2 * a + 6 * (1 - t) * t * (b - a) + 3 * t ** 2 * (1 - b)

    def f(p: float) -> float:
        if p <= 0:
            return 0.0
        if p >= 1:
            return 1.0
        t = p
        for _ in range(8):
            x = bez(t, x1, x2) - p
            d = dbez(t, x1, x2)
            if abs(x) < 1e-6 or d == 0:
                break
            t -= x / d
        t = clamp01(t)
        return bez(t, y1, y2)

    return f


EASINGS = {
    "linear": linear, "in_quad": in_quad, "out_quad": out_quad, "in_cubic": in_cubic, "out_cubic": out_cubic,
    "in_out_cubic": in_out_cubic, "out_quart": out_quart, "out_quint": out_quint, "in_out_quint": in_out_quint,
    "in_out_sine": in_out_sine, "out_sine": out_sine, "out_expo": out_expo, "in_expo": in_expo,
    "in_out_expo": in_out_expo, "out_back": out_back, "in_back": in_back,
    "spring": spring_curve(180, 20), "spring_soft": spring_curve(120, 22), "spring_snappy": spring_curve(320, 26),
    "editorial": cubic_bezier(0.16, 1.0, 0.3, 1.0),  # long, calm settle
    "swift": cubic_bezier(0.4, 0.0, 0.2, 1.0),
}

_BEZ = re.compile(r"cubic-bezier\(\s*([-\d.]+)\s*,\s*([-\d.]+)\s*,\s*([-\d.]+)\s*,\s*([-\d.]+)\s*\)")


def get(name: str | None):
    if not name:
        return out_cubic
    if name in EASINGS:
        return EASINGS[name]
    m = _BEZ.fullmatch(name.strip())
    if m:
        return cubic_bezier(*map(float, m.groups()))
    raise ValueError(f"unknown easing {name!r}; known: {sorted(EASINGS)} or cubic-bezier(a,b,c,d)")


def progress(t: float, start: float, dur: float) -> float:
    if dur <= 0:
        return 1.0 if t >= start else 0.0
    return clamp01((t - start) / dur)


def lerp(a: float, b: float, p: float) -> float:
    return a + (b - a) * p
