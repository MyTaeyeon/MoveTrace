"""Chặn chạy hai instance: instance đầu lắng nghe QLocalServer; instance sau gửi "show" rồi thoát."""
from __future__ import annotations

import getpass
import hashlib

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket


def default_key() -> str:
    try:
        user = getpass.getuser()
    except Exception:
        user = "user"
    return "movetrace-desktop-" + hashlib.sha256(user.encode("utf-8", "replace")).hexdigest()[:16]


class SingleInstance(QObject):
    activate_requested = Signal()

    def __init__(self, key: str | None = None, parent: QObject | None = None):
        super().__init__(parent)
        self.key = key or default_key()
        self._server: QLocalServer | None = None

    def notify_running(self, timeout_ms: int = 500) -> bool:
        """True nếu đã có instance khác (đã gửi yêu cầu hiện cửa sổ)."""
        s = QLocalSocket()
        s.connectToServer(self.key)
        if not s.waitForConnected(timeout_ms):
            return False
        s.write(b"show\n")
        s.flush()
        s.waitForBytesWritten(timeout_ms)
        s.disconnectFromServer()
        return True

    def listen(self) -> bool:
        srv = QLocalServer(self)
        srv.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        if not srv.listen(self.key):
            QLocalServer.removeServer(self.key)  # socket mồ côi sau khi app trước bị kill
            if not srv.listen(self.key):
                return False
        srv.newConnection.connect(self._on_conn)
        self._server = srv
        return True

    def _on_conn(self) -> None:
        while self._server is not None and self._server.hasPendingConnections():
            c = self._server.nextPendingConnection()
            c.readyRead.connect(lambda c=c: self._read(c))
            c.disconnected.connect(c.deleteLater)
            if c.bytesAvailable():  # dữ liệu đến trước khi nối readyRead
                self._read(c)

    def _read(self, c: QLocalSocket) -> None:
        if bytes(c.readAll()).strip().startswith(b"show"):
            self.activate_requested.emit()

    def close(self) -> None:
        if self._server is not None:
            self._server.close()
            self._server = None
