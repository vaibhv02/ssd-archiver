"""Tests for ssd_archiver.archiver (pure/unit-testable parts)."""
import os
import stat
import time
import hashlib
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

from ssd_archiver.archiver import (
    sha256,
    is_inactive,
    is_excluded,
    archive_file,
    scan,
    _add_to_zip,
    _load_progress,
    _save_progress,
)


# ── sha256 ─────────────────────────────────────────────────────────────────────

def test_sha256_empty_file(tmp_path):
    f = tmp_path / "empty.bin"
    f.write_bytes(b"")
    expected = hashlib.sha256(b"").hexdigest()
    assert sha256(f) == expected


def test_sha256_known_content(tmp_path):
    content = b"hello ssd archiver"
    f = tmp_path / "test.bin"
    f.write_bytes(content)
    expected = hashlib.sha256(content).hexdigest()
    assert sha256(f) == expected


def test_sha256_large_file(tmp_path):
    # 200 KB — exercises the chunked read loop
    content = b"x" * 200_000
    f = tmp_path / "big.bin"
    f.write_bytes(content)
    expected = hashlib.sha256(content).hexdigest()
    assert sha256(f) == expected


def test_sha256_deterministic(tmp_path):
    f = tmp_path / "det.txt"
    f.write_bytes(b"same content")
    assert sha256(f) == sha256(f)


# ── is_inactive ────────────────────────────────────────────────────────────────

def test_is_inactive_old_file(tmp_path):
    f = tmp_path / "old.txt"
    f.write_bytes(b"old")
    old_mtime = time.time() - 10 * 86400  # 10 days ago
    os.utime(f, (old_mtime, old_mtime))
    assert is_inactive(f, 7 * 86400) is True


def test_is_inactive_new_file(tmp_path):
    f = tmp_path / "new.txt"
    f.write_bytes(b"new")
    # mtime is now — definitely within 7 days
    assert is_inactive(f, 7 * 86400) is False


def test_is_inactive_missing_file():
    assert is_inactive(Path("/nonexistent/file.txt"), 86400) is False


def test_is_inactive_exact_threshold(tmp_path):
    f = tmp_path / "edge.txt"
    f.write_bytes(b"edge")
    threshold = 7 * 86400
    # 1 second past threshold → inactive
    old_mtime = time.time() - threshold - 1
    os.utime(f, (old_mtime, old_mtime))
    assert is_inactive(f, threshold) is True


# ── is_excluded ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("path_str,exclusions,expected", [
    # Exact dir-name match in parts
    ("/Users/bob/node_modules/pkg/file.js", ["node_modules"], True),
    # Wildcard suffix
    ("/Users/bob/file.pyc", ["*.pyc"], True),
    ("/Users/bob/file.py", ["*.pyc"], False),
    # Filename match
    ("/Users/bob/.DS_Store", [".DS_Store"], True),
    # Substring in path string
    ("/Users/bob/Library/Caches/foo", ["Library/Caches"], True),
    # No match
    ("/Users/bob/project/main.py", ["node_modules", ".git"], False),
    # .git directory
    ("/Users/bob/.git/config", [".git"], True),
])
def test_is_excluded(path_str, exclusions, expected):
    assert is_excluded(Path(path_str), exclusions) == expected


def test_is_excluded_empty_exclusions():
    assert is_excluded(Path("/any/path/file.txt"), []) is False


# ── archive_file ───────────────────────────────────────────────────────────────

def _make_index():
    return {"files": [], "hashes": {}}


def test_archive_file_success(tmp_path):
    src = tmp_path / "src" / "hello.txt"
    src.parent.mkdir()
    src.write_bytes(b"hello world")

    archive_root = tmp_path / "archive"
    zip_dir = tmp_path / "zips"
    zip_dir.mkdir()

    index = _make_index()
    errors = []

    record = archive_file(src, archive_root, index, zip_dir, errors)

    assert errors == []
    assert record is not None
    assert "_skip" not in record
    assert record["filename"] == "hello.txt"
    assert record["sha256"] == hashlib.sha256(b"hello world").hexdigest()
    assert record["size_bytes"] == 11
    assert record["status"] == "Archived Successfully"
    assert len(index["files"]) == 1
    assert record["sha256"] in index["hashes"]


def test_archive_file_deduplication(tmp_path):
    src = tmp_path / "dup.txt"
    src.write_bytes(b"duplicate content")

    archive_root = tmp_path / "archive"
    zip_dir = tmp_path / "zips"
    zip_dir.mkdir()

    index = _make_index()
    errors = []

    r1 = archive_file(src, archive_root, index, zip_dir, errors)
    assert r1 is not None
    assert not r1.get("_skip")

    src2 = tmp_path / "dup_copy.txt"
    src2.write_bytes(b"duplicate content")

    r2 = archive_file(src2, archive_root, index, zip_dir, errors)
    assert r2 is not None
    assert r2.get("_skip") is True


def test_archive_file_missing_src(tmp_path):
    src = tmp_path / "ghost.txt"  # does not exist

    archive_root = tmp_path / "archive"
    zip_dir = tmp_path / "zips"
    zip_dir.mkdir()

    index = _make_index()
    errors = []

    result = archive_file(src, archive_root, index, zip_dir, errors)
    assert result is None
    assert len(errors) == 1
    assert "ghost.txt" in errors[0]["file"]


def test_archive_file_duplicate_name_gets_uuid_suffix(tmp_path):
    content = b"unique file A"
    src_a = tmp_path / "file.txt"
    src_a.write_bytes(content)

    archive_root = tmp_path / "archive"
    zip_dir = tmp_path / "zips"
    zip_dir.mkdir()

    index = _make_index()
    errors = []
    r1 = archive_file(src_a, archive_root, index, zip_dir, errors)
    assert r1 is not None

    # Second file with same name but different content
    content_b = b"unique file B"
    src_b = tmp_path / "sub" / "file.txt"
    src_b.parent.mkdir()
    src_b.write_bytes(content_b)

    r2 = archive_file(src_b, archive_root, index, zip_dir, errors)
    assert r2 is not None
    assert not r2.get("_skip")
    # The ssd_path must differ (UUID suffix appended)
    assert r1["ssd_path"] != r2["ssd_path"]


# ── scan ───────────────────────────────────────────────────────────────────────

def test_scan_finds_inactive_files(tmp_path):
    src_dir = tmp_path / "source"
    src_dir.mkdir()
    old_file = src_dir / "old.txt"
    old_file.write_bytes(b"old")
    old_mtime = time.time() - 10 * 86400
    os.utime(old_file, (old_mtime, old_mtime))

    new_file = src_dir / "new.txt"
    new_file.write_bytes(b"new")

    with patch("ssd_archiver.archiver.get_open_files", return_value=set()):
        eligible, total = scan([str(src_dir)], [], 7 * 86400)

    assert total == 2
    assert len(eligible) == 1
    assert eligible[0] == old_file


def test_scan_respects_exclusions(tmp_path):
    src_dir = tmp_path / "source"
    src_dir.mkdir()
    excluded_dir = src_dir / "node_modules"
    excluded_dir.mkdir()
    old_exc = excluded_dir / "old.js"
    old_exc.write_bytes(b"x")
    old_mtime = time.time() - 10 * 86400
    os.utime(old_exc, (old_mtime, old_mtime))

    old_inc = src_dir / "included.txt"
    old_inc.write_bytes(b"y")
    os.utime(old_inc, (old_mtime, old_mtime))

    with patch("ssd_archiver.archiver.get_open_files", return_value=set()):
        eligible, total = scan([str(src_dir)], ["node_modules"], 7 * 86400)

    paths = [str(p) for p in eligible]
    assert str(old_inc) in paths
    assert str(old_exc) not in paths


def test_scan_skips_open_files(tmp_path):
    src_dir = tmp_path / "source"
    src_dir.mkdir()
    old_file = src_dir / "locked.txt"
    old_file.write_bytes(b"locked")
    old_mtime = time.time() - 10 * 86400
    os.utime(old_file, (old_mtime, old_mtime))

    with patch("ssd_archiver.archiver.get_open_files",
               return_value={str(old_file)}):
        eligible, total = scan([str(src_dir)], [], 7 * 86400)

    assert eligible == []


def test_scan_missing_source_dir():
    with patch("ssd_archiver.archiver.get_open_files", return_value=set()):
        eligible, total = scan(["/nonexistent/path/xyz"], [], 86400)
    assert eligible == []
    assert total == 0


# ── _add_to_zip security ──────────────────────────────────────────────────────

def test_add_to_zip_rejects_absolute_arc_name(tmp_path):
    src = tmp_path / "file.txt"
    src.write_bytes(b"x")
    with pytest.raises(ValueError, match="Unsafe"):
        _add_to_zip(tmp_path, "PDFs", src, "/etc/passwd")


def test_add_to_zip_rejects_traversal_arc_name(tmp_path):
    src = tmp_path / "file.txt"
    src.write_bytes(b"x")
    with pytest.raises(ValueError, match="Unsafe"):
        _add_to_zip(tmp_path, "PDFs", src, "../evil.txt")


def test_add_to_zip_rejects_nested_traversal(tmp_path):
    src = tmp_path / "file.txt"
    src.write_bytes(b"x")
    with pytest.raises(ValueError, match="Unsafe"):
        _add_to_zip(tmp_path, "PDFs", src, "2024/01/../../evil.txt")


def test_add_to_zip_accepts_valid_arc_name(tmp_path):
    src = tmp_path / "file.txt"
    src.write_bytes(b"hello")
    result = _add_to_zip(tmp_path, "PDFs", src, "2024/01/file.txt")
    assert result == "2024/01/file.txt"


# ── _load_progress / _save_progress security ──────────────────────────────────

def test_load_progress_corrupted(tmp_path):
    import ssd_archiver.config as _config
    bad = tmp_path / "progress.json"
    bad.write_text("not json {{{")
    with patch.object(_config, "PROGRESS_PATH", bad):
        result = _load_progress()
    assert result == set()


def test_save_progress_permissions(tmp_path):
    import ssd_archiver.config as _config
    progress_path = tmp_path / "progress.json"
    with patch.object(_config, "PROGRESS_PATH", progress_path):
        _save_progress({"file_a", "file_b"})
    assert stat.S_IMODE(progress_path.stat().st_mode) == 0o600


def test_scan_skips_symlinks(tmp_path):
    src_dir = tmp_path / "source"
    src_dir.mkdir()
    real = src_dir / "real.txt"
    real.write_bytes(b"real")
    link = src_dir / "link.txt"
    link.symlink_to(real)
    old_mtime = time.time() - 10 * 86400
    os.utime(real, (old_mtime, old_mtime))

    with patch("ssd_archiver.archiver.get_open_files", return_value=set()):
        eligible, total = scan([str(src_dir)], [], 7 * 86400)

    paths = [str(p) for p in eligible]
    assert str(link) not in paths
    assert str(real) in paths
