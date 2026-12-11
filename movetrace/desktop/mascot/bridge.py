"""Cầu sự kiện Qt: nhận ``AppEvent``/quan sát server từ BẤT KỲ thread nào, chuyển về thread GUI rồi giao controller.

Đây là adapter hẹp duy nhất giữa ứng dụng và mascot: mascot không biết engine, HTTP hay Web UI.
"""
from __future__ import annotations

from PySide6.QtCore import QObject, Qt, Signal

from .controller import MascotController
from .events import AppEvent, from_server_event


class EventBridge(QObject):
    event = Signal(object)  # AppEvent

    def __init__(self, controller: MascotController, parent: QObject | None = None):
        super().__init__(parent)
        self.controller = controller
        self.received: list[AppEvent] = []  # nhật ký ngắn (để chẩn đoán/test), giới hạn 50
        self.event.connect(self._deliver, Qt.ConnectionType.QueuedConnection)

    def publish(self, ev: AppEvent) -> None:
        """Thread-safe."""
        if isinstance(ev, AppEvent):
            self.event.emit(ev)

    def server_observer(self, raw: dict) -> None:
        """Truyền vào ``UIServer(observer=...)``; chạy trên thread của request HTTP."""
        ev = from_server_event(raw)
        if ev is not None:
            self.event.emit(ev)

    def _deliver(self, ev: AppEvent) -> None:
        self.received.append(ev)
        del self.received[:-50]
        self.controller.handle(ev)
