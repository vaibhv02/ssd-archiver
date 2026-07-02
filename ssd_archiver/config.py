from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Optional

BASE_DIR = Path.home() / ".ssd-archiver"
CONFIG_PATH = BASE_DIR / "config.json"
PROGRESS_PATH = BASE_DIR / "progress.json"

DEFAULT_EXCLUSIONS = [
    "node_modules", ".git", "__pycache__", "venv", ".venv", "env",
    ".tox", ".mypy_cache", ".pytest_cache", "dist", "build", ".next",
    ".DS_Store", ".Spotlight-V100", ".Trashes", ".fseventsd",
    "Library/Caches", "Library/Application Support",
]

DEFAULT_CONFIG: dict = {
    "ssd": {"uuid": "", "label": "", "serial": ""},
    "source_dirs": [
        str(Path.home() / "Downloads"),
        str(Path.home() / "Developer"),
    ],
    "exclusions": DEFAULT_EXCLUSIONS,
    "inactivity_days": 7,
}


def load() -> dict:
    if not CONFIG_PATH.exists():
        return {}
    try:
        with open(CONFIG_PATH) as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError) as exc:
        logging.warning("config.json unreadable (%s); using empty config", exc)
        return {}


def save(cfg: dict):
    BASE_DIR.mkdir(parents=True, mode=0o700, exist_ok=True)
    fd = os.open(CONFIG_PATH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(cfg, f, indent=2)
