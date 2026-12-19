"""Translate a small, explicit vocabulary to advisory QC. Never execute rule text."""
import math
import re

from .errors import E_VALIDATION, StudioError

UNITS = {"min_text_px": "px", "min_title_s": "s", "max_shot_s": "s", "max_duration_s": "s",
         "max_music_db": "dB", "min_fill_pct": "%", "max_caption_cps": "characters/s"}


def parse_check(value):
    if not value:
        return None
    try:
        key, number = value.split("=", 1)
        number = float(number)
        if key in UNITS and math.isfinite(number) and (key == "max_music_db" or number > 0) and (
                key != "min_fill_pct" or number <= 100):
            return {"metric": key, "value": number}
    except (AttributeError, ValueError):
        pass
    raise StudioError(E_VALIDATION, "expected metric=number", ", ".join(UNITS))


def infer_check(text):
    """Avoid guessing limits from incidental numbers (timecodes, episode numbers, etc.)."""
    patterns = {
        "min_text_px": r"(?:text|font)(?: size)? (?:at least|min(?:imum)?|>=) (\d+(?:\.\d+)?) ?px\b",
        "min_title_s": r"(?:hold titles?|titles? (?:at least|min(?:imum)?|>=)) (\d+(?:\.\d+)?) ?s(?:ec(?:onds?)?)?\b",
        "max_shot_s": r"(?:shots? (?:at most|max(?:imum)?|<=)|max shot) (\d+(?:\.\d+)?) ?s(?:ec(?:onds?)?)?\b",
        "max_duration_s": r"(?:max(?:imum)? duration|duration (?:at most|<=)) (\d+(?:\.\d+)?) ?s(?:ec(?:onds?)?)?\b",
        "max_music_db": r"music(?: gain)? (?:at most|max(?:imum)?|<=) (-?\d+(?:\.\d+)?) ?db\b",
        "min_fill_pct": r"(?:frame )?fill (?:at least|min(?:imum)?|>=) (\d+(?:\.\d+)?) ?%",
        "max_caption_cps": r"captions? (?:at most|max(?:imum)?|<=) (\d+(?:\.\d+)?) ?cps\b",
    }
    for key, pattern in patterns.items():
        match = re.fullmatch(pattern, " ".join(text.lower().split()).rstrip(".!"))
        if match:
            try:
                return parse_check(f"{key}={match[1]}")
            except StudioError:
                return None


def propose(text, kind):
    if kind == "rejection":
        return "editing", f"Review and avoid the rejected choice described here — {text}"
    if kind == "approval":
        return "editing", f"Consider reusing the approved treatment — {text}"
    s = text.casefold()
    if infer_check(text):
        return ("sound" if s.startswith("music") else "motion" if re.search(r"text|font|caption|title|fill", s)
                else "editing"), text
    if re.search(r"\b(text|font|type|titles?|captions?|subtitles?)\b", s):
        if re.search(r"\b(smaller|too big|too large|bahut bada|bohot bada|chh?ota karo)\b", s):
            return "motion", "Reduce the type size while keeping it legible on a phone."
        if re.search(r"\b(bigger|larger|too small|bada|bade|chota|chhota)\b", s):
            return "motion", "Increase text size within the safe area and check readability on a phone."
        return "motion", text
    if re.search(r"\b(empty|khaali|khali|sparse)\b", s):
        return "motion", "Give the main subject more of the frame and check for long empty intervals."
    if re.search(r"\b(music|audio|sound|sfx|noise|voice)\b", s):
        if "music" in s and re.search(r"\b(too loud|kam karo|lower|reduce|tez hai)\b", s):
            return "sound", "Lower the music under speech and check the dialogue balance."
        return "sound", text
    return "editing", text


def measurements(tl, report, fill_pct):
    from .timeline import fps_of
    from .explainer.qc import _primary_px
    fps = float(fps_of(tl))
    fmt, tracks = tl["format"], tl["tracks"]
    scale = fmt["width"] / report.get("width", fmt["width"])
    sizes = [b["size_px"] * scale for c in (report.get("graphics") or {}).get("components", [])
             for b in c.get("text_boxes", [])]
    titles = [(c["tl_out"] - c["tl_in"]) / fps for c in tracks.get("graphics", [])
              if c.get("component") == "title"]
    shots = []
    for c in tracks["video"]:
        if c["type"] != "explainer":
            shots.append((c["tl_out"] - c["tl_in"]) / fps)
            continue
        p = c["props"]
        for scene in p["scenes"]:
            shots.append((scene["to"] - scene["from"]) / fps)
            for el in scene["elements"]:
                px = _primary_px(el, p["width"], p["height"], p.get("typePack"))
                if px is not None:
                    sizes.append(px)
                if el["type"] == "title_card":
                    titles.append((el["outF"] - el["inF"]) / fps)
    captions = (tl.get("captions") or {}).get("cues", [])
    return {"min_text_px": min(sizes, default=None), "min_title_s": min(titles, default=None),
            "max_shot_s": max(shots, default=None), "max_duration_s": fmt["duration_frames"] / fps,
            "max_music_db": max((c["gain_db"] for c in tracks.get("audio", []) if c["role"] == "music"), default=None),
            "min_fill_pct": fill_pct,
            "max_caption_cps": max((len(c["text"].replace(" ", "")) * fps / max(1, c["end_frame"] - c["start_frame"])
                                    for c in captions), default=None)}


def learned_checks(ck, ws, project, tl, report, fill_pct):
    from .learn import Knowledge
    kn = Knowledge(ws)
    values = None
    for rule in kn.retrieve(kn.scope(project), limit=None):
        spec = rule.get("check") or infer_check(rule["rule"])
        if not spec:
            continue
        try:
            key = spec["metric"]
            bound = parse_check(f"{key}={spec['value']}")["value"]
        except (KeyError, TypeError, StudioError):
            ck.add("L-" + rule["id"], "invalid rule threshold", "warn", "minor", evidence=rule["rule"])
            continue
        values = values or measurements(tl, report or {}, fill_pct)
        actual = values[key]
        ok = actual is None or (actual >= bound if key.startswith("min") else actual <= bound)
        ck.add("L-" + rule["id"], key, "skip" if actual is None else "pass" if ok else "warn", "minor",
               round(actual, 3) if actual is not None else None, f"{bound:g} {UNITS[key]}", rule["rule"])
