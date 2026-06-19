"""Search the archive index."""
from __future__ import annotations

from typing import Optional


def fmt_size(b: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if b < 1024:
            return f"{b:.1f} {unit}"
        b /= 1024
    return f"{b:.1f} PB"


def filter_records(
    records: list,
    filename: Optional[str] = None,
    category: Optional[str] = None,
    month: Optional[str] = None,
    larger_than: Optional[int] = None,
    original_path: Optional[str] = None,
    status: Optional[str] = None,
    extension: Optional[str] = None,
) -> list:
    out = records
    if filename:
        t = filename.lower()
        out = [r for r in out if t in r.get("filename", "").lower()]
    if category:
        t = category.lower()
        out = [r for r in out if r.get("category", "").lower() == t]
    if month:
        out = [r for r in out if r.get("archived_date", "").startswith(month)]
    if larger_than is not None:
        out = [r for r in out if r.get("size_bytes", 0) >= larger_than]
    if original_path:
        t = original_path.lower()
        out = [r for r in out if t in r.get("original_path", "").lower()]
    if status:
        t = status.lower()
        out = [r for r in out if t in r.get("status", "").lower()]
    if extension:
        ext = extension.lower()
        if not ext.startswith("."):
            ext = "." + ext
        out = [r for r in out if r.get("extension", "").lower() == ext]
    return out


def stats(records: list) -> dict:
    total_size = sum(r.get("size_bytes", 0) for r in records)
    cats: dict = {}
    for r in records:
        cat = r.get("category", "Unknown")
        cats[cat] = cats.get(cat, 0) + 1
    return {
        "total_files": len(records),
        "total_size": total_size,
        "by_category": dict(sorted(cats.items(), key=lambda x: -x[1])),
    }


def print_table(records: list, fields: Optional[list] = None):
    if not records:
        print("No matching records found.")
        return
    default_fields = ["filename", "category", "size_bytes", "modified_date",
                      "archived_date", "status"]
    fields = fields or default_fields
    widths = {f: len(f) for f in fields}
    for r in records:
        for f in fields:
            val = fmt_size(int(r.get(f, 0))) if f == "size_bytes" else str(r.get(f, ""))
            widths[f] = max(widths[f], min(len(val), 55))
    header = "  ".join(f.upper().ljust(widths[f]) for f in fields)
    print(header)
    print("-" * len(header))
    for r in records:
        parts = []
        for f in fields:
            val = fmt_size(int(r.get(f, 0))) if f == "size_bytes" else str(r.get(f, ""))
            if len(val) > widths[f]:
                val = val[: widths[f] - 1] + "…"
            parts.append(val.ljust(widths[f]))
        print("  ".join(parts))
    print(f"\n{len(records)} result(s)")


def print_detail(record: dict):
    print()
    for k, v in record.items():
        if k == "size_bytes":
            print(f"  {k:<20}: {fmt_size(int(v))}  ({v} bytes)")
        else:
            print(f"  {k:<20}: {v}")
