"""Tests for ssd_archiver.cli — focused on security-relevant behaviour."""
import logging
import os
import stat
from pathlib import Path
from unittest.mock import patch

import pytest

import ssd_archiver.config as _config
from ssd_archiver.cli import _setup_logging


def _reset_root_logger():
    root = logging.getLogger()
    for h in root.handlers[:]:
        h.close()
        root.removeHandler(h)


def test_setup_logging_creates_restricted_log(tmp_path):
    _reset_root_logger()
    with patch.object(_config, "BASE_DIR", tmp_path):
        _setup_logging()
    log_path = tmp_path / "logs" / "archiver.log"
    assert log_path.exists()
    assert stat.S_IMODE(log_path.stat().st_mode) == 0o600
    _reset_root_logger()


def test_setup_logging_creates_restricted_dirs(tmp_path):
    _reset_root_logger()
    new_base = tmp_path / "new_base"
    with patch.object(_config, "BASE_DIR", new_base):
        _setup_logging()
    assert stat.S_IMODE(new_base.stat().st_mode) == 0o700
    assert stat.S_IMODE((new_base / "logs").stat().st_mode) == 0o700
    _reset_root_logger()
