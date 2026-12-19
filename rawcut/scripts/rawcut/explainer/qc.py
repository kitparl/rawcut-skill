"""Explainer-specific QC on the compiled props (layout boxes, text sizes, hold times, glyph coverage).

Checks use the same PASS/FAIL + severity semantics as rawcut.qc.Checks:
  X01 safe area · X02 primary text size · X03 hold time · X04 caption overlap · X05 glyphs · X06 illustrative data.
"""
from __future__ import annotations

import re
import unicodedata

from ..config import skill_path
from .brand import THEMES

# Primary (main readable) text size per component, in Remotion "units" (1/1000 of frame width), mirroring
# remotion/src/components/*.tsx. "fit" = auto-fit from the box (title_card, counter), computed below.
FONT_TOKENS: dict[str, float | str] = {
    "title_card": "fit", "text": 58, "code_card": 34, "phone": 32, "browser": 30, "chat": 32, "notification": 32,
    "form": 30, "list": 32, "social_card": 36, "terminal": 30, "icon": 28, "diagram": 28, "map": 28,
    "counter": "fit", "bar_chart": 26, "line_chart": 32, "end_card": 60,
    "weather": 28, "mover": 28, "crowd": 28, "place": 28, "scene3d": "fit",
}
TEXT_SIZE_M = {"s": 40, "m": 58, "l": 80}
# Faces a render uses besides the type pack's own (typepacks.PACKS): the theme's mono face + Mukta (last fallback).
# The pack REPLACES the theme's display/body faces, so those must not count towards glyph coverage.
MUKTA = "Mukta/Mukta-Bold.ttf"
MONO_TYPES = frozenset({"code_card", "terminal"})   # elements whose text renders in the mono face
FONT_FILES = {name: ["JetBrainsMono/JetBrainsMono[wght].ttf", MUKTA] for name in THEMES}
_WORD = re.compile(r"\S+")


def _strings(o) -> list[str]:
    if isinstance(o, str):
        return [o]
    if isinstance(o, dict):
        return [s for k, v in o.items() if k not in ("type", "lang", "icon", "name", "id", "from", "to", "state")
                for s in _strings(v)]
    if isinstance(o, list):
        return [s for v in o for s in _strings(v)]
    return []


def _primary_px(el: dict, W: int, H: int, pack: str | None = None) -> float | None:
    """Size of the component's main readable text in px; None when it shows no text."""
    unit = W / 1000
    if el["type"] in ("icon", "weather", "mover", "crowd", "place") and not (el.get("props") or {}).get("label"):
        return None
    t = FONT_TOKENS.get(el["type"], 30)
    b = el["box"]
    bw, bh = b["w"] * W, b["h"] * H
    p = el.get("props") or {}
    if el["type"] == "title_card":
        text = str(p.get("text", ""))
        # Match TitleCard.tsx: split near the middle only in a tall box, and preserve equations.
        words = text.split()
        if bh >= bw * 0.45 and len(text) > 10 and len(words) > 1 and not re.search(r"\s[+=×÷−-]\s", text):
            longest = min(max(len(" ".join(words[:i])), len(" ".join(words[i:]))) for i in range(1, len(words)))
            lines = 2
        else:
            longest, lines = max(len(text), 1), 1
        char_w = {"bold-viral": 0.74, "editorial": 0.5, "hype": 0.48}.get(pack, 0.64)
        return min(bh * (0.66 if p.get("sub") else 0.84) / lines, bw * 0.96 / (longest * char_w))
    if el["type"] == "counter":
        full = f"{p.get('prefix', '')}{p.get('to', 0):,}{p.get('suffix', '')}"
        return min(bh * 0.5, bw / (len(full) * 0.62))
    if el["type"] == "scene3d":   # mirrors the fit rules in Scene3D.tsx (label size on the object's surface)
        kind = p.get("kind")
        if kind == "globe":
            return None
        if kind == "layers":
            n, scale = len(p.get("items") or []), min(bw * 0.8 / 5, bh * 0.8 / (len(p.get("items") or []) * 1.06 + 0.8))
            return min(0.336 if any(i.get("sub") for i in p.get("items") or []) else 0.416,
                       min(4.2 / (max(len(i["label"]) for i in p["items"]) * 0.62), 1)) * scale if n else None
        if kind == "phone":
            return min(bw * 0.74, bh * 0.88 * 2.1 / 4.3) * min(56, *(480 / (len(s) * 0.6) for s in p.get("lines") or ["x"])) / 630
        rows = [r for r in str(p.get("text", "")).split("\n") if r.strip()] or ["x"]
        return min(bw * 0.84 / (max(map(len, rows)) * 0.78), bh * 0.78 / (len(rows) * 1.16))
    if el["type"] == "text":
        t = TEXT_SIZE_M.get(p.get("size", "m"), 58)
        text = str(p.get("text", ""))
        longest = max([1] + [len(w) for w in text.split()])
        return min(t * unit, bh / 1.25, bw / (longest * 0.65), (bw * bh / max(1, len(text))) ** 0.5)
    if el["type"] == "phone":  # nested screen content shrinks to the phone width (see Nested.tsx)
        w = min(bw * 0.62, bh * 0.5) * 0.88
        return float(t) * unit * min(1.0, w / (520 * unit))
    return float(t) * unit


def _inside(b: dict, s: dict, tol: float = 0.002) -> bool:
    return (b["x"] >= s["x"] - tol and b["y"] >= s["y"] - tol and b["x"] + b["w"] <= s["x"] + s["w"] + tol
            and b["y"] + b["h"] <= s["y"] + s["h"] + tol)


def _intersects(a: dict, b: dict) -> bool:
    return a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"] and a["y"] < b["y"] + b["h"] and b["y"] < a["y"] + a["h"]


def _cmap(theme: str, pack: str | None = None, role: str = "text") -> frozenset:
    """Code points the render can draw. role "text": the pack's faces + Mukta (the pack replaces the theme's
    display/body faces); role "mono": the theme's mono face + Mukta (code cards, terminals)."""
    from ..motion.fonts import cmap_for
    from .typepacks import DEFAULT_PACK, PACKS
    files = (FONT_FILES.get(theme, FONT_FILES["neon-hud"]) if role == "mono"
             else [*PACKS[pack if pack in PACKS else DEFAULT_PACK]["fonts"], MUKTA])
    cps: set[int] = set()
    for f in files:
        cps |= set(cmap_for(str(skill_path("assets", "fonts", *f.split("/")))))
    return frozenset(cps)


def _check(cid: str, name: str, bad: list, severity: str, expected=None, measured_ok=None) -> dict:
    return {"id": cid, "name": name, "status": "fail" if bad else "pass", "severity": severity if bad else "info",
            "measured": bad or measured_ok, "expected": expected, "evidence": None}


def glyph_issues(props: dict) -> tuple[set, set]:
    """Share the system emoji fallback detection with the license manifest."""
    els = [e for scene in props.get("scenes", []) for e in scene.get("elements", [])]
    theme, pack = props.get("theme", "neon-hud"), props.get("typePack")
    cmaps = {"text": _cmap(theme, pack), "mono": _cmap(theme, pack, "mono")}
    texts = [("mono" if e["type"] in MONO_TYPES else "text", s) for e in els for s in _strings(e.get("props"))]
    texts += [("text", s["title"]) for s in props["scenes"] if s.get("title")]
    texts += [("text", w["text"]) for c in props.get("captions", []) for w in c["words"]]
    ser = props.get("series") or {}
    texts += [("mono", str(ser.get("name", ""))), ("mono", str(ser.get("handle", "")))]   # SeriesFrame is mono
    missing, emoji = set(), set()
    for role, t in texts:
        cmap = cmaps[role]
        for ch in t:
            if ch.isspace() or ord(ch) in cmap or unicodedata.category(ch) in ("Mn", "Me", "Cf"):
                continue
            (emoji if unicodedata.category(ch) == "So" else missing).add(ch)
    return missing, emoji


def explainer_checks(props: dict, cfg: dict) -> list[dict]:
    W, H, fps = props["width"], props["height"], float(props["fps"])
    safe = props.get("safe") or {"x": 0.06, "y": 0.11, "w": 0.81, "h": 0.68}
    band = props.get("captionBand")
    min_px = cfg["typography"]["min_size_frac"] * min(W, H)
    wps = float(cfg["typography"].get("reading_wps", 3.2))
    els = [e for s in props["scenes"] for e in s["elements"]]

    foreground = [e for e in els if not e.get("background")]
    outside = [{"id": e["id"], "box": e["box"]} for e in foreground if not _inside(e["box"], safe)]
    if band and not _inside(band, safe):
        outside.append({"id": "captions", "box": band})
    small = [{"id": e["id"], "type": e["type"], "size_px": round(px, 1)} for e in els
             if (px := _primary_px(e, W, H, props.get("typePack"))) is not None and px < min_px - 0.5]
    holds = []
    for e in els:
        n = sum(len(_WORD.findall(s)) for s in _strings(e.get("props")))
        if not n:
            continue
        need = max(1.0, n / wps + 0.5)
        have = (e["outF"] - e["inF"]) / fps
        if have + 1e-6 < need:
            holds.append({"id": e["id"], "words": n, "on_screen_s": round(have, 2), "needs_s": round(need, 2)})
    overlap = [{"id": e["id"], "box": e["box"]} for e in foreground if band and _intersects(e["box"], band)]

    missing, emoji = glyph_issues(props)
    checks = [
        _check("X01", "elements inside platform safe area", outside, "major", safe),
        _check("X02", "primary text readable on phone", small, "minor", f">= {min_px:.0f}px"),
        _check("X03", "text hold times", holds, "minor", f">= max(1.0, words/{wps:g} + 0.5) s"),
        _check("X04", "no element under the caption band", overlap, "major", band),
        _check("X05", "no missing glyphs (bundled fonts)", sorted(missing), "critical", "pack fonts (mono face for code) + Mukta"),
    ]
    if emoji:
        checks.append(_check("X05e", "emoji use the system emoji font (not bundled)", sorted(emoji), "minor"))
    labels = props.get("illustrative_labels") or []
    checks.append({"id": "X06", "name": "illustrative (not real) data is labelled", "status": "pass", "severity": "info",
                   "measured": labels or None, "expected": None, "evidence": None})
    return checks
