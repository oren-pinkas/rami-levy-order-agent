#!/usr/bin/env bash
# Symlink the repo skill into Claude's global skills dir.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$REPO/skills/rami-levy-shop"
DST="${HOME}/.claude/skills/rami-levy-shop"

mkdir -p "$(dirname "$DST")"
if [[ -L "$DST" ]]; then
  rm "$DST"
elif [[ -e "$DST" ]]; then
  echo "refusing: $DST exists and is not a symlink" >&2
  exit 1
fi
ln -s "$SRC" "$DST"
echo "linked $DST -> $SRC"
