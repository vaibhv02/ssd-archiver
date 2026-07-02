"""Tests for ssd_archiver.search."""
import io
import pytest
from unittest.mock import patch
from ssd_archiver.search import filter_records, stats, fmt_size, print_table, print_detail


SAMPLE_RECORDS = [
    {
        "filename": "report.pdf",
        "category": "PDFs",
        "size_bytes": 2_000_000,
        "modified_date": "2024-01-15T10:00:00+00:00",
        "archived_date": "2024-03-10T08:00:00+00:00",
        "status": "Archived Successfully",
        "original_path": "/Users/bob/Downloads/report.pdf",
        "extension": ".pdf",
    },
    {
        "filename": "data.csv",
        "category": "Datasets",
        "size_bytes": 500_000,
        "modified_date": "2024-02-01T12:00:00+00:00",
        "archived_date": "2024-03-15T09:00:00+00:00",
        "status": "Archived – Source Deleted",
        "original_path": "/Users/bob/Developer/project/data.csv",
        "extension": ".csv",
    },
    {
        "filename": "photo.jpg",
        "category": "Images",
        "size_bytes": 3_500_000,
        "modified_date": "2023-12-01T00:00:00+00:00",
        "archived_date": "2024-02-05T07:00:00+00:00",
        "status": "Archived – Source Retained",
        "original_path": "/Users/bob/Pictures/photo.jpg",
        "extension": ".jpg",
    },
]


# ── fmt_size ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("b,expected", [
    (0, "0.0 B"),
    (512, "512.0 B"),
    (1024, "1.0 KB"),
    (1_048_576, "1.0 MB"),
    (1_073_741_824, "1.0 GB"),
    (1_099_511_627_776, "1.0 TB"),
])
def test_fmt_size(b, expected):
    assert fmt_size(b) == expected


# ── filter_records ─────────────────────────────────────────────────────────────

def test_filter_no_criteria_returns_all():
    assert filter_records(SAMPLE_RECORDS) == SAMPLE_RECORDS


def test_filter_by_filename_partial():
    result = filter_records(SAMPLE_RECORDS, filename="report")
    assert len(result) == 1
    assert result[0]["filename"] == "report.pdf"


def test_filter_by_filename_case_insensitive():
    result = filter_records(SAMPLE_RECORDS, filename="PHOTO")
    assert len(result) == 1
    assert result[0]["filename"] == "photo.jpg"


def test_filter_by_category():
    result = filter_records(SAMPLE_RECORDS, category="PDFs")
    assert len(result) == 1
    assert result[0]["category"] == "PDFs"


def test_filter_by_category_case_insensitive():
    result = filter_records(SAMPLE_RECORDS, category="pdfs")
    assert len(result) == 1


def test_filter_by_month():
    result = filter_records(SAMPLE_RECORDS, month="2024-03")
    assert len(result) == 2
    for r in result:
        assert r["archived_date"].startswith("2024-03")


def test_filter_by_larger_than():
    result = filter_records(SAMPLE_RECORDS, larger_than=1_000_000)
    assert len(result) == 2
    for r in result:
        assert r["size_bytes"] >= 1_000_000


def test_filter_by_original_path():
    result = filter_records(SAMPLE_RECORDS, original_path="Developer")
    assert len(result) == 1
    assert result[0]["filename"] == "data.csv"


def test_filter_by_status():
    result = filter_records(SAMPLE_RECORDS, status="deleted")
    assert len(result) == 1
    assert "Deleted" in result[0]["status"]


def test_filter_by_extension_with_dot():
    result = filter_records(SAMPLE_RECORDS, extension=".pdf")
    assert len(result) == 1
    assert result[0]["extension"] == ".pdf"


def test_filter_by_extension_without_dot():
    result = filter_records(SAMPLE_RECORDS, extension="jpg")
    assert len(result) == 1
    assert result[0]["filename"] == "photo.jpg"


def test_filter_combined():
    result = filter_records(SAMPLE_RECORDS, category="PDFs", larger_than=1_000_000)
    assert len(result) == 1
    assert result[0]["filename"] == "report.pdf"


def test_filter_returns_empty_when_no_match():
    result = filter_records(SAMPLE_RECORDS, filename="nonexistent_file_xyz")
    assert result == []


# ── stats ─────────────────────────────────────────────────────────────────────

def test_stats_empty():
    s = stats([])
    assert s["total_files"] == 0
    assert s["total_size"] == 0
    assert s["by_category"] == {}


def test_stats_totals():
    s = stats(SAMPLE_RECORDS)
    assert s["total_files"] == 3
    assert s["total_size"] == 2_000_000 + 500_000 + 3_500_000


def test_stats_by_category():
    s = stats(SAMPLE_RECORDS)
    assert s["by_category"]["PDFs"] == 1
    assert s["by_category"]["Datasets"] == 1
    assert s["by_category"]["Images"] == 1


def test_stats_sorted_descending():
    records = SAMPLE_RECORDS + [
        {"filename": "x.jpg", "category": "Images", "size_bytes": 100},
        {"filename": "y.jpg", "category": "Images", "size_bytes": 100},
    ]
    s = stats(records)
    counts = list(s["by_category"].values())
    assert counts == sorted(counts, reverse=True)


# ── print_table ───────────────────────────────────────────────────────────────

def test_print_table_no_records(capsys):
    print_table([])
    out = capsys.readouterr().out
    assert "No matching records found" in out


def test_print_table_shows_records(capsys):
    print_table(SAMPLE_RECORDS)
    out = capsys.readouterr().out
    assert "report.pdf" in out
    assert "data.csv" in out
    assert "3 result(s)" in out


def test_print_table_custom_fields(capsys):
    print_table(SAMPLE_RECORDS, fields=["filename", "category"])
    out = capsys.readouterr().out
    assert "FILENAME" in out
    assert "CATEGORY" in out


# ── print_detail ──────────────────────────────────────────────────────────────

def test_print_detail(capsys):
    print_detail(SAMPLE_RECORDS[0])
    out = capsys.readouterr().out
    assert "report.pdf" in out
    assert "PDFs" in out
    assert "bytes" in out
