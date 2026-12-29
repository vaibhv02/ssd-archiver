"""Core archive engine: scan, copy, verify, index, zip."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import subprocess
import time
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from . import classify as _classify
from . import config as _config
from . import disk as _disk
from . import index as _index

log = logging.getLogger(__name__)

SEVEN_DAYS = 7 * 86400

# ── Utilities ─────────────────────────────────────────────────────────────────

def sha256(path: Path, chunk: int = 65536) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            data = f.read(chunk)
            if not data:
                break
            h.update(data)
    return h.hexdigest()


def is_inactive(path: Path, threshold: float) -> bool:
    try:
        return (time.time() - path.stat().st_mtime) >= threshold
    except OSError:
        return False


def is_excluded(path: Path, exclusions: list) -> bool:
    path_str = str(path)
    for excl in exclusions:
        if excl.startswith("*"):
            if path.name.endswith(excl[1:]):
                return True
        elif excl in path.parts or path.name == excl or excl in path_str:
            return True
    return False


def get_open_files(source_dirs: list) -> set:
    """Single lsof call to collect all open file handles under source dirs."""
    open_paths: set = set()
    try:
        r = subprocess.run(["lsof", "-F", "n", "-n", "-P"],
                           capture_output=True, timeout=30)
        prefixes = tuple(str(Path(d).expanduser()) for d in source_dirs)
        for line in r.stdout.decode(errors="replace").splitlines():
            if line.startswith("n") and line[1:].startswith(prefixes):
                open_paths.add(line[1:])
    except Exception:
        pass
    return open_paths

# ── ZIP cache (one handle per category per session) ───────────────────────────

_zip_handles: dict = {}
_zip_existing: dict = {}


def _get_zip(zip_dir: Path, category: str):
    if category not in _zip_handles:
        zip_path = zip_dir / f"{category}.zip"
        mode = "a" if zip_path.exists() else "w"
        zf = zipfile.ZipFile(zip_path, mode,
                             compression=zipfile.ZIP_DEFLATED, allowZip64=True)
        _zip_handles[category] = zf
        _zip_existing[category] = set(zf.namelist())
    return _zip_handles[category], _zip_existing[category]


def _close_zips():
    for zf in _zip_handles.values():
        try:
            zf.close()
        except Exception:
            pass
    _zip_handles.clear()
    _zip_existing.clear()


def _add_to_zip(zip_dir: Path, category: str, src: Path, arc_name: str) -> str:
    arc_path = Path(arc_name)
    if arc_path.is_absolute() or any(part == ".." for part in arc_path.parts):
        raise ValueError(f"Unsafe archive name: {arc_name!r}")
    zf, existing = _get_zip(zip_dir, category)
    if arc_name not in existing:
        zf.write(src, arc_name)
        existing.add(arc_name)
    return arc_name

# ── Scan ──────────────────────────────────────────────────────────────────────

def scan(source_dirs: list, exclusions: list, threshold: float):
    """Return (eligible_paths, total_count)."""
    log.info("Collecting open file handles...")
    open_files = get_open_files(source_dirs)
    log.info("%d open handles in source dirs", len(open_files))

    eligible = []
    total = 0
    for src_dir in source_dirs:
        p = Path(src_dir).expanduser()
        if not p.exists():
            log.warning("Source dir not found: %s", p)
            continue
        for root, dirs, files in os.walk(p):
            root_path = Path(root)
            dirs[:] = [d for d in dirs if not is_excluded(root_path / d, exclusions)]
            for fname in files:
                fpath = root_path / fname
                total += 1
                if fpath.is_symlink() or not fpath.is_file():
                    continue
                if is_excluded(fpath, exclusions):
                    continue
                if not is_inactive(fpath, threshold):
                    continue
                if str(fpath) in open_files:
                    log.debug("Skipping open file: %s", fpath)
                    continue
                eligible.append(fpath)
    return eligible, total

# ── Archive single file ───────────────────────────────────────────────────────

def archive_file(src: Path, archive_root: Path, index: dict,
                 zip_dir: Path, errors: list) -> Optional[dict]:
    """Copy, verify, index one file. Returns record dict or None on failure."""
    try:
        stat = src.stat()
    except OSError as e:
        errors.append({"file": str(src), "error": str(e)})
        return None

    src_hash = sha256(src)

    if src_hash in index["hashes"]:
        return {"_skip": True, "record": index["hashes"][src_hash]}

    category = _classify.classify(src)
    now = datetime.now(timezone.utc)
    ym = now.strftime("%Y/%m")
    dst_dir = archive_root / ym / category
    dst_dir.mkdir(parents=True, exist_ok=True)

    dst = dst_dir / src.name
    if dst.exists():
        dst = dst_dir / f"{src.stem}_{str(uuid.uuid4())[:8]}{src.suffix}"

    try:
        shutil.copy2(src, dst)
    except Exception as e:
        errors.append({"file": str(src), "error": f"copy failed: {e}"})
        return None

    if not dst.exists() or dst.stat().st_size != stat.st_size:
        errors.append({"file": str(src), "error": "size mismatch after copy"})
        dst.unlink(missing_ok=True)
        return None

    dst_hash = sha256(dst)
    if dst_hash != src_hash:
        errors.append({"file": str(src), "error": "SHA-256 mismatch"})
        dst.unlink(missing_ok=True)
        return None

    arc_name = f"{ym}/{src.name}"
    try:
        _add_to_zip(zip_dir, category, dst, arc_name)
        zip_path_str = f"zip/{category}.zip::{arc_name}"
    except Exception as e:
        zip_path_str = f"zip_error: {e}"
        log.warning("ZIP append failed for %s: %s", src.name, e)

    created = ""
    if hasattr(stat, "st_birthtime"):
        created = datetime.fromtimestamp(stat.st_birthtime, timezone.utc).isoformat()

    record = {
        "archive_id": str(uuid.uuid4()),
        "filename": src.name,
        "original_path": str(src),
        "ssd_path": str(dst),
        "zip_path": zip_path_str,
        "category": category,
        "extension": src.suffix.lower(),
        "size_bytes": stat.st_size,
        "sha256": src_hash,
        "created_date": created,
        "modified_date": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
        "archived_date": now.isoformat(),
        "status": "Archived Successfully",
    }
    index["files"].append(record)
    index["hashes"][src_hash] = record
    log.info("Archived: %s  (%s)", src.name, _disk.fmt_size(stat.st_size))
    return record

# ── Progress persistence ──────────────────────────────────────────────────────

def _load_progress() -> set:
    p = _config.PROGRESS_PATH
    if not p.exists():
        return set()
    try:
        with open(p) as f:
            return set(json.load(f).get("processed", []))
    except (json.JSONDecodeError, OSError) as exc:
        log.warning("progress.json unreadable (%s); starting fresh", exc)
        return set()


def _save_progress(processed: set):
    fd = os.open(_config.PROGRESS_PATH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({"processed": list(processed)}, f)


def _clear_progress():
    if _config.PROGRESS_PATH.exists():
        _config.PROGRESS_PATH.unlink()

# ── Main session ──────────────────────────────────────────────────────────────

def run(cfg: dict, auto: bool = False) -> dict:
    """
    Run one archive session.
    Returns the report dict.
    auto=True: skip deletion prompt, mark originals as retained.
    """
    ssd_uuid = cfg["ssd"]["uuid"]
    mount = _disk.find_mount(ssd_uuid)
    if not mount:
        msg = f"SSD (UUID {ssd_uuid}) not mounted."
        # Any change under /Volumes triggers the agent; don't log every one.
        log.debug(msg)
        return {"error": msg}

    log.info("SSD mounted at %s", mount)
    archive_root = Path(mount) / "Archive"
    index_dir = archive_root / "index"
    zip_dir = archive_root / "zip"
    report_dir = archive_root / "reports"

    for d in (index_dir, zip_dir, report_dir):
        d.mkdir(parents=True, exist_ok=True)

    index = _index.load(index_dir)
    processed = _load_progress()
    threshold = cfg.get("inactivity_days", 7) * 86400
    exclusions = cfg.get("exclusions", _config.DEFAULT_EXCLUSIONS)

    log.info("Scanning source directories...")
    eligible, total_scanned = scan(cfg["source_dirs"], exclusions, threshold)
    to_process = [f for f in eligible if str(f) not in processed]

    log.info("Scanned %d | inactive %d | resuming from %d",
             total_scanned, len(eligible), len(eligible) - len(to_process))

    errors: list = []
    archived: list = []
    skipped = 0
    already = 0

    for src in to_process:
        if not Path(mount).exists():
            log.warning("SSD disconnected. Saving progress.")
            _close_zips()
            _save_progress(processed)
            _index.save(index_dir, index)
            break

        result = archive_file(src, archive_root, index, zip_dir, errors)
        processed.add(str(src))

        if result is None:
            skipped += 1
        elif result.get("_skip"):
            already += 1
        else:
            archived.append(result)

        if len(processed) % 50 == 0:
            _save_progress(processed)
            _index.save(index_dir, index)

    _close_zips()
    _index.save(index_dir, index)

    report = {
        "scan_timestamp": datetime.now(timezone.utc).isoformat(),
        "ssd_mount": mount,
        "files_scanned": total_scanned,
        "inactive_found": len(eligible),
        "archived": len(archived),
        "skipped_errors": skipped,
        "already_archived": already,
        "total_bytes_archived": sum(r["size_bytes"] for r in archived),
        "reclaimable_bytes": sum(r["size_bytes"] for r in archived),
        "errors": errors,
    }

    ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    report_path = report_dir / f"{ts}.json"
    fd = os.open(report_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(report, f, indent=2)
    report["report_path"] = str(report_path)

    if not auto and archived:
        # Deletion prompt handled by CLI
        report["_archived_records"] = archived
        report["_index_dir"] = str(index_dir)
        report["_index"] = index

    if auto:
        for r in archived:
            r["status"] = "Archived – Source Retained"
        _index.save(index_dir, index)
        log.info("Auto mode: originals retained. Awaiting user confirmation.")

    _clear_progress()
    return report
