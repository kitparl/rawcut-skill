#!/bin/sh
set -eu
root=$(cd "$(dirname "$0")/.." && pwd -P)
target="$HOME/.local/bin/preview"
if [ "$(readlink "$target" 2>/dev/null || true)" = "$root/bin/preview" ]; then
  echo "Rawcut Studio launcher already linked."
elif command -v preview >/dev/null 2>&1 || [ -e "$target" ] || [ -L "$target" ]; then
  echo "Keeping existing preview command. Use $root/bin/rawcut dashboard."
  exit 0
else
  mkdir -p "$HOME/.local/bin"
  ln -s "$root/bin/preview" "$target"
fi
case ":$PATH:" in
  *:"$HOME/.local/bin":*) ;;
  *) echo 'Add $HOME/.local/bin to your PATH to use preview.' ;;
esac
