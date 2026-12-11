"""Cài đặt desktop (QSettings dạng INI tạm)."""
from __future__ import annotations

import pytest
from PySide6.QtCore import QPoint, QSettings

from movetrace.desktop.settings import CLOSE_EXIT, CLOSE_HIDE, SETTINGS_VERSION, DesktopSettings


def test_defaults(qapp, settings_file):
    d = DesktopSettings.from_file(settings_file).load()
    assert d.mascot_enabled is True and d.mascot_id is None and d.mascot_pos is None and d.close_behavior == CLOSE_HIDE


def test_roundtrip(qapp, settings_file):
    s = DesktopSettings.from_file(settings_file)
    s.set_mascot_enabled(False); s.set_mascot_id("movetrace-pawn"); s.set_mascot_pos(QPoint(-50, 300))
    s.set_close_behavior(CLOSE_EXIT)
    d = DesktopSettings.from_file(settings_file).load()
    assert (d.mascot_enabled, d.mascot_id, d.mascot_pos, d.close_behavior) == (False, "movetrace-pawn", QPoint(-50, 300), CLOSE_EXIT)
    s.set_mascot_pos(None)
    assert DesktopSettings.from_file(settings_file).load().mascot_pos is None


def test_invalid_close_behavior_rejected(qapp, settings_file):
    with pytest.raises(ValueError):
        DesktopSettings.from_file(settings_file).set_close_behavior("explode")


@pytest.mark.parametrize("key,value", [("mascot/enabled", "maybe"), ("mascot/enabled", 7), ("mascot/id", ""),
                                       ("mascot/id", "x" * 100), ("mascot/pos", "abc"), ("mascot/pos", "1,2,3"),
                                       ("mascot/pos", "9999999,1"), ("window/close_behavior", "explode")])
def test_malformed_values_fall_back(qapp, settings_file, key, value):
    q = QSettings(settings_file, QSettings.Format.IniFormat)
    q.setValue("settings_version", SETTINGS_VERSION)
    q.setValue(key, value); q.sync()
    d = DesktopSettings.from_file(settings_file).load()
    assert d.mascot_enabled is True and d.mascot_id is None and d.mascot_pos is None and d.close_behavior == CLOSE_HIDE


def test_corrupt_file(qapp, tmp_path):
    p = tmp_path / "bad.ini"
    p.write_bytes(b"\x00\xff[[[garbage\nmascot/pos=\xff\xfe\n")
    d = DesktopSettings.from_file(str(p)).load()
    assert d.close_behavior == CLOSE_HIDE and d.mascot_pos is None


def test_outdated_version_drops_unknown_keys_keeps_valid(qapp, settings_file):
    q = QSettings(settings_file, QSettings.Format.IniFormat)
    q.setValue("settings_version", 0)
    q.setValue("legacy/secret", "x"); q.setValue("mascot/enabled", "false"); q.sync()
    s = DesktopSettings.from_file(settings_file)
    assert "legacy/secret" not in s.q.allKeys()
    assert int(s.q.value("settings_version")) == SETTINGS_VERSION
    assert s.load().mascot_enabled is False


def test_only_known_keys_written(qapp, settings_file):
    s = DesktopSettings.from_file(settings_file)
    s.set_mascot_enabled(True); s.set_mascot_id("a"); s.set_mascot_pos(QPoint(1, 2)); s.set_close_behavior(CLOSE_HIDE)
    assert set(s.q.allKeys()) == {"settings_version", "mascot/enabled", "mascot/id", "mascot/pos", "window/close_behavior"}
