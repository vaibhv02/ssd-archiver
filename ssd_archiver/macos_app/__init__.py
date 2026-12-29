"""Build the small "SSD Archiver.app" bundle that the LaunchAgent runs.

macOS grants privacy permissions such as Full Disk Access per app. Running
the archiver through its own signed app means only this app needs that
permission, not /usr/bin/python3, which would give every Python script
on the machine full disk access.
"""
import plistlib
import subprocess
import sys
from pathlib import Path

APP_NAME = "SSD Archiver"
BUNDLE_ID = "com.vaibhav.ssd-archiver"
EXECUTABLE = "ssd-archiver-launcher"
APP_PATH = Path.home() / "Applications" / f"{APP_NAME}.app"
LAUNCHER_SRC = Path(__file__).with_name("launcher.c")


def executable_path(app_path: Path = APP_PATH) -> Path:
    return app_path / "Contents" / "MacOS" / EXECUTABLE


def info_plist() -> dict:
    return {
        "CFBundleIdentifier": BUNDLE_ID,
        "CFBundleName": APP_NAME,
        "CFBundleDisplayName": APP_NAME,
        "CFBundleExecutable": EXECUTABLE,
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": "1.0",
        "CFBundleVersion": "1",
        "LSBackgroundOnly": True,
        "LSMinimumSystemVersion": "11.0",
    }


def build_app(python: str = sys.executable, app_path: Path = APP_PATH) -> Path:
    """Compile the launcher, assemble the bundle and ad-hoc sign it.

    Returns the path of the launcher executable. Rebuilding changes the
    signature, so macOS may ask for Full Disk Access to be granted again.
    """
    if '"' in python or "\\" in python:
        raise ValueError(f"Unsupported characters in Python path: {python}")
    macos_dir = app_path / "Contents" / "MacOS"
    macos_dir.mkdir(parents=True, exist_ok=True)
    with open(app_path / "Contents" / "Info.plist", "wb") as f:
        plistlib.dump(info_plist(), f)

    exe = executable_path(app_path)
    subprocess.run(
        ["clang", "-O2", "-o", str(exe), f'-DPYTHON_PATH="{python}"', str(LAUNCHER_SRC)],
        check=True,
    )
    subprocess.run(
        ["codesign", "--force", "--sign", "-", "--identifier", BUNDLE_ID, str(app_path)],
        check=True,
    )
    return exe
