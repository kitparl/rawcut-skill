"""Heuristic draft plans. Clearly a starting point — Claude must apply creative judgment.

montage       best-scoring shots, hook first, rest chronological, beat-synced music, title + end card
talking_head  transcript-driven jump cuts: drop long pauses and fillers, alternate punch-ins, bold captions
typography    no footage: one kinetic scene per line of brief.md over procedural backgrounds
"""
from __future__ import annotations

import re

from .errors import E_STATE, StudioError
from .ingest import load_inventory
from .jsonio import read_json, read_yaml


def _music(inv: dict) -> dict | None:
    ms = [a for a in inv["assets"] if a["role"] == "music" and a["status"] == "ok"]
    return ms[0] if ms else None


def _ref(ws, project, a) -> str:
    return a["path"]


def autoplan(ws, project: str, cfg: dict, *, style: str = "montage", duration: float = 30.0,
             profile: str = "vertical", type_system: str = "editorial", title: str | None = None) -> dict:
    inv = load_inventory(ws, project)
    intake_d = read_yaml(ws.project_state_dir(project) / "intake.yaml", {}) or {}
    sp = read_json(ws.project_state_dir(project) / "style_profile.json") or {}
    plan: dict = {"schema": "rawcut.plan/1", "project": project, "title": title or f"{project} draft",
                  "intent": "heuristic autoplan draft — refine with creative judgment",
                  "output": {"profile": profile, "fps": 30, "target_duration": duration,
                             "platform": intake_d.get("platform") or ("instagram_reels" if profile == "vertical" else "youtube")},
                  "style": {"type_system": type_system, "grade": "neutral_clean", "match_exposure": True},
                  "video": [], "graphics": [], "audio": {},
                  "assumptions": [f"autoplan:{style} heuristic; shot choice by measured score, not visual understanding"]}
    music = _music(inv)
    if style == "typography":
        return _typography(ws, project, plan, duration, music)
    summ = read_json(ws.project_state_dir(project) / "analysis" / "summary.json")
    if not summ:
        raise StudioError(E_STATE, "no analysis yet", f"run: studio.py analyze --project {project}")
    if style == "talking_head":
        return _talking_head(ws, project, inv, plan, duration, music)
    med = (sp.get("summary") or {}).get("median_shot_s")
    shot_len = max(0.8, min(4.0, med)) if med else (1.8 if duration <= 30 else 2.6)
    end_card = 2.5
    n = max(1, int((duration - end_card) / shot_len))
    sel = [s for s in summ["candidate_selects"] if s["duration"] >= 0.8 and "frozen_or_static" not in s["flags"]]
    if not sel:
        raise StudioError(E_STATE, "no usable shots found by analysis", "check contact sheets; footage may be unusable")
    chosen, per_asset = [], {}
    for s in sel:
        if per_asset.get(s["asset_id"], 0) >= max(2, n // 3 + 1):
            continue
        chosen.append(s)
        per_asset[s["asset_id"]] = per_asset.get(s["asset_id"], 0) + 1
        if len(chosen) >= n:
            break
    hook, rest = chosen[0], sorted(chosen[1:], key=lambda s: (s["path"], s["start"]))
    fill = (duration - end_card) / len(chosen)  # few selects: hold shots longer rather than under-run
    if fill > shot_len:
        shot_len = min(fill, 4.5)
        plan["assumptions"].append(f"only {len(chosen)} usable selects: shots held ~{shot_len:.1f}s to approach target")
    for i, s in enumerate([hook] + rest):
        L = min(shot_len, s["duration"] - 0.1)
        st = s["start"] + max(0.05, (s["duration"] - L) / 2)
        item = {"asset": s["path"], "in": round(st, 3), "out": round(st + L, 3), "fit": "fill", "focus": "auto",
                "note": f"score {s['score']:.2f} ({', '.join(s['reasons']) or 'heuristic'})"}
        if i == 0:
            item["punch_in"] = 1.06
            item["note"] = "hook: highest-scoring shot first. " + item["note"]
        if i > 0 and i % 3 == 0:
            item["transition"] = {"type": "dissolve", "duration": 0.3}
        if music:
            item["audio"] = "mute"
        plan["video"].append(item)
    plan["video"].append({"id": "end_bg", "color": {"gradient": {"type": "radial", "stops": ["#22201c", "#0b0b0a"]},
                                                    "vignette": 0.2}, "duration": end_card, "transition":
                          {"type": "dip_to_black", "duration": 0.4}, "note": "end card background"})
    plan["graphics"].append({"component": "title", "at": 0.3, "duration": min(3.0, shot_len * 2),
                             "props": {"text": title or project.replace("_", " "), "position": "lower"}})
    body_end = sum(float(v["out"]) - float(v["in"]) for v in plan["video"] if "out" in v)
    plan["graphics"].append({"component": "end_card", "at": round(body_end, 2), "duration": end_card,
                             "props": {"headline": "Thanks for watching", "cta": "Follow for more"}})
    if music:
        plan["audio"]["music"] = [{"asset": music["path"], "in": 0, "at": 0, "gain_db": -10, "fade_out": 1.5}]
        plan["beat_sync"] = {"enabled": True, "tolerance": 0.2, "grid": "beats"}
    return plan


def _talking_head(ws, project, inv, plan, duration, music) -> dict:
    from .transcribe import all_words, load_transcript
    speech = None
    for a in inv["assets"]:
        if a["role"] == "footage" and a["status"] == "ok":
            tr = load_transcript(ws, project, a["id"])
            if tr and all_words(tr):
                speech = (a, tr)
                break
    if not speech:
        raise StudioError(E_STATE, "no transcript found", f"run: studio.py analyze --project {project} --transcribe")
    a, tr = speech
    words = [w for w in all_words(tr) if not w.get("filler")]
    segs, cur = [], [words[0]]
    for w in words[1:]:
        if w["s"] - cur[-1]["e"] > 0.5:
            segs.append(cur)
            cur = [w]
        else:
            cur.append(w)
    segs.append(cur)
    total = 0.0
    for i, sg in enumerate(segs):
        s, e = max(0.0, sg[0]["s"] - 0.08), sg[-1]["e"] + 0.12
        if total + (e - s) > duration:
            break
        plan["video"].append({"asset": a["path"], "in": round(s, 3), "out": round(e, 3), "fit": "fill", "focus": "auto",
                              "punch_in": {"from": 1.0 if i % 2 == 0 else 1.1, "to": 1.0 if i % 2 == 0 else 1.1},
                              "note": f"speech segment {i}: '{' '.join(w['w'] for w in sg)[:60]}'"})
        total += e - s
    plan["captions"] = {"enabled": True, "source": "transcript", "burn_in": True, "style": "bold_highlight",
                        "word_highlight": True}
    plan["style"]["type_system"] = "bold_social"
    plan["assumptions"].append("pauses > 0.5 s and filler words removed (jump cuts); alternate 1.0/1.1 framing hides cuts")
    if music:
        plan["audio"]["music"] = [{"asset": music["path"], "gain_db": -20, "fade_out": 1.0, "duck": True}]
    return plan


def _typography(ws, project, plan, duration, music) -> dict:
    brief = ws.raw_dir(project) / "brief.md"
    lines = []
    if brief.exists():
        for l in brief.read_text(encoding="utf-8").splitlines():
            l = re.sub(r"^[#>*\-\s]+", "", l).strip()
            if l and len(l) < 90:
                lines.append(l)
    lines = lines[:8] or ["Replace this line with your script."]
    per = duration / len(lines)
    plan["style"]["type_system"] = plan["style"].get("type_system") or "editorial"
    for i, l in enumerate(lines):
        plan["video"].append({"color": {"gradient": {"type": "radial", "stops": ["#1d1a16", "#0b0a09"]}, "vignette": 0.25},
                              "duration": round(per, 2), "note": f"scene {i}"})
        plan["graphics"].append({"component": "kinetic", "at": round(i * per + 0.2, 2), "duration": round(per - 0.3, 2),
                                 "props": {"text": l, "mode": "swap", "words_per_phrase": 3, "position": "center"}})
    if music:
        plan["audio"]["music"] = [{"asset": music["path"], "gain_db": -12, "fade_out": 1.5}]
    else:
        plan["audio"]["silent"] = True
        plan["assumptions"].append("no music available: intentional silence (add licensed music to 03_MISC_ASSETS/Music)")
    return plan
