#!/usr/bin/env bash
# Symlink the repo skill into Claude Code + Cursor personal skills dirs.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$REPO/skills/rami-levy-shop"

link_one() {
  local dst="$1"
  mkdir -p "$(dirname "$dst")"
  if [[ -L "$dst" ]]; then
    rm "$dst"
  elif [[ -e "$dst" ]]; then
    echo "refusing: $dst exists and is not a symlink" >&2
    exit 1
  fi
  ln -s "$SRC" "$dst"
  echo "linked $dst -> $SRC"
}

link_one "${HOME}/.claude/skills/rami-levy-shop"
link_one "${HOME}/.cursor/skills/rami-levy-shop"
