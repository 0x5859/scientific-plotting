#!/usr/bin/env bash
# Install the skill as a plain copy (not a symlink), so file-sync tools that skip
# symlinks still carry it. Re-run after every change to scientific-plotting/.
#   bash tools/install.sh [destination]   (default: ~/.claude/skills/scientific-plotting)
# The destination must be the skill's own folder: rsync --delete empties everything else in it.
set -euo pipefail
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
dest="${1:-$HOME/.claude/skills/scientific-plotting}"
if [ "$(basename "$dest")" != "scientific-plotting" ]; then
  echo "error: destination must be a folder named scientific-plotting, not $dest" >&2
  exit 1
fi
if [ -L "$dest" ]; then
  echo "error: $dest is a symlink; remove it first" >&2
  exit 1
fi
mkdir -p "$dest"
rsync -a --delete --delete-excluded --exclude '__pycache__' --exclude '.DS_Store' "$repo/scientific-plotting/" "$dest/"
version="$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' "$dest/scripts/paperpalette.py")"
echo "installed scientific-plotting $version -> $dest"
