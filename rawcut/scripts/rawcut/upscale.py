"""AI upscaling for stills and short clips (Real-ESRGAN general x4v3, BSD-3). Local and non-destructive."""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from . import licenses
from .config import skill_path
from .errors import E_EXISTS, E_RENDER, E_TOOL_MISSING, E_VALIDATION, StudioError
from .ingest import find_asset, ingest
from .jsonio import sha256_obj, write_json
from .probe import probe
from .tools import ffmpeg_path

TILE, PAD = 256, 12
MAX_EDGE = 3840
MODEL = "Real-ESRGAN general x4v3"


def model_path() -> Path:
    return skill_path("vendor", "upscale", "realesr-general-x4v3.onnx")


class Upscaler:
    def __init__(self):
        if not model_path().is_file():
            raise StudioError(E_TOOL_MISSING, "upscaler is not installed", "run setup.sh --upscale")
        import onnxruntime as ort
        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        # A fixed tile size lets Core ML compile the whole network (measured 25x faster than the CPU on an M1 Pro).
        for name, size in (("channels", 3), ("height", TILE), ("width", TILE)):
            opts.add_free_dimension_override_by_name(name, size)
        providers = ["CPUExecutionProvider"]
        if "CoreMLExecutionProvider" in ort.get_available_providers():
            providers.insert(0, ("CoreMLExecutionProvider", {"ModelFormat": "MLProgram", "MLComputeUnits": "ALL"}))
        self.net = ort.InferenceSession(str(model_path()), opts, providers=providers)
        self.name = self.net.get_inputs()[0].name

    def __call__(self, rgb: np.ndarray, size: tuple[int, int]) -> np.ndarray:
        """HxWx3 uint8 -> `size` (width, height). Tiles overlap so no seams show."""
        h, w = rgb.shape[:2]
        step = TILE - 2 * PAD
        x = np.pad(rgb, ((PAD, PAD + step), (PAD, PAD + step), (0, 0)), mode="symmetric" if min(h, w) > step + PAD else "edge")
        out = np.empty((h * 4, w * 4, 3), np.uint8)
        for top in range(0, h, step):
            for left in range(0, w, step):
                tile = x[top:top + TILE, left:left + TILE].astype(np.float32).transpose(2, 0, 1)[None] / 255
                y = self.net.run(None, {self.name: tile})[0][0]
                bh, bw = min(step, h - top), min(step, w - left)
                y = y[:, PAD * 4:(PAD + bh) * 4, PAD * 4:(PAD + bw) * 4]
                out[top * 4:(top + bh) * 4, left * 4:(left + bw) * 4] = \
                    np.rint(np.clip(y, 0, 1) * 255).astype(np.uint8).transpose(1, 2, 0)
        if size != (w * 4, h * 4):
            out = np.asarray(Image.fromarray(out).resize(size, Image.Resampling.LANCZOS))
        return out


def _video(source: Path, out: Path, w: int, h: int, size: tuple[int, int], fps: str, start: float, length: float,
           net: Upscaler, temp: Path) -> int:
    ff = [ffmpeg_path(), "-v", "error", "-nostdin"]
    cut = ["-ss", f"{start:.6f}", "-t", f"{length:.6f}"]
    decoder = [*ff, *cut, "-i", str(source), "-vf", f"fps={fps}", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
    encoder = [*ff, "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}", "-framerate", fps, "-i", "-",
               *cut, "-i", str(source), "-map", "0:v", "-map", "1:a?", "-vf", "scale=out_color_matrix=bt709:out_range=tv",
               "-c:v", "libx264", "-crf", "15", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709",
               "-color_trc", "bt709", "-c:a", "aac", "-b:a", "256k", str(out)]
    log, count = temp / "upscale.log", 0
    with log.open("wb") as err, subprocess.Popen(decoder, stdout=subprocess.PIPE, stderr=err) as reader, \
            subprocess.Popen(encoder, stdin=subprocess.PIPE, stderr=err) as writer:
        try:
            while buf := reader.stdout.read(w * h * 3):
                if len(buf) != w * h * 3:
                    raise StudioError(E_RENDER, "incomplete frame while upscaling")
                writer.stdin.write(net(np.frombuffer(buf, np.uint8).reshape(h, w, 3), size).tobytes())
                count += 1
            writer.stdin.close()
            if reader.wait(timeout=60) or writer.wait(timeout=300) or not count:
                raise StudioError(E_RENDER, "upscale encode failed", log.read_text()[-500:])
        except (BrokenPipeError, subprocess.TimeoutExpired):
            raise StudioError(E_RENDER, "upscale pipeline stopped", log.read_text()[-500:]) from None
        finally:
            for child in (writer, reader):
                if child.poll() is None:
                    child.kill()
    return count


def make(ws, project: str, asset: str, *, scale: int = 2, start: float = 0.0, end: float | None = None,
         max_seconds: float = 30.0) -> dict:
    if scale not in (2, 4):
        raise StudioError(E_VALIDATION, "--scale is 2 or 4")
    item = find_asset(ws, project, ingest(ws, project), asset)
    v = (item.get("probe") or {}).get("video")
    if not v or item["kind"] not in ("image", "video") or item["role"].startswith("reference"):
        raise StudioError(E_VALIDATION, "choose a project image or video")
    w, h = v["display_width"], v["display_height"]
    size = (w * scale, h * scale)
    if max(size) > MAX_EDGE:
        raise StudioError(E_VALIDATION, f"{size[0]}x{size[1]} is larger than {MAX_EDGE} pixels",
                          "this source is already large enough for a 4K delivery" if scale == 2 else "use --scale 2")
    video = item["kind"] == "video"
    length = 0.0
    if video:
        if not v["fps"] or v["hdr"]:
            raise StudioError(E_VALIDATION, "upscaling needs an SDR video with a known frame rate")
        total = float(item["probe"]["duration"])
        end = total if end is None else min(end, total)
        length = end - start
        if not 0 <= start < end:
            raise StudioError(E_VALIDATION, "--in must come before --out, inside the clip")
        if length > max_seconds:
            raise StudioError(E_VALIDATION, f"{length:.1f} seconds is over the {max_seconds:g} second limit",
                              "select the part you use with --in and --out, or raise --max-seconds and expect a long run")
    spec = {"source_asset": item["path"], "sha256": item["sha256"], "scale": scale, "model": MODEL,
            **({"in": start, "out": end} if video else {})}
    folder = ws.safe_path(ws.misc_dir(project) / "Upscaled")
    folder.mkdir(parents=True, exist_ok=True)
    out = ws.safe_path(folder / f"{Path(item['path']).stem[:60]}-x{scale}-{sha256_obj(spec)[:10]}{'.mp4' if video else '.png'}")
    if out.exists():
        raise StudioError(E_EXISTS, f"already exists: {ws.rel(out)}")
    net, frames = Upscaler(), 1
    src = ws.abs(item["path"])
    with tempfile.TemporaryDirectory(dir=folder) as td:
        tmp = Path(td) / out.name
        if video:
            frames = _video(src, tmp, w, h, size, v["fps"], start, length, net, Path(td))
        else:
            with Image.open(src) as im:
                im = ImageOps.exif_transpose(im)
                alpha = im.convert("RGBA").getchannel("A") if "A" in im.getbands() or "transparency" in im.info else None
                big = Image.fromarray(net(np.asarray(im.convert("RGB")), (im.width * scale, im.height * scale)))
                if alpha:
                    big.putalpha(alpha.resize(big.size, Image.Resampling.LANCZOS))
                big.save(tmp)
        if not probe(tmp).get("video"):
            raise StudioError(E_RENDER, "output has no picture")
        tmp.replace(out)
    write_json(Path(str(out) + ".provenance.json"),
               dict(licenses.resolve(ws, item["path"], item["kind"]), vfx=dict(spec, mode="upscale")))
    return {"path": ws.rel(out), "width": size[0], "height": size[1], "frames": frames}
