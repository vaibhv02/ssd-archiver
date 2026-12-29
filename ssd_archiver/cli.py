"""Command-line entry points for ssd-archive and ssd-search."""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import uuid
from pathlib import Path

from . import config as _config
from . import disk as _disk
from . import index as _index
from . import search as _search
from .archiver import run as _run


# ── Logging setup ─────────────────────────────────────────────────────────────

def _setup_logging(verbose: bool = False):
    _config.BASE_DIR.mkdir(parents=True, mode=0o700, exist_ok=True)
    (_config.BASE_DIR / "logs").mkdir(mode=0o700, exist_ok=True)
    level = logging.DEBUG if verbose else logging.INFO
    fmt = "%(asctime)s  %(levelname)-8s  %(message)s"
    log_path = _config.BASE_DIR / "logs" / "archiver.log"
    logging.basicConfig(
        level=level,
        format=fmt,
        handlers=[
            logging.FileHandler(log_path),
            logging.StreamHandler(sys.stdout),
        ],
    )
    os.chmod(log_path, 0o600)


# ── ssd-setup ─────────────────────────────────────────────────────────────────

def cmd_setup():
    """Interactive first-time setup: detect SSD, write config."""
    print("\n=== SSD Archiver — Setup ===\n")
    print("Scanning for external volumes...\n")

    disks = _disk.list_external()

    if not disks:
        # Manual fallback via /Volumes
        volumes = [p for p in Path("/Volumes").iterdir()
                   if p.is_dir() and p.name not in ("Macintosh HD",)]
        if not volumes:
            print("No external drives detected. Connect your SSD and run setup again.")
            sys.exit(1)
        print("Found volumes:")
        for i, v in enumerate(volumes, 1):
            print(f"  [{i}] {v.name}")
        choice = input("\nEnter number: ").strip()
        vol = volumes[int(choice) - 1]
        d = _disk.info(vol.name) or {}
        ssd_info = {
            "uuid": d.get("VolumeUUID", str(uuid.uuid4())),
            "label": vol.name,
            "serial": d.get("IORegistryEntryName", ""),
        }
    else:
        print(f"{'#':<4} {'Label':<25} {'Bus':<10} {'Size':<12} {'UUID'}")
        print("-" * 80)
        for i, d in enumerate(disks, 1):
            print(f"  {i:<3} {d['label']:<25} {d.get('bus',''):<10} "
                  f"{_disk.fmt_size(d['size']):<12} {d['uuid']}")
        print()
        choice = input("Enter the number of your archive SSD: ").strip()
        try:
            selected = disks[int(choice) - 1]
        except (ValueError, IndexError):
            print("Invalid selection.")
            sys.exit(1)
        ssd_info = {
            "uuid": selected["uuid"],
            "label": selected["label"],
            "serial": selected["serial"],
        }

    print(f"\nSelected: {ssd_info['label']}  (UUID: {ssd_info['uuid']})")

    cfg = _config.DEFAULT_CONFIG.copy()
    cfg["ssd"] = ssd_info

    print(f"\nDefault source directories:")
    for d in cfg["source_dirs"]:
        print(f"  {d}")
    custom = input("\nPress Enter to keep defaults, or enter comma-separated paths: ").strip()
    if custom:
        cfg["source_dirs"] = [p.strip() for p in custom.split(",")]

    _config.save(cfg)
    print("\nSetup complete! Config saved to ~/.ssd-archiver/config.json")
    print("\nNext:")
    print("  ssd-archive          # run manually")
    print("  ssd-archive --install-agent   # enable auto-run on SSD connect")


# ── ssd-archive ───────────────────────────────────────────────────────────────

def cmd_archive():
    parser = argparse.ArgumentParser(
        prog="ssd-archive",
        description="Archive inactive files from configured dirs to the SSD.",
    )
    parser.add_argument("--setup", action="store_true",
                        help="Run first-time setup")
    parser.add_argument("--auto", action="store_true",
                        help="Non-interactive mode (used by LaunchAgent)")
    parser.add_argument("--install-agent", action="store_true",
                        help="Install and load the macOS LaunchAgent")
    parser.add_argument("--uninstall-agent", action="store_true",
                        help="Unload and remove the macOS LaunchAgent")
    parser.add_argument("--verbose", "-v", action="store_true")
    args = parser.parse_args()

    _setup_logging(args.verbose)

    if args.setup:
        cmd_setup()
        return

    if args.install_agent:
        _install_agent()
        return

    if args.uninstall_agent:
        _uninstall_agent()
        return

    cfg = _config.load()
    if not cfg or not cfg.get("ssd", {}).get("uuid"):
        print("No config found. Run: ssd-archive --setup")
        sys.exit(1)

    report = _run(cfg, auto=args.auto)

    if "error" in report and "not mounted" in report.get("error", ""):
        print(report["error"])
        sys.exit(0)

    # Print summary
    print("\n" + "=" * 60)
    print("  ARCHIVE SESSION SUMMARY")
    print("=" * 60)
    print(f"  Files scanned       : {report['files_scanned']}")
    print(f"  Inactive found      : {report['inactive_found']}")
    print(f"  Newly archived      : {report['archived']}")
    print(f"  Already archived    : {report['already_archived']}")
    print(f"  Skipped (errors)    : {report['skipped_errors']}")
    print(f"  Total archived size : {_disk.fmt_size(report['total_bytes_archived'])}")
    if report.get("errors"):
        print(f"  Errors              : {len(report['errors'])}")
    if report.get("report_path"):
        print(f"  Report saved to     : {report['report_path']}")
    print("=" * 60)

    # Interactive deletion prompt
    if not args.auto and report.get("_archived_records"):
        archived = report["_archived_records"]
        index = report["_index"]
        index_dir = Path(report["_index_dir"])
        print(f"\n{len(archived)} files archived and hash-verified.")
        answer = input("Remove originals from this machine? Type 'yes' to confirm: ").strip().lower()
        if answer == "yes":
            deleted = 0
            for rec in archived:
                src = Path(rec["original_path"])
                if src.exists():
                    try:
                        src.unlink()
                        rec["status"] = "Archived – Source Deleted"
                        deleted += 1
                    except Exception as e:
                        print(f"  Could not delete {src.name}: {e}")
            _index.save(index_dir, index)
            print(f"Deleted {deleted} original files.")
        else:
            for rec in archived:
                rec["status"] = "Archived – Source Retained"
            _index.save(index_dir, index)
            print("Originals retained.")


# ── ssd-search ────────────────────────────────────────────────────────────────

def cmd_search():
    parser = argparse.ArgumentParser(
        prog="ssd-search",
        description="Search the SSD archive index.",
    )
    parser.add_argument("--file", metavar="NAME", help="Filename (partial)")
    parser.add_argument("--category", metavar="CAT",
                        help="PDFs, Images, SourceCode, Datasets, Models, Videos, Audio, Archives, Documents, Miscellaneous")
    parser.add_argument("--month", metavar="YYYY-MM", help="Archived in this month")
    parser.add_argument("--larger-than", metavar="BYTES", type=int,
                        dest="larger_than", help="Size >= N bytes")
    parser.add_argument("--original-path", metavar="PATH", dest="original_path",
                        help="Original path contains substring")
    parser.add_argument("--status", metavar="STATUS")
    parser.add_argument("--extension", metavar="EXT", help="e.g. .py")
    parser.add_argument("--detail", metavar="FILENAME",
                        help="Show full record for a filename")
    parser.add_argument("--stats", action="store_true", help="Show index statistics")
    parser.add_argument("--json", action="store_true", dest="as_json",
                        help="Output raw JSON")
    args = parser.parse_args()

    cfg = _config.load()
    if not cfg:
        print("No config found. Run: ssd-archive --setup")
        sys.exit(1)

    records = _index.find_on_volumes(cfg)
    if not records:
        label = cfg.get("ssd", {}).get("label", "SSD")
        print(f"Archive index not found. Is '{label}' connected?")
        sys.exit(1)

    if args.stats:
        s = _search.stats(records)
        print(f"\n=== Archive Statistics ===")
        print(f"  Total files  : {s['total_files']}")
        print(f"  Total size   : {_search.fmt_size(s['total_size'])}")
        print(f"\n  By category:")
        for cat, count in s["by_category"].items():
            print(f"    {cat:<22} {count}")
        return

    if args.detail:
        matches = [r for r in records
                   if args.detail.lower() in r.get("filename", "").lower()]
        if not matches:
            print(f"No record for: {args.detail}")
        for m in matches:
            _search.print_detail(m)
        return

    filtered = _search.filter_records(
        records,
        filename=args.file,
        category=args.category,
        month=args.month,
        larger_than=args.larger_than,
        original_path=args.original_path,
        status=args.status,
        extension=args.extension,
    )

    if not any([args.file, args.category, args.month, args.larger_than,
                args.original_path, args.status, args.extension]):
        print("(No filter — showing all records)\n")

    if args.as_json:
        print(json.dumps(filtered, indent=2))
    else:
        _search.print_table(filtered)


# ── LaunchAgent install/uninstall ─────────────────────────────────────────────

_PLIST_LABEL = "com.vaibhav.ssd-archiver"
_PLIST_PATH = Path.home() / "Library" / "LaunchAgents" / f"{_PLIST_LABEL}.plist"

_PLIST_TEMPLATE = """\
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
    "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>{label}</string>
    <key>ProgramArguments</key>
    <array>
        <string>{launcher}</string>
    </array>
    <key>WatchPaths</key>
    <array>
        <string>/Volumes</string>
    </array>
    <key>ThrottleInterval</key>
    <integer>60</integer>
    <key>RunAtLoad</key>
    <false/>
    <key>StandardOutPath</key>
    <string>{log}</string>
    <key>StandardErrorPath</key>
    <string>{err}</string>
</dict>
</plist>
"""


def _install_agent():
    import subprocess
    from . import macos_app as _app
    log_dir = _config.BASE_DIR / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    # Run through a dedicated app so only it needs Full Disk Access.
    launcher = _app.build_app(python=sys.executable)
    # Progress left by runs that failed (e.g. before access was granted) would
    # make the next run skip files that were never archived.
    _config.PROGRESS_PATH.unlink(missing_ok=True)
    content = _PLIST_TEMPLATE.format(
        label=_PLIST_LABEL,
        launcher=str(launcher),
        log=str(log_dir / "launchd.log"),
        err=str(log_dir / "launchd.err"),
    )
    _PLIST_PATH.parent.mkdir(parents=True, exist_ok=True)
    _PLIST_PATH.write_text(content)
    subprocess.run(["launchctl", "unload", str(_PLIST_PATH)], capture_output=True)
    r = subprocess.run(["launchctl", "load", str(_PLIST_PATH)], capture_output=True)
    if r.returncode == 0:
        print(f"LaunchAgent installed and loaded: {_PLIST_PATH}")
        print("The archiver will now run automatically whenever the SSD is connected.")
        print(f"\nGive Full Disk Access to {_app.APP_PATH}")
        print("  System Settings > Privacy & Security > Full Disk Access > +")
    else:
        print(f"Installed plist but launchctl load failed: {r.stderr.decode()}")


def _uninstall_agent():
    import subprocess
    if _PLIST_PATH.exists():
        subprocess.run(["launchctl", "unload", str(_PLIST_PATH)], capture_output=True)
        _PLIST_PATH.unlink()
        print("LaunchAgent unloaded and removed.")
    else:
        print("LaunchAgent not found.")
