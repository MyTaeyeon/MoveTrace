"""Theo dõi ván qua mascot (Qt glue). Logic ván nằm trong ``movetrace.game`` (Python thuần, test không cần Qt).

Luồng một lượt (chỉ khi người dùng bấm mascot / nút "Phân tích lượt này"; không chụp định kỳ, không thao tác trên trang):
  1. Ẩn mascot, panel và cửa sổ MoveTrace nếu nó đè lên vùng bàn cờ; chờ ``capture_delay_ms`` để hệ thống vẽ lại màn hình.
  2. Chụp vùng đã chọn (PNG trong bộ nhớ), hiện lại các cửa sổ vừa ẩn.
  3. Thread nền: nhận diện (model dùng chung với Web UI) -> suy ra nước -> nhận xét -> phân tích/giải thích (Stockfish).
  4. Kết quả quay về thread GUI: panel hiển thị, mascot đổi trạng thái theo ``AppEvent(ANALYSIS, …)``.
Mọi lỗi (chụp, nhận diện, Stockfish…) trở thành thông báo; app không sập. Dữ liệu không rời khỏi máy.
"""
from __future__ import annotations

import threading
from typing import Callable

import chess
from PySide6.QtCore import QObject, QRect, Qt, QTimer, Signal
from PySide6.QtWidgets import QMessageBox, QWidget

from movetrace.game.report import explanation_text, summary_text
from movetrace.game.session import GameSession, TurnReport
from movetrace.game.tracker import color_name

from .capture import CaptureError, CaptureRegion, RegionSelection, grab_region
from .mascot.events import AppEvent, Operation, Outcome

MODEL_WAIT_S = 900      # chờ tối đa (giây) model nhận diện sẵn sàng (lần đầu phải tải ~170 MB)
CAPTURE_DELAY_MS = 250  # [Mặc định Dev] chờ hệ thống vẽ lại sau khi ẩn cửa sổ (Windows DWM)

_OUTCOME = {"ok": Outcome.SUCCEEDED, "warning": Outcome.WARNING, "error": Outcome.FAILED}


def ask_color_dialog() -> chess.Color | None:
    box = QMessageBox()
    box.setWindowTitle("MoveTrace — ván mới")
    box.setText("Bạn cầm quân nào trong ván này?")
    box.setInformativeText("MoveTrace coi quân của bạn ở phía dưới bàn cờ (mặc định của chess.com). "
                           "Ván được coi là bắt đầu từ thế cờ chuẩn.")
    box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
    white = box.addButton("Trắng", QMessageBox.ButtonRole.AcceptRole)
    black = box.addButton("Đen", QMessageBox.ButtonRole.AcceptRole)
    box.addButton("Hủy", QMessageBox.ButtonRole.RejectRole)
    box.exec()
    clicked = box.clickedButton()
    return chess.WHITE if clicked is white else chess.BLACK if clicked is black else None


def build_session(model_manager, engine_path: str | None, publish: Callable[[AppEvent], None]) -> GameSession:
    """Session thật: nhận diện bằng ModelManager dùng chung với Web UI (D-037), phân tích/giải thích bằng
    ``movetrace.app.analyze``/``explain`` (không đổi). Gọi trên thread nền."""
    from movetrace import app as core
    from movetrace.engine import EngineConfig
    from movetrace.ui.recognition import RecognitionError

    cfg = EngineConfig(path=engine_path)

    def recognize(image: bytes) -> dict:
        if model_manager.state != "ready":
            publish(AppEvent(Operation.MODEL, Outcome.STARTED,
                             "Đang chuẩn bị model nhận diện (lần đầu có thể phải tải khoảng 170 MB)…"))
            model_manager.ensure_started()
            model_manager.wait(MODEL_WAIT_S)
        if model_manager.state != "ready":
            err = model_manager.status().get("error") or {}
            raise RecognitionError(err.get("code") or "model_not_ready",
                                   err.get("message") or "Model nhận diện chưa sẵn sàng; hãy thử lại sau.")
        publish(AppEvent(Operation.ANALYSIS, Outcome.STARTED, "Đang nhận diện bàn cờ và phân tích…"))
        return model_manager.recognize(image)

    return GameSession(recognize, lambda fen: core.analyze(fen, cfg), lambda fen: core.explain(fen, cfg))


class _Relay(QObject):
    done = Signal(object, object)  # callback, kết quả


class GameController(QObject):
    changed = Signal()            # active/busy/region/báo cáo đổi -> cập nhật giao diện
    report_ready = Signal(object)  # TurnReport

    def __init__(self, session: GameSession, publish: Callable[[AppEvent], None],
                 windows: Callable[[], list[tuple[QWidget, bool]]], *, ask_color: Callable[[], chess.Color | None] | None = None,
                 select_region: Callable[[Callable[[CaptureRegion | None], None]], None] | None = None,
                 grab: Callable[[CaptureRegion], bytes] | None = None, run_async=None,
                 capture_delay_ms: int = CAPTURE_DELAY_MS, parent: QObject | None = None):
        super().__init__(parent)
        self.session = session
        self._publish = publish
        self._windows = windows
        self._ask_color = ask_color or ask_color_dialog
        self._select_region = select_region or self._select_region_overlay
        self._grab = grab or grab_region
        self._run_async = run_async or self._thread_run
        self.capture_delay_ms = capture_delay_ms
        self.region: CaptureRegion | None = None
        self.busy = False
        self.selecting = False
        self.closed = False
        self.last_report: TurnReport | None = None
        self._selection: RegionSelection | None = None
        self._relay = _Relay(self)
        self._relay.done.connect(lambda cb, res: cb(res), Qt.ConnectionType.QueuedConnection)

    # ---- trạng thái ----
    @property
    def active(self) -> bool:
        return self.session.active

    def summary(self) -> str | None:
        return summary_text(self.last_report) if self.last_report is not None else None

    def explanation(self) -> str:
        return explanation_text(self.last_report)

    def _event(self, outcome: Outcome, message: str) -> None:
        self._publish(AppEvent(Operation.ANALYSIS, outcome, message))

    # ---- ẩn/hiện cửa sổ quanh lúc chụp/chọn vùng ----
    def _hide_windows(self, region: QRect | None) -> list[QWidget]:
        """``windows()`` trả [(cửa sổ, chỉ_ẩn_khi_đè_lên_vùng)]; mascot/panel luôn ẩn, cửa sổ chính chỉ ẩn khi đè lên."""
        hidden = []
        for w, only_if_overlapping in self._windows():
            if w is None or not w.isVisible():
                continue
            if region is not None and only_if_overlapping and not w.frameGeometry().intersects(region):
                continue  # không đè lên bàn cờ: để nguyên
            w.hide()
            hidden.append(w)
        return hidden

    @staticmethod
    def _restore(hidden: list[QWidget]) -> None:
        for w in hidden:
            w.show()

    # ---- ván ----
    def new_game(self) -> None:
        if self.busy or self.selecting:
            return
        color = self._ask_color()
        if color is None:
            return

        def done(region: CaptureRegion | None):
            if region is not None:
                self.region = region
            if self.region is None:
                self._event(Outcome.WARNING, "Chưa chọn vùng bàn cờ nên chưa bắt đầu theo dõi ván.")
                self.changed.emit()
                return
            self.session.start(color)
            self.last_report = None
            self._event(Outcome.SUCCEEDED, f"Bắt đầu theo dõi ván: bạn cầm {color_name(color)}. "
                                           "Bấm mascot vào lượt của bạn (sau khi bot đi).")
            self.changed.emit()
        self._begin_selection(done)

    def reselect_region(self) -> None:
        if self.busy or self.selecting:
            return

        def done(region: CaptureRegion | None):
            if region is not None:
                self.region = region
                self._event(Outcome.SUCCEEDED, "Đã chọn lại vùng bàn cờ.")
            self.changed.emit()
        self._begin_selection(done)

    def end_game(self) -> None:
        if self.busy:
            return
        if self.session.active:
            self.session.end()
            self.last_report = None
            self._event(Outcome.SUCCEEDED, "Đã kết thúc theo dõi ván.")
        self.changed.emit()

    def _begin_selection(self, done: Callable[[CaptureRegion | None], None]) -> None:
        self.selecting = True
        hidden = self._hide_windows(None)

        def finish(region):
            self.selecting = False
            self._restore(hidden)
            if not self.closed:
                done(region)
        self._select_region(finish)

    def _select_region_overlay(self, done: Callable[[CaptureRegion | None], None]) -> None:
        sel = RegionSelection(self)
        self._selection = sel
        sel.finished.connect(lambda region: (setattr(self, "_selection", None), done(region)))
        sel.start()

    # ---- một lượt ----
    def capture(self) -> bool:
        """Chụp + phân tích. False nếu không bắt đầu được (chưa có ván/vùng, đang bận)."""
        if self.closed or self.busy or self.selecting:
            return False
        if not self.session.active or self.region is None:
            self._event(Outcome.WARNING, "Chưa theo dõi ván nào. Chọn “Theo dõi ván mới” trước.")
            return False
        self.busy = True
        self.changed.emit()
        region = self.region
        hidden = self._hide_windows(region.rect)
        QTimer.singleShot(self.capture_delay_ms if hidden else 0, self, lambda: self._grab_now(region, hidden))
        return True

    def _grab_now(self, region: CaptureRegion, hidden: list[QWidget]) -> None:
        try:
            image = self._grab(region)
        except CaptureError as e:
            self._restore(hidden)
            return self._finish(TurnReport("error", str(e), stage="capture"))
        except Exception as e:
            self._restore(hidden)
            return self._finish(TurnReport("error", f"Không chụp được màn hình ({type(e).__name__}).", stage="capture"))
        self._restore(hidden)
        self._event(Outcome.STARTED, "Đang nhận diện bàn cờ và phân tích…")
        self._run_async(lambda: self.session.process_capture(image), self._finish)

    def _finish(self, rep: TurnReport) -> None:
        self.busy = False
        if self.closed:
            return
        self.last_report = rep
        self._event(_OUTCOME.get(rep.status, Outcome.FAILED), rep.message)
        self.report_ready.emit(rep)
        self.changed.emit()

    def _thread_run(self, fn, callback) -> None:
        def work():
            try:
                res = fn()
            except Exception as e:  # process_capture không ném, nhưng phòng hờ
                res = TurnReport("error", f"Lỗi không mong muốn ({type(e).__name__}).", stage="internal")
            self._relay.done.emit(callback, res)
        threading.Thread(target=work, name="movetrace-game-turn", daemon=True).start()

    def shutdown(self) -> None:
        self.closed = True
        if self._selection is not None:
            self._selection.close()
            self._selection = None
