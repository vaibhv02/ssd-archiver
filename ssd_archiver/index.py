"""Archive index: read/write index.json and index.csv."""
from __future__ import annotations

import csv
import json
import logging
import os
import re
from datetime import datetime, timezone
from pathlib import Path

_UUID_RE = re.compile(
    r'^[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}'
    r'-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}$'
)

FIELDS = [
    "archive_id", "filename", "original_path", "ssd_path", "zip_path",
    "category", "extension", "size_bytes", "sha256",
    "created_date", "modified_date", "archived_date", "status",
]


def load(index_dir: Path) -> dict:
    """Load index.json. Returns {'files': [...], 'hashes': {sha256: record}}."""
    idx_path = index_dir / "index.json"
    if not idx_path.exists():
        return {"files": [], "hashes": {}}
    try:
        with open(idx_path) as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError) as exc:
        logging.warning("index.json unreadable (%s); treating as empty index", exc)
        return {"files": [], "hashes": {}}
    files = data.get("files", [])
    hashes = {r["sha256"]: r for r in files if r.get("sha256")}
    return {"files": files, "hashes": hashes}


def save(index_dir: Path, index: dict):
    """Write index.json and index.csv."""
    index_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": "1.0",
        "last_updated": datetime.now(timezone.utc).isoformat(),
        "total_files": len(index["files"]),
        "files": index["files"],
    }
    fd = os.open(index_dir / "index.json", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(payload, f, indent=2)
    fd = os.open(index_dir / "index.csv", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(index["files"])


def find_on_volumes(cfg: dict) -> list:
    """Locate and load index.json from the configured SSD or any /Volumes mount."""
    import subprocess, plistlib

    ssd_uuid = cfg.get("ssd", {}).get("uuid", "")
    ssd_label = cfg.get("ssd", {}).get("label", "")
    candidates = []

    if ssd_uuid and _UUID_RE.match(ssd_uuid):
        r = subprocess.run(["diskutil", "info", "-plist", ssd_uuid], capture_output=True)
        if r.returncode == 0:
            d = plistlib.loads(r.stdout)
            mp = d.get("MountPoint", "")
            if mp:
                candidates.append(Path(mp) / "Archive" / "index" / "index.json")

    if ssd_label:
        candidates.append(Path("/Volumes") / ssd_label / "Archive" / "index" / "index.json")

    for vol in Path("/Volumes").iterdir():
        p = vol / "Archive" / "index" / "index.json"
        if p not in candidates:
            candidates.append(p)

    for path in candidates:
        if path.exists():
            with open(path) as f:
                return json.load(f).get("files", [])
    return []
