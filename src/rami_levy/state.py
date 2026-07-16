"""Persisted runtime state for agent-native tool calls (cross-process cart mirror)."""
from __future__ import annotations

import json
from pathlib import Path

STATE_FILENAME = ".rami-levy-state.json"


def default_path(cwd: Path | None = None) -> Path:
    return (cwd or Path.cwd()) / STATE_FILENAME


def load(path: Path | None = None) -> dict:
    p = path or default_path()
    try:
        with open(p) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def save(data: dict, path: Path | None = None) -> Path:
    p = path or default_path()
    with open(p, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return p
