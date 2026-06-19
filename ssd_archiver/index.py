"""Archive index: read/write index.json and index.csv."""
from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path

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
    with open(idx_path) as f:
        data = json.load(f)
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
    with open(index_dir / "index.json", "w") as f:
        json.dump(payload, f, indent=2)
    with open(index_dir / "index.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(index["files"])


def find_on_volumes(cfg: dict) -> list:
    """Locate and load index.json from the configured SSD or any /Volumes mount."""
    import subprocess, plistlib

    ssd_uuid = cfg.get("ssd", {}).get("uuid", "")
    ssd_label = cfg.get("ssd", {}).get("label", "")
    candidates = []

    if ssd_uuid:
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
