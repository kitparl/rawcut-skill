#!/bin/sh
# rawcut setup: system tools check + isolated Python environment.
#   ./setup.sh            full install (ASR, face detection, OTIO)
#   ./setup.sh --minimal  core only
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
echo "== rawcut setup in $DIR"
if [ -x /opt/homebrew/opt/ffmpeg-full/bin/ffmpeg ] || [ -x /usr/local/opt/ffmpeg-full/bin/ffmpeg ] || command -v ffmpeg >/dev/null 2>&1; then
  echo "ffmpeg: found"
else
  echo "ffmpeg: MISSING. Install it (macOS: brew install ffmpeg-full fribidi ; Debian/Ubuntu: apt install ffmpeg libfribidi0)"; exit 1
fi
if [ "$(uname)" = "Darwin" ] && [ ! -e /opt/homebrew/lib/libfribidi.0.dylib ] && [ ! -e /usr/local/lib/libfribidi.0.dylib ]; then
  echo "fribidi: MISSING (needed for Hindi/Arabic text shaping). Run: brew install fribidi"; exit 1
fi
if command -v uv >/dev/null 2>&1; then
  [ -d .venv ] || uv venv --python 3.12 .venv
  PIP="uv pip install --python .venv/bin/python"
else
  [ -d .venv ] || python3 -m venv .venv
  PIP=".venv/bin/python -m pip install"
fi
if [ "$1" = "--vision" ]; then
  # Local inference only. Verify each download before replacing any previously installed model.
  "$DIR/.venv/bin/python" scripts/install_vision.py
  exit 0
fi
case "$1" in
  --voice|--upscale|--images)
    KIND="${1#--}"
    case "$KIND" in voice) SIZE="360 MB" ;; upscale) SIZE="3 MB" ;; images) SIZE="4.6 GB, Apple Silicon only" ;; esac
    printf "Download the local %s model (about %s) into %s/vendor? [y/N] " "$KIND" "$SIZE" "$DIR"
    read -r ans; [ "$ans" = "y" ] || [ "$ans" = "Y" ] || { echo "skipped"; exit 0; }
    PYTHONPATH="$DIR/scripts" "$DIR/.venv/bin/python" scripts/install_media.py "$KIND"
    bin/rawcut doctor || true
    exit 0 ;;
esac
if [ "$1" = "--denoise" ]; then
  # DeepFilterNet standalone binary (MIT OR Apache-2.0, code + model weights), local AI speech denoise
  case "$(uname -s)-$(uname -m)" in
    Darwin-arm64) ASSET=deep-filter-0.5.6-aarch64-apple-darwin ;;
    Darwin-x86_64) ASSET=deep-filter-0.5.6-x86_64-apple-darwin ;;
    Linux-x86_64) ASSET=deep-filter-0.5.6-x86_64-unknown-linux-musl ;;
    Linux-aarch64) ASSET=deep-filter-0.5.6-aarch64-unknown-linux-gnu ;;
    *) echo "no DeepFilterNet build for this platform"; exit 1 ;;
  esac
  printf "Download DeepFilterNet %s (~28 MB) into %s/vendor? [y/N] " "$ASSET" "$DIR"
  read -r ans; [ "$ans" = "y" ] || [ "$ans" = "Y" ] || { echo "skipped"; exit 0; }
  mkdir -p vendor
  curl -fL -o vendor/deep-filter "https://github.com/Rikorose/DeepFilterNet/releases/download/v0.5.6/$ASSET"
  chmod +x vendor/deep-filter
  bin/rawcut doctor || true
  exit 0
fi
if [ "$1" = "--remotion" ]; then
  command -v node >/dev/null 2>&1 || { echo "node: MISSING (need Node 20+, e.g. via nvm)"; exit 1; }
  printf "Install Remotion + headless Chrome (~200 MB download) into %s/remotion? [y/N] " "$DIR"
  read -r ans; [ "$ans" = "y" ] || [ "$ans" = "Y" ] || { echo "skipped"; exit 0; }
  (cd remotion && npm ci --no-audit --no-fund && npx remotion browser ensure)
  mkdir -p remotion/public/fonts && cp -R assets/fonts/. remotion/public/fonts/
  bin/rawcut doctor || true
  exit 0
fi
if [ "$1" = "--minimal" ]; then
  $PIP "pillow>=11" "numpy>=1.26" "pyyaml>=6" "jsonschema>=4.20" "fonttools>=4.50" "pytest>=8"
else
  $PIP -r requirements.txt
fi
chmod +x bin/preview bin/rawcut bin/rawcut-test scripts/studio.py
if [ "$(uname)" = Darwin ]; then sh scripts/install-preview.sh; fi
echo "== doctor"
bin/rawcut doctor || true
echo "== done. Next: bin/rawcut init --workspace ~/Video_Editing_Workspace"
