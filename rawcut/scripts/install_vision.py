"""Install optional models from their upstream repositories, pinned by SHA-256."""
import subprocess
import tempfile
from pathlib import Path

from rawcut.jsonio import sha256_file

DEST = Path(__file__).resolve().parents[1] / "vendor"
CLIP = "https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/6b7c523703ae26e39be4b03774966f8571c7f523/"
SEG = "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/human_segmentation_pphumanseg/"
FILES = [
    ("human.onnx", SEG + "human_segmentation_pphumanseg_2023mar.onnx",
     "552d8a984054e59b5d773d24b9b12022b22046ceb2bbc4c9aaeaceb36a9ddf24"),
    ("clip/tokenizer.json", CLIP + "tokenizer.json", "f7f3b7af117d467b58374797691a6438d3e6b9e9cef800dfd5dced7f697a90cd"),
    ("clip/text_model_quantized.onnx", CLIP + "onnx/text_model_quantized.onnx",
     "73baab855d406190da9faa498cfedf65f15cf309f4cc7385b7b032e6d08e5c3a"),
    ("clip/vision_model_quantized.onnx", CLIP + "onnx/vision_model_quantized.onnx",
     "583fd1110a514667812fee7d684952aaf82a99b959760c8d7dca7e0ab9839299"),
]


if __name__ == "__main__":
    for name, url, checksum in FILES:
        dest = DEST / name
        if dest.exists() and sha256_file(dest) == checksum:
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=DEST) as tmp:
            part = Path(tmp) / dest.name
            subprocess.run(["curl", "-fL", "--retry", "2", "-o", str(part), url], check=True, timeout=900)
            if sha256_file(part) != checksum:
                raise SystemExit(f"{name} checksum mismatch")
            part.replace(dest)
    print("Verified CLIP and PPHumanSeg")
