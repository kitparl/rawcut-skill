"""Local CLIP similarity over sampled frames. Only project media and the shared stock library."""
from io import BytesIO

import numpy as np
from PIL import Image, ImageOps

from .. import proc
from ..analyze import contact_sheet
from ..config import skill_path
from ..errors import E_TOOL_MISSING, E_VALIDATION, StudioError
from ..ingest import ingest
from ..jsonio import read_json, sha256_obj, write_json
from ..tools import ffmpeg_path

MODEL = skill_path("vendor", "clip")
FILES = ("tokenizer.json", "text_model_quantized.onnx", "vision_model_quantized.onnx")


class Clip:
    def __init__(self):
        try:
            import onnxruntime as ort
            from tokenizers import Tokenizer
            if not all((MODEL / f).is_file() for f in FILES):
                raise ImportError
        except ImportError:
            raise StudioError(E_TOOL_MISSING, "local CLIP unavailable", "run setup.sh and setup.sh --vision")
        self.tokenizer = Tokenizer.from_file(str(MODEL / FILES[0]))
        self.tokenizer.enable_truncation(max_length=77)
        self.text, self.vision = [ort.InferenceSession(str(MODEL / f), providers=["CPUExecutionProvider"])
                                  for f in FILES[1:]]

    @staticmethod
    def unit(v):
        return v / max(1e-8, np.linalg.norm(v))

    def query(self, text):
        ids = np.array([self.tokenizer.encode(text).ids], dtype=np.int64)
        return self.unit(self.text.run(None, {"input_ids": ids})[0][0])

    def image(self, image):
        rgb = np.array(ImageOps.fit(image.convert("RGB"), (224, 224), Image.Resampling.BICUBIC)) / 255
        pixels = (rgb - [0.48145466, 0.4578275, 0.40821073]) / [0.26862954, 0.26130258, 0.27577711]
        tensor = pixels.transpose(2, 0, 1)[None].astype(np.float32)
        return self.unit(self.vision.run(None, {"pixel_values": tensor})[0][0])


def _sample(path, at):
    result = proc.run([ffmpeg_path(), "-v", "error", "-ss", str(at), "-i", str(path), "-frames:v", "1",
                       "-vf", "scale=512:512:force_original_aspect_ratio=decrease", "-f", "image2pipe",
                       "-c:v", "png", "-"], timeout=60)
    return Image.open(BytesIO(result.stdout)).convert("RGB")


def search(ws, query, *, project, kind="video", orientation=None, min_duration=0, min_width=0, min_height=0,
           per_page=12):
    if not project or not query.strip() or not 1 <= per_page <= 80 or min(min_duration, min_width, min_height) < 0:
        raise StudioError(E_VALIDATION, "use -p PROJECT, text query, 1–80 results and nonnegative minimums")
    model = Clip()
    target = model.query(query)
    cache = ws.safe_path(ws.cache_dir / "clip-vit-b32-v1")
    hits, skipped = [], []
    for a in ingest(ws, project)["assets"]:
        if (a["kind"] != kind or a["status"] != "ok" or a["role"] not in ("stock", "broll", "footage", "image")):
            continue
        p = a["probe"]
        v = p.get("video") or p.get("image") or {}
        w, h = v.get("display_width") or v.get("width", 0), v.get("display_height") or v.get("height", 0)
        facing = "vertical" if h > w else "horizontal" if w > h else "square"
        duration = p["duration"] or 0
        if (orientation not in (None, "any", facing) or w < min_width or h < min_height
                or kind == "video" and duration < min_duration):
            continue
        samples = min(24, max(1, int(np.ceil(duration / 3)))) if kind == "video" else 1
        for i in range(samples):
            t = round(duration * (i + 0.5) / samples, 3) if kind == "video" else 0
            dest = cache / f"{a['sha256']}-{t}.json"
            poster = dest.with_suffix(".png")
            if not dest.is_file() or not poster.is_file():
                try:
                    im = _sample(ws.abs(a["path"]), t)
                except (StudioError, OSError):
                    skipped.append({"path": a["path"], "at": t})
                    continue
                vec = model.image(im)
                cache.mkdir(parents=True, exist_ok=True)
                im.save(poster)
                write_json(dest, vec.tolist())
            else:
                vec = np.asarray(read_json(dest))
            hits.append(dict(id=a["id"], path=a["path"], at=t, score=round(float(target @ vec), 5),
                             width=w, height=h, orientation=facing, duration=duration, poster=poster))
    hits.sort(key=lambda x: -x["score"])
    hits = hits[:per_page]
    tiles, labels = [], []
    for i, hit in enumerate(hits, 1):
        hit["number"] = i
        with Image.open(hit.pop("poster")) as im:
            tiles.append(ImageOps.pad(im, (380, 214)))
        labels.append(f"#{i}  {hit['id']}   {hit['at']}s")
    sheet = None
    if hits:
        sheet = contact_sheet(tiles, labels, cache / (sha256_obj(hits) + ".png"), cols=min(4, len(hits)))
    return dict(source="local", query=query, type=kind, count=len(hits), candidates=hits, skipped=skipped,
                contact_sheet=ws.rel(sheet) if sheet else None)
