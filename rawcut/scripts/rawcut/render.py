"""Timeline -> video renderer (FFmpeg backend + Python graphics pipe).

Stages (each cached by content hash, so revisions re-render only what changed):
  1. segments   one normalized intermediate per V1/V2 clip (geometry, speed, grade, punch-in)
  2. audio      mix (placement, cleanup, ducking) -> two-pass loudness normalization
  3. compose    join (concat/xfade) + overlays + graphics pipe (RGBA) + audio -> encode
  4. validate   probe + frame count + duration, then atomic move into place
"""
from __future__ import annotations

import math
import os
import shutil
import tempfile
import threading
import time
from fractions import Fraction
from pathlib import Path

from . import __version__, proc, tools
from . import timeline as T
from .audio import mix_timeline, normalize
from .color import grade_filters, normalize_filters
from .config import quality as quality_profile
from .errors import E_EXISTS, E_MISSING_MEDIA, E_RENDER, StudioError
from .jsonio import now_iso, read_json, sha256_obj, write_json
from .reframe import piecewise_expr

SEG_VERSION = 5


def even(x: float) -> int:
    return max(2, int(round(x / 2)) * 2)


def _venc(q: dict, fps: Fraction, alpha: bool = False) -> list[str]:
    if alpha:
        return ["-c:v", "prores_ks", "-profile:v", "4", "-pix_fmt", "yuva444p10le", "-vendor", "apl0"]
    seg = q["segment"]
    if seg["vcodec"] == "prores_ks":
        return ["-c:v", "prores_ks", "-profile:v", str(seg.get("prores_profile", 3)), "-pix_fmt", "yuv422p10le",
                "-vendor", "apl0"]
    g = int(round(float(fps)))
    return ["-c:v", "libx264", "-preset", seg["preset"], "-crf", str(seg["crf"]), "-pix_fmt", "yuv420p", "-g", str(g),
            "-bf", "2"]


def audio_encoder() -> list[str]:
    """AAC encoder choice. Tool workaround (verified 2026-12, ffmpeg 9.1): the native `aac` encoder
    produced +6.6 dBTP overshoots on a band-passed noise transient that was -2.95 dBFS in the source;
    AudioToolbox `aac_at` encoded the same input cleanly (-2.97 dBFS). Prefer aac_at when present.
    QC (T12/T13) still measures the delivered file, so a regression on any encoder is caught."""
    if tools.has_encoder("aac_at"):
        return ["-c:a", "aac_at", "-b:a", "320k"]
    return ["-c:a", "aac", "-b:a", "320k"]


COLOR_TAGS = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]
# frame-level tags: modern ffmpeg takes encoder color properties from frames (CLI tags alone left trc unset)
SETPARAMS = "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv"


class Renderer:
    def __init__(self, ws, project: str, tl: dict, *, quality: str = "premium", preview: bool = False, cfg: dict,
                 log=print):
        self.ws, self.project, self.tl, self.cfg, self.log = ws, project, tl, cfg, log
        self.quality_name = quality
        self.q = quality_profile(quality)
        self.preview = preview
        self.fps = T.fps_of(tl)
        s = float(self.q.get("preview_scale", 0.5)) if preview else 1.0
        self.scale = s
        self.W, self.H = even(tl["format"]["width"] * s), even(tl["format"]["height"] * s)
        self.flags = self.q.get("scale_flags", "lanczos")
        self.seg_dir = ws.cache_dir / "segments"
        self.seg_dir.mkdir(parents=True, exist_ok=True)
        self.tmp = Path(tempfile.mkdtemp(prefix="rawcut-"))  # ASCII-safe path for filter args
        self.report: dict = {"engine": __version__, "ffmpeg": tools.ffmpeg_version(), "quality": quality,
                             "preview": preview, "width": self.W, "height": self.H, "fps": tl["format"]["fps"],
                             "segments": [], "warnings": [], "timings": {}}
        self._assets = {a["id"]: a for a in (read_json(ws.project_state_dir(project) / "inventory.json", {}) or {}).get("assets", [])}

    # ------------------------------------------------------------------ helpers
    def src(self, clip: dict) -> Path:
        p = self.ws.abs(clip["path"])
        if not p.exists():
            raise StudioError(E_MISSING_MEDIA, f"source media missing: {clip['path']}", "restore it or edit the plan")
        return p

    def warn(self, msg: str) -> None:
        if msg not in self.report["warnings"]:
            self.report["warnings"].append(msg)

    # ------------------------------------------------------------------ geometry
    def geometry(self, clip: dict, W: int, H: int, speed: float = 1.0) -> list[str]:
        src = clip.get("source") or {}
        sw, sh = src.get("w") or W, src.get("h") or H
        fit = clip.get("fit", "fill")
        bgc = (self.tl["format"].get("background") or "#000000").lstrip("#")
        cm = clip.get("_in_matrix", "auto")
        sc = f"flags={self.flags}:in_color_matrix={cm}:out_color_matrix=bt709:out_range=tv"
        if clip.get("preserve_alpha"):
            bgc += "@0"
        if fit == "fit":
            s = min(W / sw, H / sh)
            return [f"scale={even(sw * s)}:{even(sh * s)}:{sc}", f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=0x{bgc}"]
        s = max(W / sw, H / sh)
        SW, SH = max(W, even(sw * s + 1)), max(H, even(sh * s + 1))
        if fit == "blur_fill":
            fs = min(W / sw, H / sh)
            fw, fh = even(sw * fs), even(sh * fs)
            br = max(8, int(min(W, H) / 22))
            return [f"split=2[bgsrc][fgsrc];[bgsrc]scale={SW}:{SH}:{sc},crop={W}:{H},boxblur=luma_radius={br}:luma_power=2:"
                    f"chroma_radius={br}:chroma_power=2,eq=brightness=-0.07:saturation=0.85[bgb];"
                    f"[fgsrc]scale={fw}:{fh}:{sc}[fgs];[bgb][fgs]overlay=(W-w)/2:(H-h)/2"]
        f = clip.get("focus")
        axis_guess = "x" if SW > W else "y"
        if isinstance(f, (int, float)):
            f = {"static": float(f)}
        elif isinstance(f, (list, tuple)) and len(f) == 2:
            f = {"static": float(f[0] if axis_guess == "x" else f[1])}
        elif not isinstance(f, dict):
            f = {}
        axis = f.get("axis") or axis_guess
        if f.get("keyframes"):
            kf = [[k[0] / speed, k[1]] for k in f["keyframes"]]
            fx = piecewise_expr(kf)
        else:
            fx = f"{float(f.get('static', 0.5)):.5f}"
        if axis == "x":
            x, y = f"max(0,min(iw-ow,({fx})*iw-ow/2))", "(ih-oh)/2"
        else:
            x, y = "(iw-ow)/2", f"max(0,min(ih-oh,({fx})*ih-oh/2))"
        return [f"scale={SW}:{SH}:{sc}", f"crop={W}:{H}:x='{x}':y='{y}'"]

    def punch(self, clip: dict, frames: int, W: int, H: int) -> list[str]:
        pi, pan = clip.get("punch_in"), clip.get("pan")
        if not pi and not pan:
            return []
        z0, z1 = (pi or {}).get("from", 1.0), (pi or {}).get("to", 1.0)
        c0 = (pan or {}).get("from", [0.5, 0.5])
        c1 = (pan or {}).get("to", c0)
        n1 = max(1, frames - 1)
        ease = (pi or {}).get("ease", "in_out_sine")
        p = f"min(1,in/{n1})"
        if ease in ("in_out_sine", "editorial"):
            p = f"(1-cos(PI*{p}))/2"
        elif ease in ("out_cubic", "out_expo"):
            p = f"(1-pow(1-{p},3))"
        z = f"({z0}+({z1 - z0})*{p})"
        cx = f"({c0[0]}+({c1[0] - c0[0]})*{p})"
        cy = f"({c0[1]}+({c1[1] - c0[1]})*{p})"
        hw, hh = f"(W/(2*{z}))", f"(H/(2*{z}))"
        X = f"max({hw},min(W-{hw},{cx}*W))"
        Y = f"max({hh},min(H-{hh},{cy}*H))"
        x0, x1 = f"({X}-{hw})", f"({X}+{hw})"
        y0, y1 = f"({Y}-{hh})", f"({Y}+{hh})"
        return [f"perspective=x0='{x0}':y0='{y0}':x1='{x1}':y1='{y0}':x2='{x0}':y2='{y1}':x3='{x1}':y3='{y1}':"
                f"interpolation=cubic:eval=frame"]

    def grade(self, clip: dict) -> list[str]:
        st = self.tl.get("style") or {}
        g = clip.get("grade")
        preset = st.get("grade")
        adjust = {}
        if isinstance(g, str):
            preset = g
        elif isinstance(g, dict):
            adjust = dict(g)
            if "preset" in adjust:
                preset = adjust.pop("preset")
        f, w = grade_filters(preset, adjust, exposure_offset=clip.get("_exposure_offset", 0.0))
        for x in w:
            self.warn(f"{clip['id']}: {x}")
        return f

    # ------------------------------------------------------------------ segments
    def _seg_key(self, clip: dict, W: int, H: int, frames: int, alpha: bool) -> str:
        asset_sha = (self._assets.get(clip.get("asset_id")) or {}).get("sha256")
        keep = {k: v for k, v in clip.items() if k not in ("note", "tl_in", "tl_out", "transition_in", "id", "layout_px")}
        if clip.get("type") == "explainer":
            from .explainer.remotion import custom_keys, lock_sha, write_custom_index
            write_custom_index(custom_keys(clip.get("props") or {}))   # index first, so the hash matches the render
            keep = dict(keep, _remotion_lock=lock_sha())
        return sha256_obj({"v": SEG_VERSION, "clip": keep, "W": W, "H": H, "frames": frames, "fps": str(self.fps),
                           "q": self.q["segment"], "flags": self.flags, "alpha": alpha, "sha": asset_sha,
                           "style_grade": (self.tl.get("style") or {}).get("grade"),
                           "bg": self.tl["format"].get("background")})[:24]

    def segment(self, clip: dict, W: int, H: int, frames: int, *, radius_px: int = 0) -> Path:
        alpha = radius_px > 0 or bool(clip.get("preserve_alpha"))
        key = self._seg_key(clip, W, H, frames, alpha)
        out = self.seg_dir / f"{key}.{'mov' if alpha or self.q['segment']['vcodec'] == 'prores_ks' else 'mp4'}"
        if out.exists() and out.stat().st_size > 0:
            self.report["segments"].append({"id": clip["id"], "cache_hit": True, "file": out.name})
            return out
        if clip["type"] == "explainer":
            return self._explainer_segment(clip, W, H, frames, out)
        t0 = time.monotonic()
        fps = self.fps
        dur = T.frames_to_sec(frames, fps)
        inputs: list[str] = []
        pre: list[str] = []
        speed = float(clip.get("speed", 1.0))
        if clip["type"] == "video":
            src = self.src(clip)
            s0, s1 = T.from_us(clip["src_in_us"]), T.from_us(clip["src_out_us"])
            inputs += ["-ss", f"{s0:.6f}", "-t", f"{(s1 - s0) + 1.0:.6f}", "-i", str(src)]
            pre.append("setpts=PTS-STARTPTS")
            nf, w, cm = normalize_filters(clip.get("source"), W, H)
            pre += nf
            for x in w:
                self.warn(f"{clip['id']}: {x}")
            clip = dict(clip, _in_matrix=cm)
            if clip.get("stabilize"):
                pre += self._stabilize(clip, src, s0, s1)
            ramp = clip.get("speed_ramp")
            if ramp:
                a, b = float(ramp.get("from", 1)), float(ramp.get("to", 1))
                D = s1 - s0
                if abs(b - a) < 1e-6:
                    pre.append(f"setpts=PTS/{a}")
                else:
                    pre.append(f"setpts='({D}/({b - a}))*log(({a}+({b - a})*T/{D})/{a})/TB'")
                speed = (a + b) / 2
            elif abs(speed - 1.0) > 1e-6:
                pre.append(f"setpts=PTS/{speed}")
            pre += [f"fps={fps.numerator}/{fps.denominator}", "tpad=stop_mode=clone:stop_duration=2"]
        elif clip["type"] in ("image", "color"):
            img = self._still(clip, W, H)
            inputs += ["-loop", "1", "-framerate", f"{fps.numerator}/{fps.denominator}", "-t", f"{dur + 1:.4f}",
                       "-i", str(img)]
            pre.append("setpts=PTS-STARTPTS")
            clip = dict(clip, source=clip.get("source") or {"w": W, "h": H}, _in_matrix="auto")
            if clip["type"] == "color":
                clip["source"] = {"w": W, "h": H}
        else:
            raise StudioError(E_RENDER, f"cannot render clip type {clip['type']}")
        geo = self.geometry(clip, W, H, speed if not clip.get("speed_ramp") else speed)
        post = self.grade(clip) + self.punch(clip, frames, W, H) + ["setsar=1"]
        chain = ",".join(pre + geo + post)
        if clip.get("preserve_alpha"):
            graph = f"[0:v]{chain},format=yuva444p,{SETPARAMS}[out]"
        elif alpha:
            mask = self._round_mask(W, H, radius_px)
            inputs += ["-loop", "1", "-i", str(mask)]
            graph = (f"[0:v]{chain},format=yuva444p,{SETPARAMS}[v];[1:v]format=gray,scale={W}:{H}[m];"
                     f"[v][m]alphamerge[out]")
        else:
            graph = f"[0:v]{chain},format=yuv420p,{SETPARAMS}[out]"
        tmp = out.with_name(f".{out.stem}.tmp{out.suffix}")
        cmd = [tools.ffmpeg_path(), "-hide_banner", "-v", "error", "-y", *inputs, "-filter_complex", graph,
               "-map", "[out]", "-an", "-frames:v", str(frames), *_venc(self.q, fps, alpha), *COLOR_TAGS,
               "-r", f"{fps.numerator}/{fps.denominator}", str(tmp)]
        proc.run(cmd, timeout=self.cfg["engine"]["render_timeout_s"])
        os.replace(tmp, out)
        self.report["segments"].append({"id": clip["id"], "cache_hit": False, "file": out.name,
                                        "seconds": round(time.monotonic() - t0, 2)})
        return out

    def _explainer_segment(self, clip: dict, W: int, H: int, frames: int, out: Path) -> Path:
        """Remotion draws the whole picture; ffmpeg normalizes it to the segment spec (codec, BT.709 tags)."""
        from .explainer.remotion import render_video
        t0 = time.monotonic()
        props = clip["props"]
        raw = self.tmp / f"explainer_{out.stem}.mp4"
        tmp = out.with_name(f".{out.stem}.tmp{out.suffix}")
        try:
            rr = render_video(props, raw, fps=self.fps, frames=props["durationInFrames"], width=props["width"],
                              height=props["height"], scale=self.scale,
                              concurrency=self.cfg.get("explainer", {}).get("concurrency"))
            fps = self.fps
            graph = f"[0:v]scale={W}:{H}:flags={self.flags},setsar=1,format=yuv420p,{SETPARAMS}[out]"
            proc.run([tools.ffmpeg_path(), "-hide_banner", "-v", "error", "-y", "-i", str(raw),
                      "-filter_complex", graph, "-map", "[out]", "-an", "-frames:v", str(frames),
                      *_venc(self.q, fps, False), *COLOR_TAGS, "-r", f"{fps.numerator}/{fps.denominator}", str(tmp)],
                     timeout=self.cfg["engine"]["render_timeout_s"])
            os.replace(tmp, out)
        finally:
            tmp.unlink(missing_ok=True)
            raw.unlink(missing_ok=True)
        self.report["segments"].append({"id": clip["id"], "cache_hit": False, "file": out.name,
                                        "seconds": round(time.monotonic() - t0, 2),
                                        "remotion": {"version": rr["remotion_version"], "seconds": rr["seconds"]}})
        return out

    def _stabilize(self, clip: dict, src: Path, s0: float, s1: float) -> list[str]:
        if not (tools.has_filter("vidstabdetect") and tools.has_filter("vidstabtransform")):
            self.warn(f"{clip['id']}: vid.stab unavailable; using basic deshake")
            return ["deshake"]
        trf = self.tmp / f"{clip['id']}.trf"
        proc.run([tools.ffmpeg_path(), "-hide_banner", "-v", "error", "-y", "-ss", f"{s0:.6f}", "-t",
                  f"{s1 - s0 + 1:.6f}", "-i", str(src), "-vf",
                  f"setpts=PTS-STARTPTS,vidstabdetect=shakiness=6:accuracy=12:result='{trf}'", "-f", "null", "-"],
                 timeout=3600)
        return [f"vidstabtransform=input='{trf}':smoothing=18:zoom=2:optzoom=0", "unsharp=5:5:0.3"]

    def _still(self, clip: dict, W: int, H: int) -> Path:
        if clip["type"] == "color":
            from .motion.backgrounds import make_background
            key = sha256_obj({"bg": clip["background"], "W": W, "H": H})[:20]
            p = self.seg_dir / f"bg_{key}.png"
            if not p.exists():
                make_background(W, H, clip["background"]).save(p)
            return p
        if clip.get("freeze_of"):
            key = sha256_obj({"a": clip["asset_id"], "t": clip["freeze_at_us"]})[:20]
            p = self.seg_dir / f"fr_{key}.png"
            if not p.exists():
                proc.run([tools.ffmpeg_path(), "-hide_banner", "-v", "error", "-y", "-ss",
                          f"{T.from_us(clip['freeze_at_us']):.6f}", "-i", str(self.src(clip)), "-frames:v", "1", str(p)])
            return p
        return self.src(clip)

    def _round_mask(self, W: int, H: int, r: int) -> Path:
        from PIL import Image, ImageDraw
        p = self.tmp / f"mask_{W}x{H}_{r}.png"
        if not p.exists():
            m = Image.new("L", (W, H), 0)
            ImageDraw.Draw(m).rounded_rectangle((0, 0, W - 1, H - 1), radius=r, fill=255)
            m.save(p)
        return p

    # ------------------------------------------------------------------ exposure matching
    def _exposure_offsets(self) -> dict:
        st = self.tl.get("style") or {}
        if not st.get("match_exposure"):
            return {}
        lum = {}
        for c in self.tl["tracks"]["video"]:
            if c["type"] != "video":
                continue
            an = read_json(self.ws.project_state_dir(self.project) / "analysis" / f"{c['asset_id']}.json")
            if not an or not an.get("samples"):
                continue
            s0, s1 = T.from_us(c["src_in_us"]), T.from_us(c["src_out_us"])
            vals = [s["luma"] for s in an["samples"] if s0 <= s["t"] <= s1] or [an["samples"][0]["luma"]]
            lum[c["id"]] = sum(vals) / len(vals)
        if len(lum) < 2:
            return {}
        med = sorted(lum.values())[len(lum) // 2]
        offs = {k: max(-0.06, min(0.06, (med - v) / 255 * 0.8)) for k, v in lum.items()}
        self.report["exposure_match"] = {"target_luma": round(med, 1), "offsets": {k: round(v, 4) for k, v in offs.items()}}
        return offs

    # ------------------------------------------------------------------ audio
    def audio_mix(self) -> tuple[Path, dict]:
        t0 = time.monotonic()
        clips = self.tl["tracks"].get("audio", [])
        shas = sorted({(self._assets.get(a["asset_id"]) or {}).get("sha256", a["path"]) for a in clips})
        key = sha256_obj({"clips": clips, "settings": self.tl.get("audio_settings"), "fmt": self.tl["format"],
                          "shas": shas, "v": 5})[:24]
        mixed = self.seg_dir / f"mix_{key}.wav"
        normed = self.seg_dir / f"mixn_{key}.wav"
        meta_p = self.seg_dir / f"mixn_{key}.json"
        if normed.exists() and meta_p.exists():
            meta = read_json(meta_p)
            meta["cache_hit"] = True
            return normed, meta
        info = mix_timeline(self.ws, self.tl, mixed, timeout=self.cfg["engine"]["render_timeout_s"])
        loud = (self.tl.get("audio_settings") or {}).get("loudness") or self.cfg["audio"]["loudness"]
        if info.get("silent"):
            shutil.copyfile(mixed, normed)
            meta = {"mix": info, "loudnorm": {"applied": False, "reason": "silent timeline"}}
        else:
            meta = {"mix": info, "loudnorm": normalize(mixed, normed, loud, int(self.tl["format"]["sample_rate"]))}
        meta["seconds"] = round(time.monotonic() - t0, 2)
        write_json(meta_p, meta)
        return normed, meta

    # ------------------------------------------------------------------ compose
    def render(self, out_path: Path, *, overwrite: bool = False, graphics: bool = True) -> dict:
        out_path = Path(out_path)
        if out_path.exists() and not overwrite:
            raise StudioError(E_EXISTS, f"output exists: {self.ws.rel(out_path)}", "versions are never overwritten")
        t_all = time.monotonic()
        tl, fps, W, H = self.tl, self.fps, self.W, self.H
        total = tl["format"]["duration_frames"]
        offs = self._exposure_offsets()
        # 1. segments
        t0 = time.monotonic()
        v1 = []
        for c in tl["tracks"]["video"]:
            c2 = dict(c, _exposure_offset=offs.get(c["id"], 0.0)) if c["id"] in offs else c
            v1.append((c, self.segment(c2, W, H, c["tl_out"] - c["tl_in"])))
        ovs = []
        for c in tl["tracks"].get("overlay", []):
            L = c["layout"]
            ow, oh = even(L["w"] * W), even(L["h"] * H)
            r = int(round(c.get("radius", 0.0) * min(W, H)))
            ovs.append((c, self.segment(c, ow, oh, c["tl_out"] - c["tl_in"], radius_px=r),
                        int(round(L["x"] * W)), int(round(L["y"] * H))))
        self.report["timings"]["segments"] = round(time.monotonic() - t0, 2)
        # 2. audio
        t0 = time.monotonic()
        mix, ameta = self.audio_mix()
        self.report["audio"] = ameta
        self.report["timings"]["audio"] = round(time.monotonic() - t0, 2)
        # 3. graphics engine
        eng = None
        if graphics:
            from .motion.engine import GraphicsEngine
            font_dirs = [self.ws.shared_misc_dir("Fonts"), self.ws.misc_dir(self.project)]
            eng = GraphicsEngine(tl, W=W, H=H, scale=self.scale, subpixel=bool(self.q.get("subpixel_text", True)),
                                 asset_resolver=lambda p: self.ws.safe_path(p, must_exist=True),
                                 font_dirs=font_dirs, typo_cfg=self.cfg.get("typography"))
            if not eng.has_content:
                eng = None
        # 4. compose graph
        inputs: list[str] = []
        parts: list[str] = []
        n = 0
        for c, seg in v1:
            inputs += ["-i", str(seg)]
            parts.append(f"[{n}:v]settb=AVTB,setpts=PTS-STARTPTS[s{n}]")
            n += 1
        cur = "s0"
        cur_len = v1[0][0]["tl_out"] - v1[0][0]["tl_in"]
        for i in range(1, len(v1)):
            c = v1[i][0]
            fr = c["tl_out"] - c["tl_in"]
            tr = c.get("transition_in")
            lab = f"j{i}"
            if tr:
                off = float(Fraction(cur_len - tr["frames"]) / fps)
                d = float(Fraction(tr["frames"]) / fps)
                parts.append(f"[{cur}][s{i}]xfade=transition={tr['xfade']}:duration={d:.6f}:offset={off:.6f}[{lab}]")
                cur_len += fr - tr["frames"]
            else:
                parts.append(f"[{cur}][s{i}]concat=n=2:v=1:a=0[{lab}]")
                cur_len += fr
            cur = lab
        if cur_len != total:
            raise StudioError(E_RENDER, f"internal: joined length {cur_len} != timeline {total}")
        for k, (c, seg, x, y) in enumerate(ovs):
            inputs += ["-i", str(seg)]
            s = float(Fraction(c["tl_in"]) / fps)
            e = float(Fraction(c["tl_out"]) / fps)
            op = float(c.get("opacity", 1.0))
            ofilt = f"[{n}:v]setpts=PTS-STARTPTS+{s:.6f}/TB"
            if op < 0.999:
                ofilt += f",format=yuva444p,colorchannelmixer=aa={op:.3f}"
            parts.append(f"{ofilt}[ov{k}]")
            parts.append(f"[{cur}][ov{k}]overlay=x={x}:y={y}:eof_action=pass:enable='between(t,{s:.6f},{e - 1e-4:.6f})'[o{k}]")
            cur = f"o{k}"
            n += 1
        gidx = None
        if eng:
            gidx = n
            inputs += ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-framerate",
                       f"{fps.numerator}/{fps.denominator}", "-i", "pipe:0"]
            parts.append(f"[{gidx}:v]scale=w={W}:h={H}:out_color_matrix=bt709:out_range=tv,format=yuva444p[gfx]")
            parts.append(f"[{cur}]format=yuv444p[b444]")
            parts.append("[b444][gfx]overlay=x=0:y=0:format=yuv444:alpha=straight:eof_action=pass[comp]")
            cur = "comp"
            n += 1
        aidx = n
        inputs += ["-i", str(mix)]
        parts.append(f"[{cur}]format=yuv420p,setsar=1,{SETPARAMS}[vout]")
        fq = self.q["final"]
        dur = float(Fraction(total) / fps)
        tmp_out = out_path.with_name(f".{out_path.stem}.rendering{out_path.suffix}")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        venc = ["-c:v", "libx264", "-preset", fq["preset"] if not self.preview else "veryfast",
                "-crf", str(fq["crf"] if not self.preview else max(fq["crf"], 21)), "-profile:v", "high",
                "-pix_fmt", "yuv420p", "-g", str(2 * round(float(fps))), "-bf", "2"]
        cmd = [tools.ffmpeg_path(), "-hide_banner", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(parts),
               "-map", "[vout]", "-map", f"{aidx}:a", *venc, *COLOR_TAGS, *audio_encoder(),
               "-ar", str(tl["format"]["sample_rate"]), "-movflags", "+faststart", "-frames:v", str(total),
               "-t", f"{dur:.6f}", str(tmp_out)]
        self.report["compose_cmd"] = " ".join(cmd)[:6000]
        t0 = time.monotonic()
        if eng:
            p = proc.popen_stdin(cmd, stderr_path=self.tmp / "compose.log")
            gstats = {}
            err: list = []

            def _feed():
                try:
                    gstats.update(eng.render_to(p.stdin.write, total))
                except BrokenPipeError:
                    err.append("ffmpeg closed the graphics pipe early")
                except Exception as e:  # surfaced after join
                    err.append(repr(e))
                finally:
                    try:
                        p.stdin.close()
                    except Exception:
                        pass

            th = threading.Thread(target=_feed, daemon=True)
            th.start()
            th.join()
            rc = p.wait(timeout=self.cfg["engine"]["render_timeout_s"])
            p._rawcut_stderr_fh.close()
            logtxt = (self.tmp / "compose.log").read_text(errors="replace")
            if rc != 0 or err:
                raise StudioError(E_RENDER, "compose failed", "see details", {"stderr_tail": logtxt.splitlines()[-20:],
                                                                               "graphics_errors": err})
            self.report["graphics"] = dict(eng.report(), **gstats)
        else:
            proc.run(cmd, timeout=self.cfg["engine"]["render_timeout_s"])
            self.report["graphics"] = None
        self.report["timings"]["compose"] = round(time.monotonic() - t0, 2)
        # 5. validate + atomic move
        from .probe import probe
        pr = probe(tmp_out)
        v = pr.get("video") or {}
        problems = []
        if (v.get("width"), v.get("height")) != (W, H):
            problems.append(f"size {v.get('width')}x{v.get('height')} != {W}x{H}")
        if pr.get("duration") is None or abs(pr["duration"] - dur) > 2.5 / float(fps):
            problems.append(f"duration {pr.get('duration')} != {dur:.3f}")
        if not pr.get("audio"):
            problems.append("no audio stream")
        else:
            ra = proc.run([tools.ffprobe_path(), "-v", "error", "-select_streams", "a:0", "-show_entries",
                           "stream=duration", "-of", "csv=p=0", str(tmp_out)], timeout=60, check=False)
            try:
                if abs(float(ra.out.strip()) - dur) > 0.05:
                    problems.append(f"audio stream {ra.out.strip()}s != video {dur:.3f}s")
            except ValueError:
                problems.append("audio stream duration unreadable")
        if problems:
            raise StudioError(E_RENDER, "rendered file failed validation", details={"problems": problems})
        if out_path.exists() and overwrite:
            out_path.unlink()
        os.replace(tmp_out, out_path)
        self.report["output"] = str(out_path)
        self.report["probe"] = pr
        self.report["timings"]["total"] = round(time.monotonic() - t_all, 2)
        self.report["rendered_at"] = now_iso()
        shutil.rmtree(self.tmp, ignore_errors=True)
        return self.report


def render_graphics_layer(ws, project: str, tl: dict, out_path: Path, cfg: dict) -> dict:
    """Export the graphics/captions layer alone as ProRes 4444 with alpha (for NLE handoff)."""
    from .motion.engine import GraphicsEngine
    fps = T.fps_of(tl)
    W, H = tl["format"]["width"], tl["format"]["height"]
    eng = GraphicsEngine(tl, W=W, H=H, asset_resolver=lambda p: ws.safe_path(p, must_exist=True),
                         font_dirs=[ws.shared_misc_dir("Fonts")], typo_cfg=cfg.get("typography"))
    total = tl["format"]["duration_frames"]
    tmp = Path(tempfile.mkdtemp(prefix="rawcut-g-"))
    cmd = [tools.ffmpeg_path(), "-hide_banner", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s",
           f"{W}x{H}", "-framerate", f"{fps.numerator}/{fps.denominator}", "-i", "pipe:0", "-c:v", "prores_ks",
           "-profile:v", "4", "-pix_fmt", "yuva444p10le", "-vendor", "apl0", "-frames:v", str(total), str(out_path)]
    p = proc.popen_stdin(cmd, stderr_path=tmp / "g.log")
    try:
        eng.render_to(p.stdin.write, total)
    finally:
        p.stdin.close()
    rc = p.wait()
    p._rawcut_stderr_fh.close()
    if rc != 0:
        raise StudioError(E_RENDER, "graphics layer export failed", details={"log": (tmp / "g.log").read_text()[-2000:]})
    shutil.rmtree(tmp, ignore_errors=True)
    return {"path": str(out_path), "frames": total, "codec": "prores_4444_alpha"}
