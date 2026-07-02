"""Tests for ssd_archiver.config."""
import json
import stat
import pytest
from pathlib import Path
from unittest.mock import patch

import ssd_archiver.config as _config


def test_load_returns_empty_when_missing(tmp_path):
    with patch.object(_config, "CONFIG_PATH", tmp_path / "config.json"):
        result = _config.load()
    assert result == {}


def test_load_reads_existing_config(tmp_path):
    cfg_path = tmp_path / "config.json"
    data = {"ssd": {"uuid": "1234"}, "source_dirs": ["/tmp"]}
    cfg_path.write_text(json.dumps(data))
    with patch.object(_config, "CONFIG_PATH", cfg_path):
        result = _config.load()
    assert result["ssd"]["uuid"] == "1234"
    assert result["source_dirs"] == ["/tmp"]


def test_save_creates_file(tmp_path):
    cfg_path = tmp_path / "config.json"
    with patch.object(_config, "CONFIG_PATH", cfg_path), \
         patch.object(_config, "BASE_DIR", tmp_path):
        _config.save({"key": "value"})
    assert cfg_path.exists()
    assert json.loads(cfg_path.read_text()) == {"key": "value"}


def test_save_creates_base_dir(tmp_path):
    new_base = tmp_path / "new_dir"
    cfg_path = new_base / "config.json"
    with patch.object(_config, "CONFIG_PATH", cfg_path), \
         patch.object(_config, "BASE_DIR", new_base):
        _config.save({"x": 1})
    assert new_base.exists()
    assert cfg_path.exists()


def test_save_then_load_roundtrip(tmp_path):
    cfg_path = tmp_path / "config.json"
    original = {"ssd": {"uuid": "abc"}, "inactivity_days": 14}
    with patch.object(_config, "CONFIG_PATH", cfg_path), \
         patch.object(_config, "BASE_DIR", tmp_path):
        _config.save(original)
        result = _config.load()
    assert result == original


def test_default_config_has_required_keys():
    cfg = _config.DEFAULT_CONFIG
    assert "ssd" in cfg
    assert "source_dirs" in cfg
    assert "exclusions" in cfg
    assert "inactivity_days" in cfg


def test_default_exclusions_not_empty():
    assert len(_config.DEFAULT_EXCLUSIONS) > 0
    assert "node_modules" in _config.DEFAULT_EXCLUSIONS
    assert ".git" in _config.DEFAULT_EXCLUSIONS


def test_default_inactivity_days():
    assert _config.DEFAULT_CONFIG["inactivity_days"] == 7


def test_save_file_permissions(tmp_path):
    cfg_path = tmp_path / "config.json"
    with patch.object(_config, "CONFIG_PATH", cfg_path), \
         patch.object(_config, "BASE_DIR", tmp_path):
        _config.save({"key": "value"})
    assert stat.S_IMODE(cfg_path.stat().st_mode) == 0o600


def test_load_corrupted_config(tmp_path):
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text("not valid json {{{{")
    with patch.object(_config, "CONFIG_PATH", cfg_path):
        result = _config.load()
    assert result == {}


def test_load_handles_oserror(tmp_path):
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text("{}")
    cfg_path.chmod(0o000)
    with patch.object(_config, "CONFIG_PATH", cfg_path):
        result = _config.load()
    assert result == {}
    cfg_path.chmod(0o644)  # restore so tmp_path cleanup works
