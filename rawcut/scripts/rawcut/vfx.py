"""Local, non-destructive VFX passes. All outputs can be used as ordinary plan assets."""
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import licenses
from .config import skill_path
from .errors import E_EXISTS, E_RENDER, E_TOOL_MISSING, E_VALIDATION, StudioError
from .ingest import find_asset, ingest
from .jsonio import sha256_obj, write_json
from .motion.fonts import cmap_for
from .probe import probe
from .tools import ffmpeg_path


def _cv():
    try:
        import cv2
    except ImportError:
        raise StudioError(E_TOOL_MISSING, "install OpenCV with setup.sh")
    return cv2


class PersonMask:
    def __init__(self):
        model = skill_path("vendor", "human.onnx")
        if not model.is_file():
            raise StudioError(E_TOOL_MISSING, "missing PPHumanSeg", "run setup.sh --vision")
        self.net = _cv().dnn.readNet(str(model))

    def __call__(self, rgb):
        cv = _cv()
        self.net.setInput(cv.dnn.blobFromImage(rgb, 1 / 127.5, (192, 192), (127.5,) * 3))
        scores = self.net.forward()[0, 1]
        soft = np.clip((scores - 0.25) * 2, 0, 1)
        return cv.resize(soft, (rgb.shape[1], rgb.shape[0]), interpolation=cv.INTER_LINEAR)


class Tracker:
    """Track a fixed-size object near its previous position. Hide the box when confidence drops."""
    def __init__(self, box):
        self.box, self.patch = box, None

    def update(self, rgb):
        cv = _cv()
        x, y, w, h = self.box
        gray = cv.cvtColor(rgb, cv.COLOR_RGB2GRAY)
        if self.patch is None:
            self.patch = gray[y:y+h, x:x+w].copy()
            if self.patch.std() < 2:
                raise StudioError(E_VALIDATION, "include a textured edge in the tracking box")
            return self.box, 1.0
        x0, y0 = max(0, x - max(w, 32)), max(0, y - max(h, 32))
        window = gray[y0:y+h+max(h, 32), x0:x+w+max(w, 32)]
        response = cv.matchTemplate(window, self.patch, cv.TM_CCOEFF_NORMED)
        _, score, _, (dx, dy) = cv.minMaxLoc(response)
        if score < 0.55:
            return None, score
        self.box = (x0 + dx, y0 + dy, w, h)
        return self.box, score


def _type_mask(text, width, height, y):
    font_path = "assets/fonts/Poppins/Poppins-Black.ttf"
    file = str(skill_path(font_path))
    if not text or not text.strip() or len(text) > 120 or not 0 < y < 1:
        raise StudioError(E_VALIDATION, "use --text with 1–120 characters and --y between 0 and 1")
    if any(ord(ch) not in cmap_for(file) for ch in text):
        raise StudioError(E_VALIDATION, "behind text needs glyphs supported by Poppins")
    canvas = Image.new("L", (width, height))
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.truetype(file, size=100)
    extent = max(1, draw.textlength(text, font))
    px = int(min(92 * width / extent, 0.35 * height, min(y, 1-y) * 1.6 * height))
    if px < 10:
        raise StudioError(E_VALIDATION, "shorten the title or move it further from the edge")
    draw.text((width / 2, height * y), text, font=font.font_variant(size=px), fill=255, anchor="mm")
    return np.asarray(canvas, dtype=np.float32) / 255, font_path


def composite(rgb, alpha, lettering=None):
    if lettering is None:
        return np.dstack((rgb, np.rint(alpha * 255).astype(np.uint8)))
    amount = (lettering * (1 - alpha))[:, :, None]
    return np.rint(rgb * (1 - amount) + amount * 255).astype(np.uint8)


def _process(source, out, w, h, fps, mode, effect, temp):
    ff = [ffmpeg_path(), "-v", "error", "-nostdin"]
    decoder = ff + ["-i", str(source), "-vf", f"fps={fps}", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
    cutout = mode == "cutout"
    codec = (["-c:v", "prores_ks", "-profile:v", "4", "-pix_fmt", "yuva444p10le"] if cutout else
             ["-c:v", "libx264", "-crf", "15", "-pix_fmt", "yuv420p"])
    encoder = ff + ["-f", "rawvideo", "-pix_fmt", "rgba" if cutout else "rgb24", "-s", f"{w}x{h}",
                    "-framerate", fps, "-i", "-", "-i", str(source), "-map", "0:v", "-map", "1:a?",
                    *codec, "-c:a", "pcm_s16le" if cutout else "aac", str(out)]
    log = temp / "vfx.log"
    count = 0
    with log.open("wb") as err, subprocess.Popen(decoder, stdout=subprocess.PIPE, stderr=err) as reader, \
            subprocess.Popen(encoder, stdin=subprocess.PIPE, stderr=err) as writer:
        try:
            while buf := reader.stdout.read(w * h * 3):
                if len(buf) != w * h * 3:
                    raise StudioError(E_RENDER, "incomplete VFX frame")
                rgb = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
                writer.stdin.write(effect(rgb, count).tobytes())
                count += 1
            writer.stdin.close()
            if reader.wait(timeout=60) or writer.wait(timeout=120) or count == 0:
                raise StudioError(E_RENDER, "VFX encode failed", log.read_text()[-500:])
        except (BrokenPipeError, subprocess.TimeoutExpired):
            raise StudioError(E_RENDER, "VFX pipeline stopped", log.read_text()[-500:]) from None
        finally:
            for child in (writer, reader):
                if child.poll() is None:
                    child.kill()
    return count


def make(ws, project, mode, asset, *, box=None, text=None, y=0.34):
    item = find_asset(ws, project, ingest(ws, project), asset)
    v = (item.get("probe") or {}).get("video")
    if not v or item["kind"] != "video" or not v["fps"] or item["role"].startswith("reference") or v["hdr"]:
        raise StudioError(E_VALIDATION, "choose an SDR project video with a known frame rate")
    w, h, fps = v["display_width"], v["display_height"], v["fps"]
    if w % 2 or h % 2:
        raise StudioError(E_VALIDATION, "VFX requires even video dimensions")
    font = None
    points = []
    if mode == "track":
        if not box or len(box) != 4 or min(box) < 0 or min(box[2:]) < 4 or box[0]+box[2] > w or box[1]+box[3] > h:
            raise StudioError(E_VALIDATION, "provide --box X Y WIDTH HEIGHT in first-frame pixels")
        tracker = Tracker(tuple(box))

        def effect(rgb, i):
            bounds, score = tracker.update(rgb)
            points.append(dict(frame=i, seconds=round(i / float(Fraction(fps)), 5), box=bounds, score=round(score, 4)))
            frame = rgb.copy()
            if bounds:
                left, top, bw, bh = bounds
                _cv().rectangle(frame, (left, top), (left+bw-1, top+bh-1), (177, 255, 63), max(2, w // 300))
            return frame
    elif mode in ("cutout", "behind"):
        lettering = None
        if mode == "behind":
            lettering, font = _type_mask(text, w, h, y)
        mask = PersonMask()

        def effect(rgb, i):
            return composite(rgb, mask(rgb), lettering)
    else:
        raise StudioError(E_VALIDATION, "unknown effect")
    spec = dict(mode=mode, source_asset=item["path"], sha256=item["sha256"], box=box, text=text, y=y, fps=fps)
    folder = ws.safe_path(ws.misc_dir(project) / "VFX")
    folder.mkdir(parents=True, exist_ok=True)
    name = mode + "-" + sha256_obj(spec)[:16] + (".mov" if mode == "cutout" else ".mp4")
    out = ws.safe_path(folder / name)
    side = ws.safe_path(str(out) + ".provenance.json")
    track = ws.safe_path(out.with_suffix(".track.json"))
    if out.exists() or side.exists() or track.exists():
        raise StudioError(E_EXISTS, f"already exists: {ws.rel(out)}")
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        tmp = Path(temp) / name
        count = _process(ws.abs(item["path"]), tmp, w, h, fps, mode, effect, Path(temp))
        if not probe(tmp).get("video"):
            raise StudioError(E_RENDER, "output has no picture")
        tmp.replace(out)
    result = dict(asset=ws.rel(out), frames=count, fps=fps)
    if points:
        write_json(track, dict(**spec, points=points))
        result.update(track=ws.rel(track), lost_frames=sum(x["box"] is None for x in points))
    rights = licenses.resolve(ws, item["path"], "video")
    write_json(side, dict(rights, vfx=spec, font=font))
    return result
