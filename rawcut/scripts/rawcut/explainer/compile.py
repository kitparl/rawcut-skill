"""Explainer section -> Remotion props (frame-exact timing, layout boxes, karaoke caption cues)."""
from __future__ import annotations

import json
from fractions import Fraction

from .. import config as C
from ..errors import E_VALIDATION, StudioError
from ..jsonio import read_json
from .anchors import frame_of, resolve
from .brand import load_brand  # noqa: F401  (re-exported for callers)
from .words import Word

CUSTOM_DIR = C.skill_path("remotion", "src", "custom")
DATA_TYPES = {"counter", "bar_chart", "line_chart", "social_card"}
DEFAULT_ENTER = {"title_card": "pop", "diagram": "draw", "terminal": "type", "text": "fade", "end_card": "rise"}
CAPTION_BAND_H = 0.09
MAX_CHARS, MAX_LINES = 20, 2   # leave space for larger words and pill padding
MIN_ELEMENT_S = 0.5             # shorter than this, entrance + exit ramps leave the element practically invisible


def validate_section(section: dict) -> list[str]:
    import jsonschema
    schema = read_json(C.skill_path("schemas", "explainer.schema.json"))
    v = jsonschema.Draft202012Validator(schema)
    return [f"explainer/{'/'.join(str(p) for p in e.absolute_path)}: {e.message}"
            for e in sorted(v.iter_errors(section), key=lambda e: list(e.absolute_path))]


def layout(platform: str | None, captions_on: bool, reserve: float = 0) -> dict:
    sa = C.platform(platform or "instagram_reels")["safe_area"]
    x0, x1, y0, y1 = sa["left"], 1 - sa["right"], sa["top"], 1 - sa["bottom"]
    band = {"x": x0, "y": round(y1 - CAPTION_BAND_H, 4), "w": round(x1 - x0, 4), "h": CAPTION_BAND_H} \
        if captions_on else None
    top = y0 + reserve
    bottom = (band["y"] - 0.015) if band else y1
    h = bottom - top
    full = {"x": x0, "y": top, "w": x1 - x0, "h": h}
    slots = {"full": full,
             "center": {"x": x0, "y": top + 0.05 * h, "w": x1 - x0, "h": 0.90 * h},
             "top": {"x": x0, "y": top, "w": x1 - x0, "h": 0.48 * h},
             "bottom": {"x": x0, "y": top + 0.52 * h, "w": x1 - x0, "h": 0.48 * h}}
    return {"slots": {k: {kk: round(vv, 4) for kk, vv in b.items()} for k, b in slots.items()},
            "band": band, "safe": {"x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0}}


def _branding(section: dict, series: dict, brand: dict) -> dict:
    """Only publish selected fields. Never put template placeholders on screen."""
    defaults = series.get("branding", {})
    if not isinstance(defaults, dict) or any(k not in {"name", "handle", "episode", "progress"} or
                                             not isinstance(v, bool) for k, v in defaults.items()):
        raise StudioError(E_VALIDATION, "Invalid branding in brand.yaml",
                          "set name, handle, episode and progress to true or false inside branding")
    flags = {**defaults, **section.get("branding", {})}
    values = {"name": series.get("name"), "handle": brand.get("handle"), "episode": section.get("episode"),
              "progress": True}
    return {k: v for k, v in values.items() if flags.get(k) is True and v is not None
            and v not in ("", "YOUR SERIES", "@yourhandle")}


def _compose(scene: dict, elements: list[dict], slots: dict, wide: bool) -> None:
    """Use content and concurrent spans to allocate unplaced elements. Keep authored boxes exact."""
    auto = []
    for el, spec in zip(scene["elements"], elements):
        kind = el["type"]
        slot = spec.get("slot")
        city = kind == "place" and el["props"].get("kind", "city") == "city" and not el["props"].get("label")
        if (kind == "weather" or city) and slot in (None, "full"):
            el["box"] = {"x": 0, "y": 0, "w": 1, "h": 1}
            el["background"] = True
        elif slot is not None:
            el["box"] = dict(slot if isinstance(slot, dict) else slots[slot])
        else:
            el["box"] = dict(slots["full" if kind in ("diagram", "map", "phone", "browser", "place", "scene3d") else "center"])
            if kind not in ("place", "mover", "crowd"):
                auto.append(el)
    # Two or more simultaneous foreground items get stable rows (columns for widescreen).
    # Sequential replacements reuse a row. No jumping when the next element appears.
    lanes = []
    end = 0
    for el in sorted(auto, key=lambda e: e["inF"]):
        if el["inF"] >= end:
            _arrange_lanes(lanes, slots["full"], wide)
            lanes = []
        end = max(end, el["outF"])
        lane = next((row for row in lanes if row[-1]["outF"] <= el["inF"]), None)
        if lane is None:
            lane = []
            lanes.append(lane)
        lane.append(el)
    _arrange_lanes(lanes, slots["full"], wide)


def _arrange_lanes(lanes: list[list[dict]], full: dict, wide: bool) -> None:
    """Split only overlapping groups. A solo visual later in the scene gets its whole slot back."""
    if len(lanes) < 2:
        return
    axis, extent = ("x", "w") if wide else ("y", "h")
    step = full[extent] / len(lanes)
    for i, lane in enumerate(lanes):
        for el in lane:
            el["box"] = {**full, axis: round(full[axis] + (i + 0.02) * step, 4), extent: round(step * 0.96, 4)}


def _transition(scene: dict, previous: dict | None) -> str:
    if not previous:
        return "cut"
    kinds = {e["type"] for e in scene["elements"]}
    if "title_card" in kinds or scene["state"] != previous["state"]:
        return "push"
    if kinds & {"map", "diagram", "place", "bar_chart", "line_chart", "scene3d"}:
        return "pull"
    if kinds & {"phone", "notification", "chat", "list", "browser"}:
        return "slide"
    return "cut"


def _caption_cues(words: list[Word], fps: Fraction, total: int) -> list[dict]:
    from ..captions import build_cues
    cues = build_cues([{"w": w.roman, "s": w.start, "e": w.end, "p": w.prob} for w in words],
                      max_chars=MAX_CHARS, max_lines=MAX_LINES, drop_fillers=False)
    out = []
    for c in cues:
        ws = [{"text": w["w"].strip(), "inF": frame_of(w["s"], fps), "outF": frame_of(w["e"], fps)}
              for w in c.get("words", [])]
        # hard limit: a cue never exceeds MAX_LINES * MAX_CHARS characters (build_cues may overshoot on pauses)
        chunks, cur = [], []
        for w in ws:
            if cur and len(" ".join(x["text"] for x in cur + [w])) > MAX_CHARS * MAX_LINES:
                chunks.append(cur)
                cur = []
            cur.append(w)
        if cur:
            chunks.append(cur)
        for k, ch in enumerate(chunks):
            start = min(frame_of(c["start"], fps), ch[0]["inF"]) if k == 0 else ch[0]["inF"]
            end = min(total, frame_of(c["end"], fps)) if k == len(chunks) - 1 else chunks[k + 1][0]["inF"]
            out.append({"inF": start, "outF": end, "words": ch})
    for k in range(1, len(out)):
        out[k - 1]["outF"] = min(out[k - 1]["outF"], out[k]["inF"])
    return [c for c in out if c["outF"] > c["inF"]]


# (list key, anchor key) per component whose parts can appear on their own spoken word
NESTED = {"diagram": [("nodes", "in"), ("edges", "in")], "chat": [("messages", "at")], "list": [("items", "at")],
          "map": [("highlight", "in")], "scene3d": [("items", "in")]}


def _nested_timing(el: dict, inF: int, outF: int, *, words, fps, known) -> dict:
    """Resolve per-part anchors (diagram nodes/edges, chat messages, list rows, map pins) to `inF` frames."""
    props = json.loads(json.dumps(el.get("props") or {}))  # deep copy; the plan stays untouched
    if el["type"] == "diagram":
        ids = {n["id"] for n in props.get("nodes", [])}
        for e in props.get("edges", []):
            for end in ("from", "to"):
                if e[end] not in ids:
                    raise StudioError(E_VALIDATION, f"element {el['id']!r}: edge {end} {e[end]!r} is not a node",
                                      f"nodes: {sorted(ids)}")
    for key, akey in NESTED.get(el["type"], []):
        for k, part in enumerate(props.get(key) or []):
            if akey not in part:
                continue
            f = resolve(part.pop(akey), words=words, fps=fps, known=known)
            if not (inF <= f < outF):
                raise StudioError(E_VALIDATION, f"element {el['id']!r}: {key}[{k}] anchor frame {f} is outside the "
                                  f"element's visible span {inF}..{outF}", "anchor the part to a word said while "
                                  "the element is on screen (or move the element's in/out)")
            part["inF"] = f
    return props


def compile_explainer(section: dict, words: list[Word], *, fps: Fraction, W: int, H: int, brand: dict,
                      voice_frames: int, project: str | None = None) -> dict:
    section = json.loads(json.dumps(section, default=str))  # deep copy; the plan stays untouched
    for sc in section.get("scenes") or []:
        if "true" in sc and "on" not in sc:   # YAML 1.1 reads a bare `on:` key as boolean True
            sc["on"] = sc.pop("true")
    errs = validate_section(section)
    if errs:
        raise StudioError(E_VALIDATION, f"explainer section does not match schema ({len(errs)} issues)",
                          "template: templates/plans/explainer_template.yaml", {"errors": errs})
    series_key = section.get("series", "default")
    series = (brand.get("series") or {}).get(series_key)
    if series is None:
        raise StudioError(E_VALIDATION, f"explainer.series {series_key!r} is not in brand.yaml",
                          f"known: {sorted(brand.get('series') or {})}")
    theme = section.get("theme") or series.get("theme", "neon-hud")
    total = voice_frames + frame_of(float(section.get("tail", 1.0)), fps)
    cap_on = (section.get("captions") or {}).get("style", "karaoke") != "none"
    branding = _branding(section, series, brand)
    # Header measurements scale with the short edge, just like the Remotion text.
    unit = min(W / H, 1)
    head = (0.047 if branding.keys() - {"progress"} else 0) + (0.024 if branding.get("progress") else 0)
    lay = layout(section.get("platform"), cap_on)

    known: dict[str, tuple[int, int]] = {}
    scenes_in = section["scenes"]
    starts = []
    for k, sc in enumerate(scenes_in):
        f = 0 if (k == 0 and "on" not in sc) else resolve(sc.get("on", 0), words=words, fps=fps, known=known)
        if starts and f <= starts[-1]:
            raise StudioError(E_VALIDATION, f"scene {sc['id']!r} starts at frame {f}, not after the previous scene "
                              f"({starts[-1]})", "scene `on:` anchors must be in spoken order")
        if f >= total:
            raise StudioError(E_VALIDATION, f"scene {sc['id']!r} starts after the video ends (frame {f} ≥ {total})")
        starts.append(f)
    scenes = []
    for k, sc in enumerate(scenes_in):
        a, b = starts[k], (starts[k + 1] if k + 1 < len(starts) else total)
        if sc["id"] in known:
            raise StudioError(E_VALIDATION, f"duplicate id {sc['id']!r}")
        known[sc["id"]] = (a, b)
        scenes.append({"id": sc["id"], "from": a, "to": b, "title": sc.get("title"),
                       "state": sc.get("state", "neutral"), "elements": []})
    labels = []
    for index, (sc, out) in enumerate(zip(scenes_in, scenes)):
        specs = sc.get("elements") or []
        title_h = 0.126 if sc.get("title") else 0
        label_h = 0.036 if any(e.get("illustrative") for e in specs) else 0
        reserve = (head + title_h + label_h) * unit
        slots = layout(section.get("platform"), cap_on, reserve)["slots"]
        out["headingY"] = lay["safe"]["y"] + head * unit
        out["labelY"] = out["headingY"] + title_h * unit
        for el in specs:
            eid = el["id"]
            if eid in known:
                raise StudioError(E_VALIDATION, f"duplicate id {eid!r}")
            inF = resolve(el["in"], words=words, fps=fps, known=known) if "in" in el else out["from"]
            outF = resolve(el["out"], words=words, fps=fps, known=known) if "out" in el else out["to"]
            if not (out["from"] <= inF < outF <= out["to"]):
                raise StudioError(E_VALIDATION, f"element {eid!r}: in/out frames {inF}..{outF} must satisfy "
                                  f"{out['from']} ≤ in < out ≤ {out['to']} (scene {out['id']!r})",
                                  "anchor it to a word inside its scene, or move it to the scene where it is said")
            if outF - inF < frame_of(MIN_ELEMENT_S, fps):
                raise StudioError(E_VALIDATION, f"element {eid!r} is on screen for {outF - inF} frames — too short "
                                  f"to see (minimum {MIN_ELEMENT_S}s, entrance and exit need time)",
                                  "anchor `out:` to a later word, or drop `out:` to keep it until the scene ends")
            if el["type"] in DATA_TYPES and not el.get("source") and not el.get("illustrative"):
                raise StudioError(E_VALIDATION, f"element {eid!r} ({el['type']}) shows data: add `source:` "
                                  "(where the numbers come from) or `illustrative: true`",
                                  "never present made-up numbers as real")
            if el.get("illustrative"):
                labels.append(eid)
            el = dict(el, props=_nested_timing(el, inF, outF, words=words, fps=fps, known=known))
            if el["type"] == "custom":
                comp = el["props"]["component"]
                d = CUSTOM_DIR / str(project or "")
                # exact (case-sensitive) name: macOS would let ferry.tsx satisfy Ferry and register another key
                if not project or not d.is_dir() or f"{comp}.tsx" not in {p.name for p in d.iterdir()}:
                    raise StudioError(E_VALIDATION, f"element {eid!r}: custom component not found: "
                                      f"remotion/src/custom/{project}/{comp}.tsx",
                                      "write it (default export, element contract), render stills to check it, "
                                      "then build again — see workflows/explainer.md#custom-components")
                el["props"]["component_key"] = f"custom:{project}/{comp}"
            if el["type"] == "end_card" and branding.get("handle"):
                el["props"].setdefault("handle", branding["handle"])
            known[eid] = (inF, outF)
            out["elements"].append({"id": eid, "type": el["type"], "props": el.get("props") or {},
                                    "inF": inF, "outF": outF,
                                    "enter": el.get("enter", DEFAULT_ENTER.get(el["type"], "rise")),
                                    "exit": el.get("exit", "fade"), "state": el.get("state", out["state"]),
                                    "illustrative": bool(el.get("illustrative")), "sfx": el.get("sfx")})
        _compose(out, specs, slots, W > H)
        # Let the heading carry a long opening beat, without moving any spoken-word anchor.
        first = min((el["inF"] for el in out["elements"]), default=out["to"])
        if out["title"] and first - out["from"] >= frame_of(0.75, fps):
            out["heroUntil"] = first
        transition = sc.get("transition", "auto")
        out["transition"] = (_transition(out, scenes[index - 1] if index else None)
                             if transition == "auto" else transition)
    from .qc import _strings
    from .typepacks import NO_TONE_TYPES, choose_pack, mark_emphasis, word_key
    texts = [s["title"] for s in scenes_in if s.get("title")] + [t for s in scenes_in for e in s.get("elements") or []
                                                                  if e["type"] not in NO_TONE_TYPES
                                                                  for t in _strings(e.get("props"))]
    pack = choose_pack(section, series, texts)
    title_words = {k for s in scenes_in for e in s.get("elements") or [] if e["type"] == "title_card"
                   for w in str((e.get("props") or {}).get("text", "")).split() if len(k := word_key(w)) >= 4}
    cues = _caption_cues(words, fps, total) if cap_on else []
    mark_emphasis(cues, (section.get("captions") or {}).get("emphasis"), title_words)
    return {"theme": theme, "typePack": pack,
            "series": branding or None,
            "accent": series.get("accent"),
            "fps": float(fps) if fps.denominator != 1 else int(fps), "width": W, "height": H,
            "durationInFrames": total, "scenes": scenes,
            "captions": cues,
            "captionBand": lay["band"], "safe": lay["safe"], "illustrative_labels": labels,
            "sound": section.get("sound") or {}}
