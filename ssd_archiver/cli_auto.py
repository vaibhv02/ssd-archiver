"""Auto-run entry point used by the LaunchAgent (`python3 -m ssd_archiver.cli_auto`)."""
import logging
import os
import sys
from pathlib import Path

from . import config as _config
from .archiver import run as _run

if __name__ == "__main__":
    _config.BASE_DIR.mkdir(parents=True, mode=0o700, exist_ok=True)
    (_config.BASE_DIR / "logs").mkdir(mode=0o700, exist_ok=True)
    log_path = _config.BASE_DIR / "logs" / "archiver.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(message)s",
        handlers=[
            logging.FileHandler(log_path),
        ],
    )
    os.chmod(log_path, 0o600)
    cfg = _config.load()
    if not cfg or not cfg.get("ssd", {}).get("uuid"):
        sys.exit(0)
    _run(cfg, auto=True)
