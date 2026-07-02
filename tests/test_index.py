"""Tests for ssd_archiver.index."""
import json
import csv
import stat
import pytest
from pathlib import Path

from ssd_archiver.index import load, save, FIELDS


SAMPLE_RECORD = {
    "archive_id": "abc-123",
    "filename": "test.pdf",
    "original_path": "/Users/bob/test.pdf",
    "ssd_path": "/Volumes/SSD/Archive/2024/01/PDFs/test.pdf",
    "zip_path": "zip/PDFs.zip::2024/01/test.pdf",
    "category": "PDFs",
    "extension": ".pdf",
    "size_bytes": 1024,
    "sha256": "deadbeef" * 8,
    "created_date": "2024-01-01T00:00:00+00:00",
    "modified_date": "2024-01-10T00:00:00+00:00",
    "archived_date": "2024-03-01T00:00:00+00:00",
    "status": "Archived Successfully",
}


def test_load_missing_dir(tmp_path):
    result = load(tmp_path / "nonexistent")
    assert result == {"files": [], "hashes": {}}


def test_load_missing_index_json(tmp_path):
    result = load(tmp_path)
    assert result == {"files": [], "hashes": {}}


def test_save_creates_files(tmp_path):
    index = {"files": [SAMPLE_RECORD], "hashes": {SAMPLE_RECORD["sha256"]: SAMPLE_RECORD}}
    save(tmp_path, index)
    assert (tmp_path / "index.json").exists()
    assert (tmp_path / "index.csv").exists()


def test_save_json_content(tmp_path):
    index = {"files": [SAMPLE_RECORD], "hashes": {}}
    save(tmp_path, index)
    with open(tmp_path / "index.json") as f:
        data = json.load(f)
    assert data["version"] == "1.0"
    assert data["total_files"] == 1
    assert data["files"][0]["filename"] == "test.pdf"
    assert "last_updated" in data


def test_save_csv_content(tmp_path):
    index = {"files": [SAMPLE_RECORD], "hashes": {}}
    save(tmp_path, index)
    with open(tmp_path / "index.csv", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    assert len(rows) == 1
    assert rows[0]["filename"] == "test.pdf"
    assert rows[0]["category"] == "PDFs"


def test_csv_has_correct_headers(tmp_path):
    index = {"files": [], "hashes": {}}
    save(tmp_path, index)
    with open(tmp_path / "index.csv", newline="") as f:
        reader = csv.DictReader(f)
        assert set(reader.fieldnames) == set(FIELDS)


def test_roundtrip(tmp_path):
    index = {"files": [SAMPLE_RECORD], "hashes": {SAMPLE_RECORD["sha256"]: SAMPLE_RECORD}}
    save(tmp_path, index)
    loaded = load(tmp_path)
    assert len(loaded["files"]) == 1
    assert loaded["files"][0]["filename"] == "test.pdf"
    assert SAMPLE_RECORD["sha256"] in loaded["hashes"]


def test_load_builds_hash_map(tmp_path):
    r2 = {**SAMPLE_RECORD, "sha256": "abcd1234" * 8, "filename": "other.pdf"}
    index = {"files": [SAMPLE_RECORD, r2], "hashes": {}}
    save(tmp_path, index)
    loaded = load(tmp_path)
    assert len(loaded["hashes"]) == 2
    assert SAMPLE_RECORD["sha256"] in loaded["hashes"]
    assert r2["sha256"] in loaded["hashes"]


def test_save_empty_index(tmp_path):
    index = {"files": [], "hashes": {}}
    save(tmp_path, index)
    with open(tmp_path / "index.json") as f:
        data = json.load(f)
    assert data["total_files"] == 0
    assert data["files"] == []


def test_save_creates_parent_dir(tmp_path):
    nested = tmp_path / "deep" / "nested"
    index = {"files": [], "hashes": {}}
    save(nested, index)
    assert (nested / "index.json").exists()


def test_load_skips_records_without_sha256(tmp_path):
    no_hash = {**SAMPLE_RECORD}
    del no_hash["sha256"]
    data = {
        "version": "1.0",
        "last_updated": "2024-01-01T00:00:00+00:00",
        "total_files": 1,
        "files": [no_hash],
    }
    with open(tmp_path / "index.json", "w") as f:
        json.dump(data, f)
    loaded = load(tmp_path)
    assert len(loaded["files"]) == 1
    assert loaded["hashes"] == {}


def test_save_file_permissions(tmp_path):
    index = {"files": [SAMPLE_RECORD], "hashes": {}}
    save(tmp_path, index)
    assert stat.S_IMODE((tmp_path / "index.json").stat().st_mode) == 0o600
    assert stat.S_IMODE((tmp_path / "index.csv").stat().st_mode) == 0o600


def test_load_corrupted_index(tmp_path):
    (tmp_path / "index.json").write_text("this is not json }{")
    result = load(tmp_path)
    assert result == {"files": [], "hashes": {}}
