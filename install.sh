#!/bin/sh
# Install the rawcut skill for Claude Code by symlinking it into ~/.claude/skills (personal skills).
#   ./install.sh            symlink (edits in this repo apply immediately)
#   ./install.sh --copy     copy instead (snapshot; venv is recreated by setup.sh in the copy)
#   ./install.sh --project /path/to/repo   install as a project skill (.claude/skills/rawcut)
set -e
SRC="$(cd "$(dirname "$0")/rawcut" && pwd)"
DEST_ROOT="$HOME/.claude/skills"
if [ "$1" = "--project" ] && [ -n "$2" ]; then DEST_ROOT="$2/.claude/skills"; fi
mkdir -p "$DEST_ROOT"
DEST="$DEST_ROOT/rawcut"
if [ -e "$DEST" ] && [ ! -L "$DEST" ]; then echo "$DEST exists and is not a symlink; refusing to overwrite"; exit 1; fi
if [ "$1" = "--copy" ]; then
  rm -f "$DEST"; cp -R "$SRC" "$DEST"; rm -rf "$DEST/.venv"; (cd "$DEST" && ./setup.sh)
else
  ln -sfn "$SRC" "$DEST"
fi
echo "installed: $DEST -> $SRC"
[ -d "$SRC/.venv" ] || (cd "$SRC" && ./setup.sh)
echo "Restart Claude Code (or start a new session) so it discovers the skill. Try: 'Edit Project_A into a 30-second reel'."
