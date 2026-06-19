"""Auto-run entry point used by the LaunchAgent (`python3 -m ssd_archiver.cli_auto`)."""
import logging
import sys
from pathlib import Path

from . import config as _config
from .archiver import run as _run

if __name__ == "__main__":
    _config.BASE_DIR.mkdir(parents=True, exist_ok=True)
    (_config.BASE_DIR / "logs").mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(message)s",
        handlers=[
            logging.FileHandler(_config.BASE_DIR / "logs" / "archiver.log"),
        ],
    )
    cfg = _config.load()
    if not cfg or not cfg.get("ssd", {}).get("uuid"):
        sys.exit(0)
    _run(cfg, auto=True)
