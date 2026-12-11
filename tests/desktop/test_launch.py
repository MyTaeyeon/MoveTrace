"""Khởi chạy entry point thật trong tiến trình con (self-test) — Linux offscreen; KHÔNG thay smoke test Windows."""
from __future__ import annotations

import json
import os
import subprocess
import sys


def test_entry_point_self_test(tmp_path):
    report = tmp_path / "report.json"
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    r = subprocess.run([sys.executable, "-m", "movetrace.desktop", "--self-test", "40",
                        "--settings-file", str(tmp_path / "s.ini"), "--self-test-report", str(report)],
                       env=env, capture_output=True, text=True, timeout=90)
    data = json.loads(report.read_text(encoding="utf-8"))
    assert r.returncode == 0, (r.stdout[-2000:], r.stderr[-2000:])
    assert data["ok"] and data["page_loaded"] and data["ui_ready"] and data["mascot_asset"] == "movetrace-pawn"
    assert data["frozen"] is False and data["registry_rejected"] == {}


def test_help_does_not_need_display():
    r = subprocess.run([sys.executable, "-m", "movetrace.desktop", "--help"], capture_output=True, text=True, timeout=60,
                       env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    assert r.returncode == 0 and "movetrace-desktop" in r.stdout
