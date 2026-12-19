"""Edit plan (Claude-authored, human-readable YAML)  ->  canonical timeline (frame-exact JSON).

The plan expresses creative decisions in seconds and asset paths; the compiler resolves
assets through the inventory, converts to frames, applies beat sync / J-L cuts / transitions,
computes auto-reframe paths, maps transcript words through the edit for captions, and
validates the result. See templates/plans/plan_template.yaml and schemas/plan.schema.json.
"""
from __future__ import annotations

import hashlib
import math
import re
from fractions import Fraction
from pathlib import Path

from . import timeline as T
from .config import frame_profile
from .errors import E_VALIDATION, StudioError
from .ingest import find_asset
from .jsonio import now_iso, read_json, sha256_obj
from .paths import SKILL_DIR

PLAN_SCHEMA = "rawcut.plan/1"
LAYOUTS = {
    "full": {"x": 0.0, "y": 0.0, "w": 1.0, "h": 1.0},
    "pip_top_right": {"x": 0.56, "y": 0.08, "w": 0.38, "h": None},
    "pip_top_left": {"x": 0.06, "y": 0.08, "w": 0.38, "h": None},
    "pip_bottom_right": {"x": 0.56, "y": 0.62, "w": 0.38, "h": None},
    "pip_bottom_left": {"x": 0.06, "y": 0.62, "w": 0.38, "h": None},
    "split_top": {"x": 0.0, "y": 0.0, "w": 1.0, "h": 0.5},
    "split_bottom": {"x": 0.0, "y": 0.5, "w": 1.0, "h": 0.5},
    "split_left": {"x": 0.0, "y": 0.0, "w": 0.5, "h": 1.0},
    "split_right": {"x": 0.5, "y": 0.0, "w": 0.5, "h": 1.0},
}

_TC = re.compile(r"^(?:(\d+):)?(\d+):(\d+(?:\.\d+)?)$")


def parse_time(v, what: str = "time") -> float:
    if v is None:
        raise StudioError(E_VALIDATION, f"{what} missing")
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    m = _TC.match(s)
    if m:
        h, mi, se = m.groups()
        return int(h or 0) * 3600 + int(mi) * 60 + float(se)
    if s.endswith("s"):
        s = s[:-1]
    try:
        return float(s)
    except ValueError:
        raise StudioError(E_VALIDATION, f"cannot parse {what}: {v!r}", "use seconds (12.5) or mm:ss.ms (00:12.500)")


def validate_plan_schema(plan: dict) -> list[str]:
    try:
        import jsonschema
    except Exception:
        return []
    schema = read_json(SKILL_DIR / "schemas" / "plan.schema.json")
    if not schema:
        return []
    v = jsonschema.Draft202012Validator(schema)
    return [f"{'/'.join(str(p) for p in e.absolute_path) or '<root>'}: {e.message}" for e in v.iter_errors(plan)][:30]


def _stable_id(prefix: str, *parts) -> str:
    return prefix + hashlib.sha1("|".join(str(p) for p in parts).encode()).hexdigest()[:8]


class Compiler:
    def __init__(self, ws, project: str, inventory: dict, cfg: dict, *, compute_reframe: bool = True, log=print):
        self.ws, self.project, self.inv, self.cfg = ws, project, inventory, cfg
        self.compute_reframe = compute_reframe
        self.log = log
        self.warnings: list[str] = []
        self.provenance: list[str] = []
        self._ids: set[str] = set()

    # ---------------------------------------------------------------- helpers
    def uid(self, given: str | None, prefix: str, *parts) -> str:
        cid = str(given) if given else _stable_id(prefix, *parts)
        base, k = cid, 2
        while cid in self._ids:
            cid = f"{base}_{k}"
            k += 1
        self._ids.add(cid)
        return cid

    def asset(self, ref: str) -> dict:
        a = find_asset(self.ws, self.project, self.inv, ref)
        if a["status"] != "ok":
            raise StudioError("E_MISSING_MEDIA", f"asset {a['path']} is unusable ({a['status']})",
                              "replace the file or remove it from the plan", a.get("error"))
        if not self.ws.abs(a["path"]).exists():
            raise StudioError("E_MISSING_MEDIA", f"asset file missing on disk: {a['path']}",
                              "restore the file or re-run ingest")
        return a

    _ANCHOR = re.compile(r"^@([\w\-]+)(?:\.(start|end))?\s*([+-]\s*[\d.]+)?$")

    def t(self, v, what: str = "time") -> float:
        """Timeline time: seconds, "mm:ss.ms", or a clip anchor "@clip_id[.start|.end][+/-sec]"
        (anchors keep graphics/sfx locked to picture when cuts move — e.g. after beat sync)."""
        if isinstance(v, str) and v.strip().startswith("@"):
            m = self._ANCHOR.match(v.strip().replace(" ", ""))
            if not m or m.group(1) not in self.anchors:
                raise StudioError(E_VALIDATION, f"{what}: bad anchor {v!r}",
                                  f"use @<video id>[.start|.end][+/-seconds]; ids: {sorted(self.anchors)}")
            s, e = self.anchors[m.group(1)]
            base = e if m.group(2) == "end" else s
            return float(base) + (float(m.group(3)) if m.group(3) else 0.0)
        return parse_time(v, what)

    def analysis(self, asset_id: str) -> dict | None:
        return read_json(self.ws.project_state_dir(self.project) / "analysis" / f"{asset_id}.json")

    # ---------------------------------------------------------------- compile
    def compile(self, plan: dict, version: int, parent_version: int | None = None) -> dict:
        if isinstance(plan.get("explainer"), dict):  # YAML 1.1 reads a bare `on:` key as boolean True
            plan = dict(plan, explainer=dict(plan["explainer"], scenes=[
                {("on" if k is True else k): v for k, v in sc.items()} if isinstance(sc, dict) else sc
                for sc in plan["explainer"].get("scenes") or []]))
        errs = validate_plan_schema(plan)
        if errs:
            raise StudioError(E_VALIDATION, f"plan does not match schema ({len(errs)} issues)",
                              "see details; template: templates/plans/plan_template.yaml", {"errors": errs})
        out = plan.get("output") or {}
        prof = frame_profile({"width": out["width"], "height": out["height"]} if out.get("width") else
                             out.get("profile") or self.cfg["render"]["default_profile"])
        fps = Fraction(str(out.get("fps") or self.cfg["render"]["fps"])).limit_denominator(1001000)
        self.fps = fps
        W, H = prof["width"], prof["height"]
        style = dict(plan.get("style") or {})
        style.setdefault("type_system", "editorial")
        style.setdefault("platform", out.get("platform"))
        self.W, self.H = W, H
        music_items = list((plan.get("audio") or {}).get("music") or [])
        beats = self._music_beats(music_items, plan.get("beat_sync"))

        if plan.get("explainer") is not None:
            video, audio = self._compile_explainer(plan, W, H)
        else:
            video, audio = self._compile_v1(plan.get("video") or [], style, beats, plan.get("beat_sync") or {})
        total = video[-1]["tl_out"] if video else 0
        if total <= 0:
            raise StudioError(E_VALIDATION, "plan produces an empty timeline", "add at least one video/image/color item")
        self.anchors = {c["id"]: (T.frames_to_sec(c["tl_in"], fps), T.frames_to_sec(c["tl_out"], fps)) for c in video}
        graphics = self._compile_graphics(plan.get("graphics") or [], total)
        plan_audio = dict(plan.get("audio") or {})
        for role, extra in (getattr(self, "_explainer_audio", None) or {}).items():
            plan_audio[role] = list(plan_audio.get(role) or []) + extra
        extra_audio = self._compile_audio(plan_audio, total)
        overlays = self._compile_overlays(plan.get("overlays") or [], total, audio, extra_audio)
        audio += extra_audio
        tl = {
            "schema": T.SCHEMA, "project": self.project, "version": version, "parent_version": parent_version,
            "created": now_iso(), "title": plan.get("title"), "intent": plan.get("intent"),
            "format": {"width": W, "height": H, "fps": f"{fps.numerator}/{fps.denominator}", "duration_frames": total,
                       "sample_rate": self.cfg["audio"]["sample_rate"], "pix_fmt": "yuv420p", "color": "bt709",
                       "background": style.get("background", self.cfg["render"]["background"]),
                       "label": prof.get("label")},
            "style": style, "rights": plan.get("rights", "commercial"),
            "tracks": {"video": video, "overlay": overlays, "graphics": graphics, "audio": audio},
            "captions": None,
            "audio_settings": self._audio_settings(plan.get("audio") or {}),
            "markers": [{"frame": T.sec_to_frames(self.t(m["at"]), fps), "label": m.get("label", "")}
                        for m in plan.get("markers") or []],
            "provenance": {"plan_sha256": sha256_obj(plan), "assumptions": plan.get("assumptions") or [],
                           "knowledge_applied": plan.get("knowledge_applied") or [], "notes": self.provenance},
        }
        cap = plan.get("captions") or {}
        if video and video[0]["type"] == "explainer":
            tl["captions"] = self._explainer_captions(video[0]["props"])
        elif cap.get("enabled", bool(cap)):
            tl["captions"] = self._compile_captions(cap, tl)
        tgt = out.get("target_duration")
        dur_s = T.frames_to_sec(total, fps)
        if tgt and abs(dur_s - float(tgt)) / float(tgt) > 0.1:
            self.warnings.append(f"duration {dur_s:.1f}s differs from target {tgt}s by >10%")
        if out.get("max_duration") and dur_s > float(out["max_duration"]) + 1e-6:
            raise StudioError(E_VALIDATION, f"duration {dur_s:.2f}s exceeds max_duration {out['max_duration']}s",
                              "trim the plan")
        from .stock import shots
        selected = shots(self.ws, tl)
        if selected:
            tl["provenance"]["stock_shots"] = selected
        res = T.validate(tl, self.inv, strict=True)
        tl["validation"] = {"errors": res["errors"], "warnings": res["warnings"] + self.warnings}
        return tl

    def _music_beats(self, music_items: list, bs: dict | None) -> list[float] | None:
        if not bs or not bs.get("enabled") or not music_items:
            return None
        mi = music_items[int(bs.get("music_index", 0))]
        a = self.asset(mi["asset"])
        an = self.analysis(a["id"])
        if not an or not (an.get("beats") or {}).get("beats"):
            from .beats import analyze_beats
            beats = analyze_beats(self.ws.abs(a["path"]))
        else:
            beats = an["beats"]
        if not beats.get("reliable_pulse", True):
            self.warnings.append(f"beat sync skipped: no reliable pulse in {a['path']} "
                                 f"(confidence {beats.get('tempo_confidence')})")
            return None
        src_in = parse_time(mi.get("in", 0))
        at = parse_time(mi.get("at", 0))
        grid = beats["downbeats"] if bs.get("grid") == "downbeats" else beats["beats"]
        self.provenance.append(f"beat sync: {beats.get('bpm')} BPM grid from {a['path']}")
        return [b - src_in + at for b in grid if b >= src_in]

    def _compile_v1(self, items: list, style: dict, beats, bs: dict):
        fps = self.fps
        video, audio = [], []
        cursor = Fraction(0)  # seconds, exact
        tol = float(bs.get("tolerance", 0.18))
        for i, it in enumerate(items):
            tr = it.get("transition")
            tr_s = 0.0
            if i > 0 and tr:
                tr_type = tr if isinstance(tr, str) else tr.get("type", "dissolve")
                tr_s = 0.4 if isinstance(tr, str) else parse_time(tr.get("duration", 0.4), "transition.duration")
                if tr_type not in T.TRANSITIONS:
                    raise StudioError(E_VALIDATION, f"video[{i}]: unknown transition {tr_type!r}",
                                      f"use one of {sorted(T.TRANSITIONS)}")
            start_s = cursor - Fraction(tr_s).limit_denominator(100000)
            c: dict = {"note": it.get("note"), "fit": it.get("fit", "fill"), "grade": it.get("grade"),
                       "stabilize": bool(it.get("stabilize", False))}
            if "asset" in it:
                a = self.asset(it["asset"])
                if a["kind"] == "image":
                    it = dict(it, image=it["asset"])
                else:
                    src_in = parse_time(it.get("in", 0), f"video[{i}].in")
                    dur_media = (a.get("probe") or {}).get("duration") or 0
                    src_out = parse_time(it["out"], f"video[{i}].out") if "out" in it else \
                        (src_in + parse_time(it["duration"]) * float(it.get("speed", 1.0)) if "duration" in it else dur_media)
                    if src_out > dur_media and src_out - dur_media < 0.08:
                        src_out = dur_media
                    sp = float(it.get("speed", 1.0))
                    ramp = it.get("speed_ramp")
                    D = src_out - src_in
                    if ramp:
                        s0, s1 = float(ramp.get("from", 1)), float(ramp.get("to", 1))
                        out_dur = D / s0 if abs(s1 - s0) < 1e-6 else D / (s1 - s0) * math.log(s1 / s0)
                    else:
                        out_dur = D / sp
                    # beat sync: move this clip's end cut to the nearest beat
                    if beats and i < len(items) - 1 and not ramp:
                        from .beats import snap
                        end_t = float(start_s) + out_dur
                        snapped = snap(end_t, beats, tol)
                        new_out = src_in + (snapped - float(start_s)) * sp
                        if snapped != end_t and new_out <= dur_media and new_out > src_in + 0.2:
                            self.provenance.append(f"video[{i}] cut moved {snapped - end_t:+.3f}s to beat {snapped:.3f}")
                            src_out, out_dur = new_out, (new_out - src_in) / sp
                    frames = max(1, T.sec_to_frames(out_dur, fps))
                    v = a["probe"]["video"]
                    c.update({"type": "video", "asset_id": a["id"], "path": a["path"],
                              "src_in_us": T.us(src_in), "src_out_us": T.us(src_out), "speed": sp,
                              "speed_ramp": ramp, "has_audio": bool(a["probe"].get("audio")),
                              "source": {"w": v["display_width"], "h": v["display_height"], "fps": v["fps"],
                                         "hdr": v.get("hdr"), "transfer": v.get("color_transfer"),
                                         "space": v.get("color_space"), "vfr": v.get("vfr_suspected")}})
                    c["focus"] = self._focus(it, a, src_in, src_out, c["fit"])
                    c["id"] = self.uid(it.get("id"), "c_", a["id"], src_in, src_out)
            if "image" in it:
                a = self.asset(it["image"])
                frames = max(1, T.sec_to_frames(parse_time(it.get("duration", 3.0)), fps))
                v = (a.get("probe") or {}).get("video") or {}
                c.update({"type": "image", "asset_id": a["id"], "path": a["path"], "has_audio": False,
                          "source": {"w": v.get("display_width"), "h": v.get("display_height")},
                          "focus": it.get("focus", 0.5) if not isinstance(it.get("focus"), str) else 0.5})
                c["id"] = self.uid(it.get("id"), "i_", a["id"], i)
            elif "color" in it:
                frames = max(1, T.sec_to_frames(parse_time(it.get("duration", 3.0)), fps))
                c.update({"type": "color", "background": it["color"], "has_audio": False, "fit": "fill"})
                c["id"] = self.uid(it.get("id"), "k_", str(it["color"]), i)
            elif "freeze" in it:
                fz = it["freeze"]
                a = self.asset(fz["asset"])
                frames = max(1, T.sec_to_frames(parse_time(it.get("duration", 1.0)), fps))
                at = parse_time(fz.get("at", 0))
                v = a["probe"]["video"]
                c.update({"type": "image", "freeze_of": a["id"], "asset_id": a["id"], "path": a["path"],
                          "freeze_at_us": T.us(at), "has_audio": False,
                          "source": {"w": v["display_width"], "h": v["display_height"]}, "focus": 0.5})
                c["id"] = self.uid(it.get("id"), "f_", a["id"], at)
            elif "type" not in c:
                raise StudioError(E_VALIDATION, f"video[{i}] needs one of: asset, image, color, freeze")
            pi = it.get("punch_in")
            if pi is not None:
                c["punch_in"] = {"from": 1.0, "to": float(pi), "ease": "in_out_sine"} if isinstance(pi, (int, float)) \
                    else {"from": float(pi.get("from", 1.0)), "to": float(pi.get("to", 1.08)),
                          "ease": pi.get("ease", "in_out_sine")}
            if it.get("pan"):
                c["pan"] = it["pan"]
            tl_in = T.sec_to_frames(float(start_s), fps)
            tr_frames = 0
            if i > 0 and tr:
                tr_frames = max(1, T.sec_to_frames(tr_s, fps))
                prev = video[-1]
                tl_in = prev["tl_out"] - tr_frames
                c["transition_in"] = {"type": tr if isinstance(tr, str) else tr.get("type", "dissolve"),
                                      "xfade": T.TRANSITIONS[tr if isinstance(tr, str) else tr.get("type", "dissolve")],
                                      "frames": tr_frames}
            elif video:
                tl_in = video[-1]["tl_out"]
            c["tl_in"], c["tl_out"] = tl_in, tl_in + frames
            video.append(c)
            cursor = Fraction(c["tl_out"]) / fps
            # own audio (dialogue)
            if c["type"] == "video" and c.get("has_audio"):
                aud = it.get("audio", "own")
                if aud != "mute" and not c.get("speed_ramp"):
                    opts = aud if isinstance(aud, dict) else {}
                    lead = parse_time(opts.get("lead", 0))
                    lag = parse_time(opts.get("lag", 0))
                    s_in = T.from_us(c["src_in_us"])
                    s_out = T.from_us(c["src_out_us"])
                    sp = c["speed"]
                    lead = min(lead, s_in / sp, T.frames_to_sec(c["tl_in"], fps))
                    a_in = c["tl_in"] - T.sec_to_frames(lead, fps)
                    a_out = c["tl_out"] + T.sec_to_frames(lag, fps)
                    media_d = (self.asset(c["asset_id"])["probe"] or {}).get("duration") or s_out
                    src_out_a = min(media_d, s_out + lag * sp)
                    audio.append({"id": f"{c['id']}_a", "role": "dialogue", "asset_id": c["asset_id"],
                                  "path": c["path"], "linked": c["id"],
                                  "src_in_us": T.us(s_in - lead * sp), "src_out_us": T.us(src_out_a),
                                  "tl_in": a_in, "tl_out": a_out, "speed": sp,
                                  "gain_db": float(opts.get("gain_db", 0.0)),
                                  "fade_in": max(0.012, T.frames_to_sec(tr_frames, fps)) if True else 0.012,
                                  "fade_out": 0.012,
                                  **({"bus": {"dialogue": "speech", "footage": "footage"}[opts["as"]]}
                                     if opts.get("as") in ("dialogue", "footage") else {})})
                    if tr_frames and len(audio) >= 2 and audio[-2].get("linked") == video[-2]["id"]:
                        audio[-2]["fade_out"] = max(audio[-2]["fade_out"], T.frames_to_sec(tr_frames, fps))
                elif c.get("speed_ramp") and aud != "mute":
                    self.warnings.append(f"{c['id']}: audio muted on speed ramp")
        return video, audio

    def _focus(self, it: dict, a: dict, src_in: float, src_out: float, fit: str):
        f = it.get("focus", 0.5)
        if fit != "fill":
            return None
        v = a["probe"]["video"]
        src_ar = v["display_width"] / v["display_height"]
        dst_ar = self.W / self.H
        axis = "x" if src_ar > dst_ar + 1e-3 else ("y" if src_ar < dst_ar - 1e-3 else None)
        if axis is None:
            return None
        if f == "auto" or (isinstance(f, dict) and f.get("auto")):
            if not self.compute_reframe:
                return {"axis": axis, "static": 0.5, "method": "deferred"}
            from .reframe import focus_path
            fp = focus_path(self.ws.abs(a["path"]), src_in, src_out, display_w=v["display_width"],
                            display_h=v["display_height"], axis=axis)
            self.provenance.append(f"auto-reframe {a['path']} {src_in:.2f}-{src_out:.2f}: {fp['method']} "
                                   f"({len(fp['keyframes'])} keyframes, conf {fp['confidence']})")
            return fp
        if isinstance(f, (int, float)):
            return {"axis": axis, "static": float(f)}
        if isinstance(f, (list, tuple)):
            return {"axis": axis, "static": float(f[0] if axis == "x" else f[1])}
        return {"axis": axis, "static": 0.5}

    def _layout(self, lay, a: dict | None) -> dict:
        if isinstance(lay, str):
            if lay not in LAYOUTS:
                raise StudioError(E_VALIDATION, f"unknown overlay layout {lay!r}", f"use one of {sorted(LAYOUTS)} or {{x,y,w,h}}")
            L = dict(LAYOUTS[lay])
        else:
            L = {k: float(lay[k]) for k in ("x", "y", "w") if k in lay}
            L["h"] = float(lay["h"]) if lay.get("h") is not None else None
        if L.get("h") is None:
            v = ((a or {}).get("probe") or {}).get("video") or {"display_width": 16, "display_height": 9}
            L["h"] = L["w"] * self.W * v["display_height"] / v["display_width"] / self.H
        return L

    def _spoken_words(self, tracks):
        """Map corrected transcript words through source trims, clip speed and timeline offsets."""
        from dataclasses import replace
        from .explainer.words import word_list
        from .transcribe import load_transcript
        words = []
        transcripts = {}
        for a in tracks:
            if a["role"] not in ("dialogue", "voiceover"):
                continue
            aid = a["asset_id"]
            if aid not in transcripts:
                transcripts[aid] = (word_list(self.ws, self.project, aid)
                                    if load_transcript(self.ws, self.project, aid) else [])
            start, end = T.from_us(a["src_in_us"]), T.from_us(a["src_out_us"])
            at = T.frames_to_sec(a["tl_in"], self.fps)
            for w in transcripts[aid]:
                if start <= w.start < end:
                    words.append(replace(w, start=at + (w.start - start) / a["speed"],
                                         end=at + (w.end - start) / a["speed"]))
        return sorted(words, key=lambda w: w.start)

    def _compile_overlays(self, items: list, total: int, audio: list, extra_audio: list) -> list:
        fps = self.fps
        out = []
        words = None
        dialogue = audio + extra_audio
        for i, it in enumerate(items):
            a = self.asset(it["asset"])
            if str(it["at"]).startswith("word:"):
                from .explainer.anchors import resolve
                if words is None:
                    words = self._spoken_words(dialogue)
                at = resolve(it["at"], words=words, fps=fps, known={})
            else:
                at = T.sec_to_frames(self.t(it["at"], f"overlays[{i}].at"), fps)
            c = {"type": a["kind"] if a["kind"] in ("video", "image") else "video", "asset_id": a["id"],
                 "path": a["path"], "fit": it.get("fit", "fill"), "grade": it.get("grade"),
                 "layout": self._layout(it.get("layout", "full"), a), "radius": float(it.get("radius", 0.0)),
                 "note": it.get("note"), "opacity": float(it.get("opacity", 1.0))}
            if c["type"] == "video":
                s_in = parse_time(it.get("in", 0))
                s_out = parse_time(it["out"]) if "out" in it else s_in + parse_time(it.get("duration", 2.0))
                sp = float(it.get("speed", 1.0))
                frames = max(1, T.sec_to_frames((s_out - s_in) / sp, fps))
                v = a["probe"]["video"]
                if (v.get("pix_fmt") or "").startswith(("yuva", "rgba", "gbrap")):
                    c["preserve_alpha"] = True
                    if c["radius"] or c["fit"] == "blur_fill":
                        raise StudioError(E_VALIDATION, "alpha video needs fill or fit without rounded corners")
                c.update({"src_in_us": T.us(s_in), "src_out_us": T.us(s_out), "speed": sp,
                          "source": {"w": v["display_width"], "h": v["display_height"], "fps": v["fps"],
                                     "hdr": v.get("hdr"), "transfer": v.get("color_transfer"),
                                     "space": v.get("color_space")}})
            else:
                frames = max(1, T.sec_to_frames(parse_time(it.get("duration", 2.0)), fps))
                v = (a.get("probe") or {}).get("video") or {}
                c["source"] = {"w": v.get("display_width"), "h": v.get("display_height")}
            c["focus"] = {"axis": "x", "static": float(it.get("focus", 0.5))} if isinstance(it.get("focus", 0.5), (int, float)) else None
            c["tl_in"] = at
            c["tl_out"] = min(total, at + frames)
            if c["tl_out"] < at + frames:
                self.warnings.append(f"overlays[{i}] trimmed at timeline end")
            c["id"] = self.uid(it.get("id"), "o_", a["id"], at)
            if it.get("punch_in") is not None:
                pi = it["punch_in"]
                c["punch_in"] = {"from": 1.0, "to": float(pi), "ease": "in_out_sine"} if isinstance(pi, (int, float)) else pi
            out.append(c)
            if c["type"] == "video" and it.get("audio") == "own" and a["probe"].get("audio"):
                audio.append({"id": f"{c['id']}_a", "role": "dialogue", "asset_id": a["id"], "path": a["path"],
                              "linked": c["id"], "src_in_us": c["src_in_us"],
                              "src_out_us": c["src_in_us"] + T.us(T.frames_to_sec(c["tl_out"] - c["tl_in"], fps) * c["speed"]),
                              "tl_in": c["tl_in"], "tl_out": c["tl_out"], "speed": c["speed"], "gain_db": 0.0,
                              "fade_in": 0.05, "fade_out": 0.05})
        return out

    def _compile_graphics(self, items: list, total: int) -> list:
        from .motion.components import REGISTRY
        fps = self.fps
        out = []
        for i, g in enumerate(items):
            comp = g.get("component")
            if comp not in REGISTRY:
                raise StudioError(E_VALIDATION, f"graphics[{i}]: unknown component {comp!r}", f"use one of {sorted(REGISTRY)}")
            start = self.t(g.get("at", g.get("start", 0)), f"graphics[{i}].at")
            if "end" in g:
                end = self.t(g["end"], f"graphics[{i}].end")
            elif "duration" in g:
                end = start + parse_time(g["duration"])
            else:
                end = T.frames_to_sec(total, fps)
            tl_in, tl_out = T.sec_to_frames(start, fps), min(total, T.sec_to_frames(end, fps))
            if tl_out <= tl_in:
                raise StudioError(E_VALIDATION, f"graphics[{i}] ({comp}) has no visible duration within the timeline",
                                  "anchor it to a clip: at: '@clip_id+0.2'")
            if T.sec_to_frames(end, fps) > total + 1:
                self.warnings.append(f"graphics[{i}] ({comp}) trimmed by timeline end: {end:.2f}s -> "
                                     f"{T.frames_to_sec(total, fps):.2f}s (consider anchoring with '@clip.end')")
            props = dict(g.get("props") or {})
            for k in ("path",):
                if k in props:
                    props[k] = self.asset(props[k])["path"]
            out.append({"id": self.uid(g.get("id"), "g_", comp, start, i), "component": comp, "tl_in": tl_in,
                        "tl_out": tl_out, "z": int(g.get("z", 100 + i)), "props": props, "note": g.get("note")})
        return out

    def _compile_audio(self, a: dict, total: int) -> list:
        fps = self.fps
        out = []
        for role in ("music", "voiceover", "sfx"):
            for i, it in enumerate(a.get(role) or []):
                asset = self.asset(it["asset"])
                if not (asset.get("probe") or {}).get("audio"):
                    raise StudioError(E_VALIDATION, f"audio.{role}[{i}]: {asset['path']} has no audio stream")
                media_d = asset["probe"]["duration"] or 0
                s_in = parse_time(it.get("in", 0))
                at = self.t(it.get("at", 0), f"audio.{role}[{i}].at")
                tl_in = T.sec_to_frames(at, fps)
                if "out" in it:
                    s_out = parse_time(it["out"])
                elif "duration" in it:
                    s_out = s_in + parse_time(it["duration"])
                else:
                    s_out = min(media_d, s_in + T.frames_to_sec(total - tl_in, fps)) if role == "music" else media_d
                s_out = min(s_out, media_d)
                frames = T.sec_to_frames(s_out - s_in, fps)
                tl_out = min(total, tl_in + frames)
                if tl_out <= tl_in:
                    self.warnings.append(f"audio.{role}[{i}] starts after the timeline ends; skipped")
                    continue
                s_out = s_in + T.frames_to_sec(tl_out - tl_in, fps)
                default_gain = self.cfg["audio"]["music_gain_db"] if role == "music" else 0.0
                out.append({"id": self.uid(it.get("id"), f"{role[:3]}_", asset["id"], at, i), "role": role,
                            "asset_id": asset["id"], "path": asset["path"], "src_in_us": T.us(s_in),
                            "src_out_us": T.us(s_out), "tl_in": tl_in, "tl_out": tl_out, "speed": 1.0,
                            "gain_db": float(it.get("gain_db", default_gain)),
                            "fade_in": float(it.get("fade_in", 0.6 if role == "music" else 0.01)),
                            "fade_out": float(it.get("fade_out", 1.5 if role == "music" else 0.05)),
                            "duck": bool(it.get("duck", role == "music")), "note": it.get("note")})
        return out

    def _audio_settings(self, a: dict) -> dict:
        d = self.cfg["audio"]
        loud = dict(d["loudness"])
        loud.update(a.get("loudness") or {})
        duck = dict(d["ducking"])
        if isinstance(a.get("ducking"), dict):
            duck.update(a["ducking"])
        return {"loudness": loud, "dialogue_cleanup": (a.get("dialogue") or {}).get("cleanup", d["dialogue_cleanup"]),
                "dialogue_gain_db": float((a.get("dialogue") or {}).get("gain_db", 0.0)),
                "ducking": duck, "silent": bool(a.get("silent", False))}

    def _compile_explainer(self, plan: dict, W: int, H: int) -> tuple[list, list]:
        """Explainer plans: V1 is one Remotion-rendered clip; picture timing comes from spoken words."""
        from .explainer.brand import load_brand
        from .explainer.compile import compile_explainer
        from .explainer.words import word_list
        if plan.get("video"):
            raise StudioError(E_VALIDATION, "a plan has either `explainer:` or `video:`, not both",
                              "faceless explainers draw every frame; put footage in a separate plan")
        ex = plan["explainer"]
        if not isinstance(ex.get("voice"), str):
            raise StudioError(E_VALIDATION, "explainer.voice is required (the voiceover asset)")
        va = self.asset(ex["voice"])
        vo_items = [it for it in (plan.get("audio") or {}).get("voiceover") or []
                    if self.asset(it["asset"])["id"] == va["id"]]
        if not vo_items:
            raise StudioError(E_VALIDATION, f"explainer.voice {ex['voice']!r} must also be listed in audio.voiceover",
                              "the voice drives both the picture timing and the mix")
        if len(vo_items) > 1:
            raise StudioError(E_VALIDATION, f"explainer.voice {ex['voice']!r} is listed {len(vo_items)} times in "
                              "audio.voiceover", "list the explainer voice once (one continuous take drives timing)")
        vo = vo_items[0]
        media_d = float(va["probe"]["duration"] or 0)
        s_in, at = parse_time(vo.get("in", 0)), parse_time(vo.get("at", 0))
        s_out = parse_time(vo["out"]) if "out" in vo else (s_in + parse_time(vo["duration"]) if "duration" in vo
                                                           else media_d)
        s_out = min(s_out, media_d)
        offset = at - s_in
        words = [w for w in word_list(self.ws, self.project, va["id"]) if s_in <= w.start < s_out]
        for w in words:  # source time -> timeline time (only words inside the used part of the take)
            w.start, w.end = round(w.start + offset, 3), round(min(w.end, s_out) + offset, 3)
        voice_frames = T.sec_to_frames(at + (s_out - s_in), self.fps)
        from .explainer.words import unapplied_corrections
        for u in unapplied_corrections(self.ws, self.project, va["id"]):
            self.warnings.append(f"caption correction not applied (word not found near {u['at']}s): "
                                 f"{u['old_norm']!r} -> {u['new']!r}; re-check with `rawcut words`")
        props = compile_explainer(ex, words, fps=self.fps, W=W, H=H, brand=load_brand(self.ws),
                                  voice_frames=voice_frames, project=self.project)
        self.provenance.append(f"explainer: {len(props['scenes'])} scenes timed to {len(words)} spoken words of "
                               f"{va['path']}")
        clip = {"id": "explainer", "type": "explainer", "tl_in": 0, "tl_out": props["durationInFrames"],
                "props": props, "note": ex.get("note")}
        self._explainer_audio = self._explainer_sound(props)
        return [clip], []

    def _explainer_sound(self, props: dict) -> dict:
        """Turn synthesized or licensed cues into ordinary plan audio items."""
        import zlib
        from .explainer.sound import sound_cues
        from .ingest import ingest
        from .sound.synth import ensure_sound
        from .sound.library import CUES, install
        licensed = (props.get("sound") or {}).get("library") == "licensed"
        cues = sound_cues(props, props.get("sound"))
        # sound never changes pixels: keep it out of the Remotion props so a sound tweak reuses the cached picture
        props.pop("sound", None)
        for sc in props["scenes"]:
            for el in sc["elements"]:
                el.pop("sfx", None)
        if not cues:
            return {}
        fps = float(self.fps)
        items: dict = {"sfx": [], "music": []}
        for c in cues:
            dur = round((c["outF"] - c["inF"]) / fps, 3)
            seed = 0 if c["kind"] == "ui" else zlib.crc32(c["id"].encode()) % 1000
            recording = CUES.get(c["name"]) if licensed else None
            path = install(self.ws, recording) if recording else ensure_sound(self.ws, c["name"], dur, seed)
            origin = f"licensed library {recording}" if recording else "synthesized"
            bed = c["kind"] == "bed"
            fade = {"ui": (0.003, 0.05), "ambience": (0.3, 0.4), "bed": (0.5, 0.5)}[c["kind"]]
            items["music" if bed else "sfx"].append(
                {"asset": self.ws.rel(path), "at": round(c["inF"] / fps, 4), "duration": dur, "gain_db": c["gain_db"],
                 "fade_in": fade[0], "fade_out": fade[1], "duck": bed, "id": f"snd_{c['id']}".replace(":", "_"),
                 "note": f"auto {c['kind']} sound '{c['name']}' ({origin})"})
        self.inv = ingest(self.ws, self.project)
        self.provenance.append(f"auto sound: {len(cues)} cues (ui/ambience/bed)")
        return items

    def _explainer_captions(self, props: dict) -> dict:
        """SRT/VTT sidecar cues from the same Roman words the picture shows (karaoke is drawn by Remotion)."""
        cues = [{"start_frame": c["inF"], "end_frame": c["outF"], "text": " ".join(w["text"] for w in c["words"]),
                 "lines": [" ".join(w["text"] for w in c["words"])],
                 "words": [{"w": w["text"], "s_frame": w["inF"], "e_frame": w["outF"], "p": 1.0} for w in c["words"]]}
                for c in props["captions"]]
        return {"language": "hi-Latn", "source": "transcript", "burn_in": False, "style": "karaoke", "props": {},
                "cues": cues, "warnings": [], "kind": "accessible"}

    def _compile_captions(self, cap: dict, tl: dict) -> dict:
        from .captions import build_cues, check_cues, parse_srt
        fps = self.fps
        orient = "vertical" if self.W / self.H < 0.7 else ("portrait" if self.W / self.H < 0.95 else
                                                            ("square" if self.W / self.H <= 1.05 else "landscape"))
        ccfg = self.cfg["captions"]
        max_chars = int(cap.get("max_chars", ccfg["max_chars_per_line"][orient]))
        source = cap.get("source", "transcript")
        lang = cap.get("language")
        cues = []
        if source == "file":
            p = self.ws.safe_path(cap["file"], must_exist=True)
            cues = parse_srt(p.read_text(encoding="utf-8"))
            self.provenance.append(f"captions from file {self.ws.rel(p)} ({len(cues)} cues)")
        elif source == "cues":
            cues = [{"start": parse_time(c["start"]), "end": parse_time(c["end"]), "text": c["text"]} for c in cap["cues"]]
        else:
            from .transcribe import load_transcript
            words = []
            langs = set()
            for a in tl["tracks"]["audio"]:
                if a["role"] not in ("dialogue", "voiceover"):
                    continue
                tr = load_transcript(self.ws, self.project, a["asset_id"])
                if not tr:
                    self.warnings.append(f"captions: no transcript for {a['path']} (run analyze --transcribe)")
                    continue
                langs.add(tr.get("language"))
                s0, s1 = T.from_us(a["src_in_us"]), T.from_us(a["src_out_us"])
                linked = next((v for v in tl["tracks"]["video"] if v["id"] == a.get("linked")), None)
                vis0 = T.frames_to_sec(linked["tl_in"] if linked else a["tl_in"], fps)
                vis1 = T.frames_to_sec(linked["tl_out"] if linked else a["tl_out"], fps)
                for seg in tr.get("segments", []):
                    for w in seg.get("words", []):
                        mid = (w["s"] + w["e"]) / 2
                        if not (s0 <= mid < s1):
                            continue
                        a0, a1 = T.frames_to_sec(a["tl_in"], fps), T.frames_to_sec(a["tl_out"], fps)
                        # clamp: a word straddling the in/out point must not map outside the clip
                        ts = min(a1, max(a0, a0 + (w["s"] - s0) / a["speed"]))
                        te = min(a1, max(a0, a0 + (w["e"] - s0) / a["speed"]))
                        tmid = (ts + te) / 2
                        if not (vis0 - 0.05 <= tmid < vis1 + 0.05):
                            continue
                        words.append(dict(w, s=round(ts, 3), e=round(te, 3)))
            words.sort(key=lambda w: w["s"])
            if lang and langs and lang not in langs:
                raise StudioError(E_VALIDATION, f"captions language {lang!r} requested but speech is {sorted(langs)}",
                                  "translation is not silent: write a translated SRT (e.g. 04_OUTPUT/<P>/Captions/"
                                  f"<P>_{lang}.srt), mark it as a translation, and set captions.source: file")
            lang = lang or (sorted(x for x in langs if x)[0] if langs else None)
            cues = build_cues(words, max_chars=max_chars, max_lines=ccfg["max_lines"], min_dur=ccfg["min_duration"],
                              max_dur=ccfg["max_duration"], pause_split=ccfg["pause_split"],
                              drop_fillers=bool(cap.get("drop_fillers", True)))
        total_s = T.frames_to_sec(tl["format"]["duration_frames"], fps)
        cues = [c for c in cues if c["start"] < total_s]
        for c in cues:
            c["end"] = min(c["end"], total_s)
        warns = check_cues(cues, ccfg["max_cps"])
        self.warnings += [f"captions: {w}" for w in warns]
        tl_cues = []
        for c in cues:
            tl_cues.append({"start_frame": T.sec_to_frames(c["start"], fps), "end_frame": T.sec_to_frames(c["end"], fps),
                            "text": c["text"], "lines": c.get("lines") or [c["text"]],
                            "words": [{"w": w["w"].strip(), "s_frame": T.sec_to_frames(w["s"], fps),
                                       "e_frame": T.sec_to_frames(w["e"], fps), "p": w.get("p", 1.0)}
                                      for w in c.get("words", [])]})
        for k in range(1, len(tl_cues)):  # frame rounding can create 1-frame overlaps
            if tl_cues[k]["start_frame"] < tl_cues[k - 1]["end_frame"]:
                tl_cues[k - 1]["end_frame"] = tl_cues[k]["start_frame"]
        tl_cues = [c for c in tl_cues if c["end_frame"] > c["start_frame"]]
        return {"language": lang, "source": source, "path": self.ws.rel(p) if source == "file" else None,
                "burn_in": bool(cap.get("burn_in", True)),
                "style": cap.get("style"), "props": {k: cap[k] for k in ("position", "word_highlight", "size",
                                                                          "highlight", "min_confidence") if k in cap},
                "cues": tl_cues, "warnings": warns,
                "kind": "accessible" if source == "transcript" else cap.get("kind", "provided")}
