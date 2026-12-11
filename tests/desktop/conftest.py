"""Fixture cho test desktop. Cần PySide6 (extra [desktop]); thiếu -> cả thư mục bị skip.
Chạy headless bằng nền tảng Qt ``offscreen`` (không cần màn hình). KHÔNG thay cho smoke test trên Windows thật."""
from __future__ import annotations

import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform.startswith("linux") and hasattr(os, "geteuid") and os.geteuid() == 0:
    os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")  # Chromium từ chối sandbox khi chạy bằng root (container)

pytest.importorskip("PySide6.QtWidgets", reason="cần PySide6: pip install -e .[desktop]")
pytest.importorskip("PySide6.QtWebEngineWidgets", reason="cần PySide6 QtWebEngine")


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtCore import QCoreApplication, Qt
    from PySide6.QtWidgets import QApplication

    import movetrace.desktop.app  # noqa: F401  (import QtWebEngineWidgets trước khi tạo QApplication)
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication.instance() or QApplication(["movetrace-desktop-tests"])
    yield app


def process(ms: int = 0):
    """Chạy event loop ``ms`` mili giây (giao tín hiệu queued, timer)."""
    from PySide6.QtCore import QDeadlineTimer, QEventLoop
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if ms <= 0:
        app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents)
        return
    dl = QDeadlineTimer(ms)
    while not dl.hasExpired():
        app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 20)


def wait_until(pred, timeout_ms: int = 5000) -> bool:
    from PySide6.QtCore import QDeadlineTimer
    dl = QDeadlineTimer(timeout_ms)
    while not dl.hasExpired():
        if pred():
            return True
        process(20)
    return bool(pred())


@pytest.fixture
def settings_file(tmp_path):
    return str(tmp_path / "desktop.ini")


# Mascot cá nhân (local_assets/, ngoài git) không được ảnh hưởng kết quả test.
os.environ["MOVETRACE_LOCAL_MASCOT"] = "0"
