"""ffprobe wrapper producing normalized, honest media metadata."""
from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path

from . import proc, tools
from .errors import E_MEDIA_DECODE, StudioError

VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".mts", ".m2ts", ".mxf", ".3gp", ".mpg", ".mpeg",
             ".wmv", ".flv", ".ts"}
AUDIO_EXT = {".wav", ".mp3", ".aac", ".m4a", ".flac", ".ogg", ".opus", ".aiff", ".aif", ".wma", ".caf"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".tif", ".tiff", ".bmp", ".gif", ".avif"}
FONT_EXT = {".ttf", ".otf", ".ttc", ".woff", ".woff2"}
CAPTION_EXT = {".srt", ".vtt", ".ass", ".ssa"}
DOC_EXT = {".md", ".txt", ".pdf", ".docx", ".json", ".yaml", ".yml", ".rtf"}
GRAPHIC_EXT = {".svg", ".psd", ".ai", ".eps"}
LUT_EXT = {".cube", ".3dl"}


def classify_ext(path: Path) -> str:
    e = Path(path).suffix.lower()
    for kind, exts in (("video", VIDEO_EXT), ("audio", AUDIO_EXT), ("image", IMAGE_EXT), ("font", FONT_EXT),
                       ("caption", CAPTION_EXT), ("document", DOC_EXT), ("graphic", GRAPHIC_EXT), ("lut", LUT_EXT)):
        if e in exts:
            return kind
    return "other"


def _frac(s: str | None) -> Fraction | None:
    if not s or s in ("0/0", "N/A"):
        return None
    try:
        f = Fraction(s)
        return f if f > 0 else None
    except (ValueError, ZeroDivisionError):
        return None


def _bit_depth(stream: dict) -> int | None:
    pf = stream.get("pix_fmt") or ""
    for d in (16, 14, 12, 10):
        if f"p{d}" in pf or f"{d}le" in pf or f"{d}be" in pf:
            return d
    if stream.get("bits_per_raw_sample", "").isdigit():
        return int(stream["bits_per_raw_sample"])
    return 8 if pf else None


def _rotation(stream: dict) -> int:
    for sd in stream.get("side_data_list") or []:
        if "rotation" in sd:
            try:
                return int(round(float(sd["rotation"])))
            except (TypeError, ValueError):
                pass
    rot = (stream.get("tags") or {}).get("rotate")
    try:
        return int(rot) if rot is not None else 0
    except ValueError:
        return 0


FORMATS = ("mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpegts,mxf,mpeg,asf,flv,wav,mp3,aac,flac,"
           "ogg,aiff,caf,image2,jpeg_pipe,png_pipe,webp_pipe,tiff_pipe,bmp_pipe,gif,heif,heic,avif")


def probe(path: Path, timeout: float = 120, *, restricted=False) -> dict:
    """Return normalized metadata. Raises StudioError(E_MEDIA_DECODE) if unreadable."""
    path = Path(path)
    r = proc.run([tools.ffprobe_path(), "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
                  *(["-protocol_whitelist", "file", "-format_whitelist", FORMATS] if restricted else []),
                  str(path)], timeout=timeout, check=False)
    if r.returncode != 0:
        raise StudioError(E_MEDIA_DECODE, f"cannot read media: {path.name}", "file may be corrupt or unsupported",
                          {"stderr": r.err.strip()[-800:]})
    try:
        data = json.loads(r.out)
    except json.JSONDecodeError as e:
        raise StudioError(E_MEDIA_DECODE, f"ffprobe returned invalid JSON for {path.name}") from e
    fmt = data.get("format") or {}
    streams = data.get("streams") or []
    kind = classify_ext(path)
    vstreams = [s for s in streams if s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic")]
    astreams = [s for s in streams if s.get("codec_type") == "audio"]
    out: dict = {
        "kind": kind,
        "container": fmt.get("format_name"),
        "duration": None,
        "size_bytes": int(fmt["size"]) if str(fmt.get("size", "")).isdigit() else path.stat().st_size,
        "bit_rate": int(fmt["bit_rate"]) if str(fmt.get("bit_rate", "")).isdigit() else None,
        "warnings": [l for l in r.err.strip().splitlines() if l][:10],
        "video": None,
        "audio": None,
    }
    try:
        out["duration"] = float(fmt["duration"]) if fmt.get("duration") not in (None, "N/A") else None
    except ValueError:
        out["duration"] = None
    if vstreams:
        s = vstreams[0]
        w, h = int(s.get("width") or 0), int(s.get("height") or 0)
        rot = _rotation(s)
        dw, dh = (h, w) if abs(rot) % 180 == 90 else (w, h)
        r_fr, avg_fr = _frac(s.get("r_frame_rate")), _frac(s.get("avg_frame_rate"))
        fps = avg_fr or r_fr
        vfr = bool(r_fr and avg_fr and abs(float(r_fr) - float(avg_fr)) / float(r_fr) > 0.01)
        sar = s.get("sample_aspect_ratio") or "1:1"
        transfer = s.get("color_transfer")
        out["video"] = {
            "codec": s.get("codec_name"),
            "profile": s.get("profile"),
            "width": w, "height": h, "rotation": rot,
            "display_width": dw, "display_height": dh,
            "sar": sar,
            "fps": f"{fps.numerator}/{fps.denominator}" if fps else None,
            "fps_float": round(float(fps), 4) if fps else None,
            "r_frame_rate": s.get("r_frame_rate"), "avg_frame_rate": s.get("avg_frame_rate"),
            "vfr_suspected": vfr,
            "pix_fmt": s.get("pix_fmt"),
            "bit_depth": _bit_depth(s),
            "color_space": s.get("color_space"), "color_transfer": transfer,
            "color_primaries": s.get("color_primaries"), "color_range": s.get("color_range"),
            "hdr": transfer in ("smpte2084", "arib-std-b67"),
            "hdr_format": {"smpte2084": "PQ", "arib-std-b67": "HLG"}.get(transfer or ""),
            "nb_frames": int(s["nb_frames"]) if str(s.get("nb_frames", "")).isdigit() else None,
            "start_time": float(s["start_time"]) if s.get("start_time") not in (None, "N/A") else 0.0,
            "time_base": s.get("time_base"),
        }
        if out["duration"] is None and s.get("duration") not in (None, "N/A"):
            out["duration"] = float(s["duration"])
        if kind == "other":
            out["kind"] = "video"
    if astreams:
        a = astreams[0]
        out["audio"] = {
            "codec": a.get("codec_name"),
            "channels": a.get("channels"),
            "channel_layout": a.get("channel_layout"),
            "sample_rate": int(a["sample_rate"]) if str(a.get("sample_rate", "")).isdigit() else None,
            "streams": len(astreams),
        }
        if out["duration"] is None and a.get("duration") not in (None, "N/A"):
            out["duration"] = float(a["duration"])
        if kind == "other":
            out["kind"] = "audio"
    if out["kind"] == "video" and not vstreams:
        raise StudioError(E_MEDIA_DECODE, f"no video stream in {path.name}")
    if out["kind"] == "audio" and not astreams:
        raise StudioError(E_MEDIA_DECODE, f"no audio stream in {path.name}")
    if out["kind"] == "image":
        out["duration"] = None
    return out


def verify_decodable(path: Path, seconds: float | None = None, timeout: float = 600) -> list[str]:
    """Fully decode (or decode the first `seconds`) and return decoder errors (empty = clean)."""
    cmd = [tools.ffmpeg_path(), "-hide_banner", "-v", "error", "-xerror"]
    cmd += ["-i", str(path)]
    if seconds:
        cmd += ["-t", f"{seconds:.3f}"]
    cmd += ["-f", "null", "-"]
    r = proc.run(cmd, timeout=timeout, check=False)
    errs = [l for l in r.err.strip().splitlines() if l]
    if r.returncode != 0 and not errs:
        errs = [f"decoder exited with {r.returncode}"]
    return errs
