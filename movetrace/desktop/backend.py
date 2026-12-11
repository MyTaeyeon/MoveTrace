"""Chạy Web UI server hiện có (``movetrace.ui.server.UIServer``) trong một thread nền của tiến trình desktop.

Không sửa lõi: chỉ dùng tham số ``observer`` (tùy chọn) để mascot nhận sự kiện. Bind 127.0.0.1, cổng ngẫu nhiên.
"""
from __future__ import annotations

import threading

from movetrace.ui.server import HOST, UIServer


class EmbeddedServer:
    def __init__(self, observer=None, model=None, port: int = 0):
        self._srv = UIServer(port, model=model, observer=observer)
        self._thread: threading.Thread | None = None

    @property
    def url(self) -> str:
        return f"http://{HOST}:{self._srv.server_address[1]}/"

    @property
    def server(self) -> UIServer:
        return self._srv

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._srv.serve_forever, kwargs={"poll_interval": 0.2},
                                            name="movetrace-ui-server", daemon=True)
            self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        t, self._thread = self._thread, None
        if t is not None:
            self._srv.shutdown()
            t.join(timeout)
        self._srv.server_close()

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()
