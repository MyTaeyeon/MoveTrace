"""Máy trạng thái mascot tất định (Python thuần, không Qt).

Trạng thái: idle, listening, processing, success, warning, error.

Quy tắc (cũng có trong docs/desktop-design.md):
  * ``Outcome.STARTED``   -> processing (đến khi có kết quả; an toàn: tự về idle sau ``processing_timeout_ms``).
  * ``Outcome.SUCCEEDED`` -> success, rồi idle sau ``success_ms``.
  * ``Outcome.WARNING``   -> warning, rồi idle sau ``warning_ms``.
  * ``Outcome.FAILED``    -> error,   rồi idle sau ``error_ms``.
  * Mở panel  -> listening nếu đang idle; trạng thái khác (kết quả thật) được giữ để panel hiển thị.
    Khi trạng thái tạm (success/warning/error/processing) hết hạn mà panel đang mở -> listening thay vì idle.
  * Đóng panel -> nếu đang listening thì về idle.
  Warning/error KHÔNG BAO GIỜ thành success: chỉ ``Outcome.SUCCEEDED`` mới dẫn tới success.

Hẹn giờ được tiêm qua ``schedule(ms, callback)`` để test không cần event loop; mỗi lần đổi trạng thái tăng
``generation`` nên callback cũ tự vô hiệu.
"""
from __future__ import annotations

from enum import Enum
from typing import Callable

from .events import AppEvent, Outcome


class MascotState(str, Enum):
    IDLE = "idle"
    LISTENING = "listening"
    PROCESSING = "processing"
    SUCCESS = "success"
    WARNING = "warning"
    ERROR = "error"


IDLE_MESSAGE = "Sẵn sàng. Mở cửa sổ MoveTrace để nhập ảnh bàn cờ."
LISTENING_MESSAGE = "Bạn cần gì? Chọn một thao tác bên dưới."

_OUTCOME_STATE = {Outcome.STARTED: MascotState.PROCESSING, Outcome.SUCCEEDED: MascotState.SUCCESS,
                  Outcome.WARNING: MascotState.WARNING, Outcome.FAILED: MascotState.ERROR}

Schedule = Callable[[int, Callable[[], None]], None]


class MascotController:
    def __init__(self, schedule: Schedule | None = None, *, success_ms: int = 3000, warning_ms: int = 8000,
                 error_ms: int = 8000, processing_timeout_ms: int = 10 * 60 * 1000):
        self._schedule = schedule or (lambda ms, cb: None)
        self.durations = {MascotState.SUCCESS: success_ms, MascotState.WARNING: warning_ms,
                          MascotState.ERROR: error_ms, MascotState.PROCESSING: processing_timeout_ms}
        self.state = MascotState.IDLE
        self.idle_message = IDLE_MESSAGE  # thông điệp khi rảnh (app đổi khi đang theo dõi ván)
        self.message = IDLE_MESSAGE
        self.last_event: AppEvent | None = None
        self.generation = 0
        self.panel_open = False
        self._listeners: list[Callable[[MascotState, str], None]] = []

    def subscribe(self, fn: Callable[[MascotState, str], None]) -> None:
        self._listeners.append(fn)

    def _set(self, state: MascotState, message: str) -> None:
        self.generation += 1
        self.state, self.message = state, message
        gen = self.generation
        ms = self.durations.get(state)
        if ms is not None:
            self._schedule(ms, lambda: self._expire(gen))
        for fn in list(self._listeners):
            fn(state, message)

    def _expire(self, gen: int) -> None:
        if gen != self.generation:  # trạng thái đã đổi sau khi hẹn giờ
            return
        if self.panel_open:
            self._set(MascotState.LISTENING, LISTENING_MESSAGE)
        else:
            self._set(MascotState.IDLE, self.idle_message)

    # ---- đầu vào ----
    def handle(self, event: AppEvent) -> None:
        if not isinstance(event, AppEvent):
            return
        state = _OUTCOME_STATE.get(event.outcome)
        if state is None:
            return
        self.last_event = event
        self._set(state, event.message)

    def set_idle_message(self, message: str) -> None:
        self.idle_message = message
        if self.state is MascotState.IDLE:
            self._set(MascotState.IDLE, message)

    def panel_opened(self) -> None:
        self.panel_open = True
        if self.state is MascotState.IDLE:
            self._set(MascotState.LISTENING, LISTENING_MESSAGE)

    def panel_closed(self) -> None:
        self.panel_open = False
        if self.state is MascotState.LISTENING:
            self._set(MascotState.IDLE, self.idle_message)
