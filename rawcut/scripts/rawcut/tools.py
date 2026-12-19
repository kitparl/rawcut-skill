"""Tool discovery and the capability registry.

Nothing here assumes a tool exists: each adapter is probed and recorded with
availability, version, features, locality and whether it was exercised by tests.
"""
from __future__ import annotations

import importlib
import os
import platform
import re
import shutil
from functools import lru_cache
from pathlib import Path

from . import proc
from .errors import E_TOOL_MISSING, StudioError

FFMPEG_CANDIDATES = [
    "/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg",  # Homebrew keg-only full build (Apple Silicon)
    "/usr/local/opt/ffmpeg-full/bin/ffmpeg",     # Homebrew keg-only full build (Intel)
]


@lru_cache(maxsize=1)
def ffmpeg_path() -> str:
    env = os.environ.get("RAWCUT_FFMPEG")
    if env and Path(env).is_file():
        return env
    for c in FFMPEG_CANDIDATES:
        if Path(c).is_file():
            return c
    w = shutil.which("ffmpeg")
    if w:
        return w
    raise StudioError(E_TOOL_MISSING, "ffmpeg not found",
                      "install it: `brew install ffmpeg-full` (macOS) or your distro's ffmpeg; "
                      "or set RAWCUT_FFMPEG=/path/to/ffmpeg")


@lru_cache(maxsize=1)
def ffprobe_path() -> str:
    ff = Path(ffmpeg_path())
    sib = ff.with_name("ffprobe")
    if sib.is_file():
        return str(sib)
    w = shutil.which("ffprobe")
    if w:
        return w
    raise StudioError(E_TOOL_MISSING, "ffprobe not found", "install ffmpeg (ffprobe ships with it)")


def ffmpeg_available() -> bool:
    try:
        ffmpeg_path()
        ffprobe_path()
        return True
    except StudioError:
        return False


@lru_cache(maxsize=1)
def ffmpeg_version() -> str:
    r = proc.run([ffmpeg_path(), "-hide_banner", "-version"], timeout=30)
    m = re.search(r"ffmpeg version (\S+)", r.out)
    return m.group(1) if m else "unknown"


@lru_cache(maxsize=1)
def ffmpeg_filters() -> frozenset:
    r = proc.run([ffmpeg_path(), "-hide_banner", "-filters"], timeout=30)
    names = set()
    for line in r.out.splitlines():
        parts = line.split()
        if len(parts) >= 3 and re.fullmatch(r"[TSCA.|]{2,4}", parts[0]):
            names.add(parts[1])
    return frozenset(names)


@lru_cache(maxsize=1)
def ffmpeg_encoders() -> frozenset:
    r = proc.run([ffmpeg_path(), "-hide_banner", "-encoders"], timeout=30)
    names = set()
    for line in r.out.splitlines():
        parts = line.split()
        if len(parts) >= 2 and re.fullmatch(r"[VAS][A-Z.]{5}", parts[0]):
            names.add(parts[1])
    return frozenset(names)


def has_filter(name: str) -> bool:
    try:
        return name in ffmpeg_filters()
    except StudioError:
        return False


def has_encoder(name: str) -> bool:
    try:
        return name in ffmpeg_encoders()
    except StudioError:
        return False


_DISTS = {"PIL": ["pillow"], "numpy": ["numpy"], "fontTools": ["fonttools"], "yaml": ["PyYAML", "pyyaml"],
          "jsonschema": ["jsonschema"], "cv2": ["opencv-python-headless", "opencv-python", "opencv-contrib-python"],
          "faster_whisper": ["faster-whisper"], "opentimelineio": ["opentimelineio"]}


def _module_version(mod: str) -> str | None:
    """Version from package metadata WITHOUT importing (cv2 and PyAV both bundle libavdevice;
    importing both in one process triggers duplicate-ObjC-class warnings on macOS)."""
    import importlib.metadata as md
    import importlib.util
    if importlib.util.find_spec(mod) is None:
        return None
    for dist in _DISTS.get(mod, [mod]):
        try:
            return md.version(dist)
        except md.PackageNotFoundError:
            continue
    return "installed"


def raqm_available() -> bool:
    try:
        from PIL import features
        return bool(features.check("raqm"))
    except Exception:
        return False


def macos_say_voices() -> list[str]:
    if platform.system() != "Darwin" or not shutil.which("say"):
        return []
    try:
        r = proc.run(["say", "-v", "?"], timeout=20)
    except StudioError:
        return []
    out = []
    for line in r.out.splitlines():
        m = re.match(r"^(.+?)\s{2,}([a-z]{2}_[A-Z]{2})", line)
        if m:
            out.append(f"{m.group(1).strip()} ({m.group(2)})")
    return out


def capability_report(tested: dict | None = None) -> dict:
    """Probe every adapter. `tested` maps adapter id -> evidence string from test runs."""
    tested = tested or {}
    caps: dict[str, dict] = {}

    def add(cid, layer, available, version=None, features=None, local=True, limitations=None, use=None):
        caps[cid] = {
            "layer": layer,
            "available": bool(available),
            "version": version,
            "features": features or [],
            "local": local,
            "limitations": limitations or [],
            "use": use or "",
            "tested": tested.get(cid),
        }

    from .dashboard.common import DIST
    add("dashboard", "review", all((DIST / f).is_file() for f in ("index.html", "style.css", "app.js"))
        and os.access(DIST.parents[1] / "bin/preview", os.X_OK), use="Rawcut Studio · preview [PROJECT]")
    # Core media
    ff_ok = ffmpeg_available()
    if ff_ok:
        filt = ffmpeg_filters()
        enc = ffmpeg_encoders()
        want_f = ["xfade", "perspective", "zscale", "tonemap", "vidstabdetect", "vidstabtransform", "deshake",
                  "rubberband", "loudnorm", "ebur128", "sidechaincompress", "afftdn", "deesser", "blackdetect",
                  "freezedetect", "silencedetect", "scdet", "lut3d", "colorbalance", "curves", "whisper", "libplacebo"]
        want_e = ["libx264", "libx265", "prores_ks", "h264_videotoolbox", "hevc_videotoolbox", "aac", "libsvtav1"]
        add("ffmpeg", "core_media", True, ffmpeg_version(),
            [f"filter:{f}" for f in want_f if f in filt] + [f"encoder:{e}" for e in want_e if e in enc],
            limitations=[f"missing filter:{f}" for f in want_f if f not in filt],
            use="probe, cut, encode, filters, mixing, compositing")
        add("ffprobe", "core_media", True, ffmpeg_version(), use="metadata probing")
    else:
        add("ffmpeg", "core_media", False, limitations=["REQUIRED: install ffmpeg"], use="everything")

    # Python stack
    add("pillow", "motion_graphics", _module_version("PIL") is not None, _module_version("PIL"),
        ["raqm_text_shaping"] if raqm_available() else [],
        limitations=[] if raqm_available() else
        ["raqm unavailable: Devanagari/Arabic shaping disabled (install fribidi; set DYLD_FALLBACK_LIBRARY_PATH)"],
        use="typography + motion graphics frame renderer")
    add("numpy", "analysis", _module_version("numpy") is not None, _module_version("numpy"),
        use="frame metrics, beat detection, palettes")
    add("fonttools", "typography", _module_version("fontTools") is not None, _module_version("fontTools"),
        use="glyph coverage verification (no tofu)")
    add("pyyaml", "storage", _module_version("yaml") is not None, _module_version("yaml"), use="plans, configs")
    add("jsonschema", "storage", _module_version("jsonschema") is not None, _module_version("jsonschema"),
        use="schema validation")
    add("opencv", "computer_vision", _module_version("cv2") is not None, _module_version("cv2"),
        ["haar_face_detection", "template_tracking"] if _module_version("cv2") else [],
        use="face-aware reframing and object tracking")
    fw = _module_version("faster_whisper")
    add("faster_whisper", "transcription", fw is not None, fw, ["word_timestamps", "language_detect", "vad"],
        limitations=["models download from Hugging Face on first use (~75MB tiny .. 1.5GB large)",
                     "Hindi accuracy needs model >= small"], use="timestamped transcripts, captions")
    add("opentimelineio", "nle_interop", _module_version("opentimelineio") is not None,
        _module_version("opentimelineio"), ["otio_json"],
        limitations=["NLE import not verified in this environment (no NLE installed)"],
        use="editable timeline handoff (.otio)")
    add("edl_cmx3600", "nle_interop", True, "builtin", ["V1+A1 cuts and dissolves"],
        limitations=["no graphics/effects/multi-track; import unverified"], use="EDL handoff")

    # Optional / external adapters
    from .explainer.remotion import remotion_available, remotion_version
    _rv = remotion_available()
    add("remotion", "motion_graphics", _rv, remotion_version() if _rv else None, ["explainer"],
        limitations=["license: free for individuals / orgs <= 3 people; larger orgs need a company license"]
        + ([] if _rv else ["not installed: run setup.sh --remotion"]),
        use="faceless explainer engine (UI mocks, diagrams, karaoke captions)")
    from .voice.noise import deepfilter_path
    _df = deepfilter_path()
    add("deepfilternet", "audio", _df is not None, "0.5.6" if _df else None, ["ai_speech_denoise"],
        limitations=["MIT OR Apache-2.0; local only"] + ([] if _df else ["not installed: run setup.sh --denoise"]),
        use="AI noise removal for recorded voiceovers (auto when noisy)")
    key_present = bool(os.environ.get("PIXABAY_API_KEY", "").strip())
    add("pixabay", "stock", key_present, features=["video", "image", "contact_sheet"], local=False,
        limitations=([] if key_present else ["set PIXABAY_API_KEY"]) +
                    ([] if tested.get("pixabay") else ["live API untested"]),
        use="Pixabay stock search and local downloads")
    caps["pixabay"].update(key_present=key_present, live_api_tested=bool(tested.get("pixabay")))
    add("blender", "3d_vfx", shutil.which("blender") is not None, None,
        limitations=["not installed" if not shutil.which("blender") else "adapter not exercised"],
        use="3D titles / particles (optional)")
    add("davinci_resolve_api", "nle_interop", False, None,
        limitations=["Resolve scripting needs Resolve Studio running; not detected. Use .otio import instead."])
    voices = macos_say_voices()
    add("macos_say_tts", "generation", bool(voices), None,
        [v for v in voices if any(k in v for k in ("en_US", "en_IN", "hi_IN"))][:12],
        limitations=["robotic quality: placeholder narration only; always disclosed as synthetic"],
        use="local placeholder voiceover / test speech")
    from .config import skill_path
    from .stock.local import MODEL, FILES
    add("clip", "stock", bool(_module_version("onnxruntime") and _module_version("tokenizers")
                              and all((MODEL / name).is_file() for name in FILES)),
        use="local visual search (setup.sh --vision)")
    add("pphumanseg", "computer_vision", bool(_module_version("cv2") and skill_path("vendor", "human.onnx").is_file()),
        use="speaker cutout and behind-text (setup.sh --vision)")
    from . import capture, local_image, upscale
    from .voice import synth
    add("kokoro", "generation", synth.available(), "1.0" if synth.available() else None, ["hi", "en"],
        limitations=["synthetic: always disclosed"] + ([] if synth.available() else ["not installed: run setup.sh --voice"]),
        use="natural local narration and dubbing")
    add("local_images", "generation", local_image.available(), None,
        limitations=[] if local_image.available() else ["not installed: run setup.sh --images (Apple Silicon)"],
        use="free local text-to-image (FLUX.2 klein 4B)")
    add("upscaler", "computer_vision", upscale.model_path().is_file() and bool(_module_version("onnxruntime")), None,
        limitations=[] if upscale.model_path().is_file() else ["not installed: run setup.sh --upscale"],
        use="AI upscaling of stills and short clips")
    add("page_capture", "capture", capture.available(), None,
        limitations=[] if capture.available() else ["needs setup.sh --remotion"], use="product-demo recordings of web pages")
    for name, group, key, use in (
        ("pexels", "stock", "PEXELS_API_KEY", "Pexels photos and videos"),
        ("youtube", "analytics", "YOUTUBE_API_KEY", "YouTube video statistics"),
        ("instagram", "analytics", "INSTAGRAM_ACCESS_TOKEN", "Instagram media insights"),
        ("cloud_generation", "generation", "FAL_KEY", "fal image generation, gated by project budget and --execute"),
    ):
        ready = bool(os.environ.get(key, "").strip())
        add(name, group, ready, local=False, use=use, limitations=[] if ready else [f"set {key}"])
    return {
        "platform": {
            "system": platform.system(), "release": platform.release(), "machine": platform.machine(),
            "python": platform.python_version(), "cpu_count": os.cpu_count(),
            "hw_accel": "videotoolbox" if has_encoder("h264_videotoolbox") else "none",
        },
        "capabilities": caps,
    }
