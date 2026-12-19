"""Automatic sound design for explainers: compiled props -> timed sound cues.

ui        one short sound on each element's entrance (never on exits)
ambience  a loop for exactly the span a world element (weather / mover / place) is on screen
bed       a very quiet mood pad per scene: problem = tense, solution = bright, otherwise neutral
Levels are relative to the voice (the mixer puts it at -18 LUFS): ui -18 dB, ambience -24 dB, bed -19 dB, all shifted by `level`.
"""
from __future__ import annotations

UI_GAIN, AMB_GAIN, BED_GAIN = -18.0, -24.0, -19.0    # the bed is also ducked ~10 dB under the voice
COLLAPSE_FRAMES = 6
BED_XFADE_S = 0.5          # beds overlap the next scene by this much: their fades cross instead of dipping to silence
JOIN_FRAMES = 2            # same ambience in back-to-back elements/scenes plays as one continuous cue
UI_SOUND = {"title_card": "boom", "code_card": "whoosh", "chat": "whoosh", "form": "whoosh", "list": "whoosh",
            "social_card": "whoosh", "browser": "whoosh", "phone": "whoosh", "notification": "ding",
            "end_card": "pop", "map": "whoosh", "bar_chart": "whoosh", "line_chart": "whoosh", "icon": "pop",
            "crowd": "pop", "scene3d": "whoosh"}
WEATHER = {"rain": ("rain", 0.0), "wind": ("wind", 0.0), "snow": ("wind", -6.0)}
VEHICLE = {"train": "train", "car": "engine", "bus": "engine", "truck": "engine", "bike": "engine", "plane": "jet"}
PLACE = {"city": "traffic", "station": "traffic"}


def _diagram_edges(el: dict) -> list[int]:
    p = el.get("props") or {}
    appear = {n.get("id"): n.get("inF", el["inF"] + 4 + i * 8) for i, n in enumerate(p.get("nodes") or [])}
    out = []
    for e in p.get("edges") or []:
        f = e.get("inF", max(appear.get(e.get("from"), el["inF"]), appear.get(e.get("to"), el["inF"])) + 6)
        out.append(int(f))
    return out


def _ambience(el: dict) -> tuple[str, float] | None:
    p = el.get("props") or {}
    if el["type"] == "weather":
        return WEATHER.get(p.get("kind", ""))
    if el["type"] == "mover" and p.get("vehicle") in VEHICLE:
        return VEHICLE[p["vehicle"]], 0.0
    if el["type"] == "place" and p.get("kind") in PLACE:
        return PLACE[p["kind"]], -4.0
    return None


def sound_cues(props: dict, section_sound: dict | None) -> list[dict]:
    cfg = dict(section_sound or {})
    ui_on, amb_on, bed_on = cfg.get("ui", True), cfg.get("ambience", True), cfg.get("bed", True)
    level = float(cfg.get("level", 0))
    fps = float(props["fps"])
    cues: list[dict] = []

    def add(cid, name, inF, outF, kind, gain):
        if outF > inF:
            cues.append({"id": cid, "name": name, "inF": int(inF), "outF": int(outF), "kind": kind,
                         "gain_db": gain + level})

    for sc in props["scenes"]:
        for el in sc["elements"]:
            sfx = el.get("sfx")
            if sfx == "off":
                continue
            amb = _ambience(el)
            if amb:
                if amb_on:
                    end = el["outF"]
                    p = el.get("props") or {}
                    if el["type"] == "mover" and not p.get("loop"):   # a vehicle that has arrived is silent
                        end = min(end, el["inF"] + round(3 * fps / float(p.get("speed", 1) or 1)))
                    add(el["id"], sfx or amb[0], el["inF"], end, "ambience", AMB_GAIN + amb[1])
                continue
            if not ui_on:
                continue
            if el["type"] == "terminal" and el.get("enter") == "type" and not sfx:
                add(el["id"], "typing", el["inF"], el["inF"] + round((el["outF"] - el["inF"]) * 0.7), "ui", UI_GAIN)
            elif el["type"] == "diagram" and not sfx:
                for k, f in enumerate(_diagram_edges(el)):
                    if el["inF"] <= f < el["outF"]:
                        add(f"{el['id']}#e{k}", "zip", f, min(el["outF"], f + round(0.4 * fps)), "ui", UI_GAIN)
            elif el["type"] == "counter" and not sfx:
                add(el["id"], "tick", el["inF"], min(el["outF"], el["inF"] + round(1.2 * fps)), "ui", UI_GAIN)
            else:
                name = sfx or UI_SOUND.get(el["type"])
                if name:
                    add(el["id"], name, el["inF"], min(el["outF"], el["inF"] + round(1.0 * fps)), "ui", UI_GAIN)
    # same UI sound within a few frames -> one cue (5 cards landing together are one whoosh, not a blast)
    cues.sort(key=lambda c: (c["inF"], c["id"]))
    kept: list[dict] = []
    for c in cues:
        if c["kind"] == "ui" and any(k["kind"] == "ui" and k["name"] == c["name"] and
                                     abs(k["inF"] - c["inF"]) <= COLLAPSE_FRAMES for k in kept):
            continue
        kept.append(c)
    # continuous ambience: the same loop in touching spans (e.g. rain in consecutive scenes) is one cue
    joined: list[dict] = []
    for c in sorted(kept, key=lambda c: (c["kind"], c["name"], c["inF"])):
        j = joined[-1] if joined else None
        if (j and c["kind"] == "ambience" and j["kind"] == "ambience" and j["name"] == c["name"]
                and j["gain_db"] == c["gain_db"] and c["inF"] <= j["outF"] + JOIN_FRAMES):
            j["outF"] = max(j["outF"], c["outF"])
            continue
        joined.append(dict(c))
    joined.sort(key=lambda c: (c["inF"], c["id"]))
    if bed_on:
        total = int(props["durationInFrames"])
        runs: list[list] = []   # merge consecutive scenes with the same state into one bed
        for sc in props["scenes"]:
            name = f"bed_{sc.get('state', 'neutral')}"
            if runs and runs[-1][1] == name and sc["from"] <= runs[-1][3]:
                runs[-1][3] = sc["to"]
            else:
                runs.append([sc["id"], name, sc["from"], sc["to"]])
        x = round(BED_XFADE_S * fps)
        for k, (sid, name, a, b) in enumerate(runs):
            end = min(total, b + x) if k + 1 < len(runs) else b
            add(f"bed:{sid}", name, a, end, "bed", BED_GAIN)
    return joined + [c for c in cues if c["kind"] == "bed"]
