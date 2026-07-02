"""Tests for ssd_archiver.disk."""
import pytest
from unittest.mock import patch, MagicMock
from ssd_archiver.disk import fmt_size, find_mount, list_external, info


# ── fmt_size ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("b,expected", [
    (0, "0.0 B"),
    (1023, "1023.0 B"),
    (1024, "1.0 KB"),
    (1024 * 1024, "1.0 MB"),
    (1024 ** 3, "1.0 GB"),
    (1024 ** 4, "1.0 TB"),
    (512, "512.0 B"),
    (1536, "1.5 KB"),
])
def test_fmt_size(b, expected):
    assert fmt_size(b) == expected


# ── find_mount ────────────────────────────────────────────────────────────────

def test_find_mount_returns_none_for_empty_uuid():
    assert find_mount("") is None


def test_find_mount_returns_none_when_diskutil_fails():
    with patch("ssd_archiver.disk._run_plist", return_value=None):
        assert find_mount("some-uuid") is None


def test_find_mount_returns_none_when_no_mount_point():
    with patch("ssd_archiver.disk._run_plist", return_value={"MountPoint": ""}):
        assert find_mount("some-uuid") is None


def test_find_mount_returns_mount_point():
    with patch("ssd_archiver.disk._run_plist",
               return_value={"MountPoint": "/Volumes/MySSD"}):
        assert find_mount("A1B2C3D4-E5F6-7890-ABCD-EF1234567890") == "/Volumes/MySSD"


# ── info ──────────────────────────────────────────────────────────────────────

def test_info_returns_none_on_failure():
    with patch("ssd_archiver.disk._run_plist", return_value=None):
        assert info("disk2") is None


def test_info_returns_plist_dict():
    plist = {"VolumeName": "MySSD", "MountPoint": "/Volumes/MySSD"}
    with patch("ssd_archiver.disk._run_plist", return_value=plist):
        result = info("disk2s1")
    assert result["VolumeName"] == "MySSD"


# ── list_external ─────────────────────────────────────────────────────────────

def _make_diskutil_list():
    return {
        "AllDisksAndPartitions": [
            {
                "DeviceIdentifier": "disk2",
                "Partitions": [
                    {"DeviceIdentifier": "disk2s1"},
                ],
            }
        ]
    }


def _make_external_info(disk_id):
    return {
        "DeviceIdentifier": disk_id,
        "RemovableMediaOrExternalDevice": True,
        "MountPoint": "/Volumes/MySSD",
        "VolumeName": "MySSD",
        "TotalSize": 500_000_000_000,
        "VolumeUUID": "AAAA-BBBB",
        "IORegistryEntryName": "Samsung T7",
        "BusProtocol": "USB",
        "DeviceLocation": "External",
    }


def test_list_external_returns_external_volumes():
    def mock_run_plist(args):
        cmd = args[0] if args else ""
        if "list" in args:
            return _make_diskutil_list()
        if "info" in args:
            disk_id = args[-1]
            return _make_external_info(disk_id)
        return None

    with patch("ssd_archiver.disk._run_plist", side_effect=mock_run_plist):
        results = list_external()

    assert len(results) >= 1
    labels = [r["label"] for r in results]
    assert "MySSD" in labels


def test_list_external_empty_when_no_disks():
    with patch("ssd_archiver.disk._run_plist", return_value=None):
        assert list_external() == []


def test_find_mount_rejects_invalid_uuid():
    with patch("ssd_archiver.disk._run_plist") as mock:
        result = find_mount("not-a-uuid")
    assert result is None
    mock.assert_not_called()


def test_find_mount_rejects_uuid_with_injection():
    with patch("ssd_archiver.disk._run_plist") as mock:
        result = find_mount("../../etc/passwd")
    assert result is None
    mock.assert_not_called()


def test_find_mount_accepts_valid_uuid_format():
    with patch("ssd_archiver.disk._run_plist",
               return_value={"MountPoint": "/Volumes/SSD"}):
        result = find_mount("A1B2C3D4-E5F6-7890-ABCD-EF1234567890")
    assert result == "/Volumes/SSD"


def test_list_external_skips_internal_volumes():
    internal_info = {
        "DeviceIdentifier": "disk1",
        "RemovableMediaOrExternalDevice": False,
        "DeviceLocation": "Internal",
        "MountPoint": "/",
    }

    def mock_run_plist(args):
        if "list" in args:
            return {"AllDisksAndPartitions": [{"DeviceIdentifier": "disk1", "Partitions": []}]}
        return internal_info

    with patch("ssd_archiver.disk._run_plist", side_effect=mock_run_plist):
        results = list_external()

    assert results == []
