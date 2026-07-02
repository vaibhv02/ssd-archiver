"""Tests for ssd_archiver.classify."""
import pytest
from pathlib import Path
from ssd_archiver.classify import classify, CATEGORIES, ORDER


@pytest.mark.parametrize("filename,expected", [
    ("report.pdf", "PDFs"),
    ("photo.jpg", "Images"),
    ("photo.JPEG", "Images"),
    ("portrait.heic", "Images"),
    ("movie.mp4", "Videos"),
    ("clip.MOV", "Videos"),
    ("track.mp3", "Audio"),
    ("lossless.flac", "Audio"),
    ("script.py", "SourceCode"),
    ("app.ts", "SourceCode"),
    ("style.css", "SourceCode"),
    ("data.csv", "Datasets"),
    ("store.sqlite3", "Datasets"),
    ("weights.pt", "Models"),
    ("model.onnx", "Models"),
    ("backup.zip", "Archives"),
    ("tarball.tar", "Archives"),
    ("readme.md", "Documents"),
    ("notes.txt", "Documents"),
    ("spreadsheet.xlsx", "Documents"),
    ("unknown.xyz", "Miscellaneous"),
    ("no_extension", "Miscellaneous"),
    (".hidden", "Miscellaneous"),
])
def test_classify_extension(filename, expected):
    assert classify(Path(filename)) == expected


def test_classify_case_insensitive():
    assert classify(Path("photo.JPG")) == "Images"
    assert classify(Path("script.PY")) == "SourceCode"
    assert classify(Path("report.PDF")) == "PDFs"


def test_classify_with_full_path():
    assert classify(Path("/Users/bob/Downloads/doc.pdf")) == "PDFs"
    assert classify(Path("/tmp/archive.zip")) == "Archives"


def test_csv_beats_documents():
    # .csv should be Datasets, not Documents
    assert classify(Path("data.csv")) == "Datasets"


def test_all_categories_have_entries():
    for cat in ORDER:
        if cat != "Miscellaneous":
            assert cat in CATEGORIES, f"Category {cat} missing from CATEGORIES"
            assert len(CATEGORIES[cat]) > 0, f"Category {cat} has no extensions"


def test_order_covers_all_categories():
    # Every key in CATEGORIES must appear in ORDER
    for cat in CATEGORIES:
        assert cat in ORDER, f"{cat} is in CATEGORIES but not in ORDER"
