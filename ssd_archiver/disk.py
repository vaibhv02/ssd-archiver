"""macOS disk detection utilities (diskutil / plistlib)."""
from __future__ import annotations

import plistlib
import re
import subprocess
import uuid as _uuid
from pathlib import Path
from typing import Optional

_UUID_RE = re.compile(
    r'^[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}'
    r'-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}$'
)


def _run_plist(args: list) -> Optional[dict]:
    r = subprocess.run(args, capture_output=True)
    if r.returncode != 0 or not r.stdout.strip():
        return None
    try:
        return plistlib.loads(r.stdout)
    except Exception:
        return None


def info(disk_id: str) -> Optional[dict]:
    """Return diskutil info plist for a disk identifier or UUID."""
    return _run_plist(["diskutil", "info", "-plist", disk_id])


def find_mount(volume_uuid: str) -> Optional[str]:
    """Return mount point for a volume UUID, or None if not mounted."""
    if not volume_uuid:
        return None
    if not _UUID_RE.match(volume_uuid):
        return None
    d = info(volume_uuid)
    if not d:
        return None
    mp = d.get("MountPoint", "")
    return mp or None


def list_external() -> list:
    """Return list of external/removable volumes with label, size, uuid, mount."""
    data = _run_plist(["diskutil", "list", "-plist"])
    if not data:
        return []

    results = []
    seen = set()

    for disk in data.get("AllDisksAndPartitions", []):
        # Check top-level disk
        disk_id = disk.get("DeviceIdentifier", "")
        _check_disk(disk_id, results, seen)

        # Check partitions
        for part in disk.get("Partitions", []):
            part_id = part.get("DeviceIdentifier", "")
            _check_disk(part_id, results, seen)

    return results


def _check_disk(disk_id: str, results: list, seen: set):
    if not disk_id or disk_id in seen:
        return
    d = info(disk_id)
    if not d:
        return
    if not d.get("RemovableMediaOrExternalDevice") and \
       "External" not in str(d.get("DeviceLocation", "")):
        return
    mp = d.get("MountPoint", "")
    if not mp or mp in ("/",):
        return
    seen.add(disk_id)
    results.append({
        "disk": disk_id,
        "label": d.get("VolumeName") or d.get("MediaName", disk_id),
        "size": d.get("TotalSize", 0),
        "uuid": d.get("VolumeUUID", ""),
        "serial": d.get("IORegistryEntryName", ""),
        "mount": mp,
        "bus": d.get("BusProtocol", ""),
    })


def fmt_size(b: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if b < 1024:
            return f"{b:.1f} {unit}"
        b /= 1024
    return f"{b:.1f} PB"
