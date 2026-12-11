"""System tray (QSystemTrayIcon). Nếu hệ thống không có khay, ``available`` = False và app vẫn chạy được
(chính sách đóng cửa sổ trong ``app.DesktopApp`` tính đến điều này)."""
from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon


class Tray(QObject):
    toggle_window = Signal()
    toggle_mascot = Signal()
    open_settings = Signal()
    exit_requested = Signal()

    def __init__(self, icon: QIcon, available: bool | None = None, parent: QObject | None = None):
        super().__init__(parent)
        self.available = QSystemTrayIcon.isSystemTrayAvailable() if available is None else bool(available)
        self.menu = QMenu()
        self.act_window = QAction("Hiện cửa sổ MoveTrace", self.menu)
        self.act_mascot = QAction("Hiện mascot", self.menu)
        self.act_settings = QAction("Cài đặt mascot…", self.menu)
        self.act_exit = QAction("Thoát", self.menu)
        self.act_window.triggered.connect(self.toggle_window)
        self.act_mascot.triggered.connect(self.toggle_mascot)
        self.act_settings.triggered.connect(self.open_settings)
        self.act_exit.triggered.connect(self.exit_requested)
        for a in (self.act_window, self.act_mascot, self.act_settings, None, self.act_exit):
            self.menu.addSeparator() if a is None else self.menu.addAction(a)
        self.icon = QSystemTrayIcon(icon, self)
        self.icon.setToolTip("MoveTrace")
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self._activated)

    def _activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.toggle_window.emit()

    def show(self) -> None:
        if self.available:
            self.icon.show()

    def hide(self) -> None:
        self.icon.hide()

    def update_labels(self, window_visible: bool, mascot_visible: bool) -> None:
        self.act_window.setText("Ẩn cửa sổ MoveTrace" if window_visible else "Hiện cửa sổ MoveTrace")
        self.act_mascot.setText("Ẩn mascot" if mascot_visible else "Hiện mascot")

    def notify(self, title: str, text: str) -> None:
        if self.available and self.icon.isVisible() and QSystemTrayIcon.supportsMessages():
            self.icon.showMessage(title, text, QSystemTrayIcon.MessageIcon.Information, 4000)

    def dispose(self) -> None:
        self.icon.hide()
        self.menu.deleteLater()
