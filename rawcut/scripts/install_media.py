"""Install optional local media models. Each tool with heavy dependencies gets its own environment under vendor/.

    python scripts/install_media.py voice      Kokoro voices (Hindi, English) ~ 360 MB
    python scripts/install_media.py upscale    Real-ESRGAN general x4v3 ~ 2.5 MB
    python scripts/install_media.py images     FLUX.2 klein 4B, 4-bit, Apple Silicon ~ 4.6 GB

Downloads are pinned. Single files are verified by SHA-256, the image model by repository revision.
"""
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from rawcut.jsonio import sha256_file

DEST = Path(__file__).resolve().parents[1] / "vendor"
KOKORO = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/"
FILES = {
    "voice": [
        ("kokoro/model.onnx", KOKORO + "kokoro-v1.0.onnx",
         "beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a"),
        ("kokoro/voices.bin", KOKORO + "voices-v1.0.bin",
         "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"),
    ],
    "upscale": [
        ("upscale/realesr-general-x4v3.onnx",
         "https://huggingface.co/FuryTMP/RealESR_Gx4_fp16/resolve/3767133b06ab19a3636b342d44f5d2da5c3a132e/"
         "RealESR_Gx4_fp16.onnx", "3b55a4d0ce37e1812d5306911890cd0b1f174a4adcb7bdd4ed6a6f6318b14be1"),
    ],
}
PACKAGES = {"voice": ["kokoro-onnx==0.6.1"], "images": ["mflux==0.25.0"]}
IMAGE_REPO = ("mflux-community/flux2-klein-4b-mflux-q4", "794cd159538149ad9830848508c31f0ea7088e58")


def download(name, url, checksum):
    dest = DEST / name
    if dest.exists() and sha256_file(dest) == checksum:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=DEST) as tmp:
        part = Path(tmp) / dest.name
        subprocess.run(["curl", "-fL", "--retry", "5", "--retry-all-errors", "-o", str(part), url], check=True, timeout=1800)
        if sha256_file(part) != checksum:
            raise SystemExit(f"{name} checksum mismatch")
        part.replace(dest)


def environment(name):
    env = DEST / "envs" / name
    python = env / "bin" / "python"
    if not python.exists():
        uv = shutil.which("uv")
        subprocess.run([uv, "venv", "--python", "3.12", str(env)] if uv else [sys.executable, "-m", "venv", str(env)],
                       check=True)
    uv = shutil.which("uv")
    pip = [uv, "pip", "install", "--python", str(python)] if uv else [str(python), "-m", "pip", "install"]
    subprocess.run(pip + PACKAGES[name], check=True, timeout=1800)
    return python


def main(kind):
    if kind not in ("voice", "upscale", "images"):
        raise SystemExit(__doc__)
    if kind == "images" and (platform.system(), platform.machine()) != ("Darwin", "arm64"):
        raise SystemExit("local images need an Apple Silicon Mac (MLX)")
    DEST.mkdir(exist_ok=True)
    for row in FILES.get(kind, []):
        download(*row)
    if kind in PACKAGES:
        python = environment(kind)
        if kind == "images":
            repo, revision = IMAGE_REPO
            # Finished files are kept between attempts, so a dropped connection resumes instead of restarting.
            fetch = [str(python), "-c", "import sys; from huggingface_hub import snapshot_download; "
                     "snapshot_download(sys.argv[1], revision=sys.argv[2], local_dir=sys.argv[3], max_workers=2)",
                     repo, revision, str(DEST / "klein")]
            for attempt in range(5):
                if subprocess.run(fetch, env=dict(os.environ, HF_HUB_DISABLE_XET="1"), timeout=7200).returncode == 0:
                    break
                print(f"download interrupted, attempt {attempt + 1} of 5", flush=True)
                time.sleep(5)
            else:
                raise SystemExit("image model download failed. Run the same command again to resume")
            (DEST / "klein" / ".revision").write_text(revision + "\n")
    print(f"Installed {kind}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")
