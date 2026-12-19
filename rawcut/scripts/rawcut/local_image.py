"""Free text-to-image on the Mac's own GPU (FLUX.2 klein 4B, Apache-2.0, through mflux). Nothing is uploaded."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

from PIL import Image

from . import proc
from .config import skill_path
from .errors import E_EXISTS, E_RENDER, E_TOOL_MISSING, E_VALIDATION, StudioError
from .jsonio import now_iso, sha256_obj, write_json

MODEL = "FLUX.2-klein-4B (4-bit, mflux)"
SIZES = {"vertical": (768, 1344), "square": (1024, 1024), "landscape": (1344, 768)}


def _paths() -> tuple[Path, Path]:
    return skill_path("vendor", "envs", "images", "bin", "mflux-generate-flux2"), skill_path("vendor", "klein")


def _precision() -> list[str]:
    """M1 chips have no native bfloat16. mflux recommends float16 there."""
    try:
        chip = proc.run(["/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string"], timeout=10, check=False).out
    except StudioError:
        return []
    return ["--compute-precision", "float16"] if "Apple M1" in chip else []


def available() -> bool:
    exe, model = _paths()
    return exe.is_file() and (model / ".revision").is_file()


def generate(ws, project: str, prompt: str, *, size: str = "vertical", seed: int = 1) -> dict:
    prompt = prompt.strip()
    if not prompt or len(prompt) > 2000:
        raise StudioError(E_VALIDATION, "use a prompt of 1 to 2,000 characters")
    if size not in SIZES:
        raise StudioError(E_VALIDATION, f"size must be one of {sorted(SIZES)}")
    if not 0 <= seed < 2**32:
        raise StudioError(E_VALIDATION, "seed must be between 0 and 4294967295")
    exe, model = _paths()
    if not available():
        raise StudioError(E_TOOL_MISSING, "local image model is not installed", "run setup.sh --images (Apple Silicon)")
    w, h = SIZES[size]
    spec = {"prompt": prompt, "seed": seed, "width": w, "height": h, "model": MODEL}
    folder = ws.safe_path(ws.misc_dir(project) / "Generated")
    folder.mkdir(parents=True, exist_ok=True)
    out = ws.safe_path(folder / f"local-{sha256_obj(spec)[:16]}.png")
    if out.exists():
        raise StudioError(E_EXISTS, f"already exists: {ws.rel(out)}", "change --seed for another variation")
    with tempfile.TemporaryDirectory(dir=folder) as td:
        raw, tmp = Path(td) / "raw.png", Path(td) / "clean.png"
        r = proc.run([exe, "--model", model, "--base-model", "flux2-klein-4b", "--prompt", prompt, "--steps", 4,
                      "--seed", seed, "--width", w, "--height", h, "--low-ram", *_precision(), "--output", raw],
                     env=dict(os.environ, HF_HUB_OFFLINE="1"), timeout=1800)
        if not raw.is_file():
            raise StudioError(E_RENDER, "the image model produced no file", details={"log": (r.out + r.err)[-800:]})
        with Image.open(raw) as im:
            if im.size != (w, h):
                raise StudioError(E_RENDER, f"unexpected image size {im.size}")
            im.convert("RGB").save(tmp)
        tmp.replace(out)
    write_json(Path(str(out) + ".provenance.json"), dict(
        spec, source="local-generation", author="rawcut", synthetic=True, created=now_iso(),
        license="Synthetic image (FLUX.2 klein 4B, Apache-2.0 model)", commercial_use=True, attribution_required=False,
        license_url="https://huggingface.co/black-forest-labs/FLUX.2-klein-4B",
        restrictions="Check the picture for recognizable people, logos and protected characters. Disclose AI images "
                     "where the platform asks for it."))
    return {"path": ws.rel(out), "width": w, "height": h, "seconds": round(r.seconds, 1), "cost_usd": 0, "synthetic": True}
