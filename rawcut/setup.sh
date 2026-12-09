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
if [ "$1" = "--minimal" ]; then
  $PIP "pillow>=11" "numpy>=1.26" "pyyaml>=6" "jsonschema>=4.20" "fonttools>=4.50" "pytest>=8"
else
  $PIP -r requirements.txt
fi
chmod +x bin/rawcut bin/rawcut-test scripts/studio.py
echo "== doctor"
bin/rawcut doctor || true
echo "== done. Next: bin/rawcut init --workspace ~/Video_Editing_Workspace"
