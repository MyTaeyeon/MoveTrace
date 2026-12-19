"""Theo dõi ván qua mascot: GameController, chọn vùng, chụp, nối vào DesktopApp (engine/nhận diện giả, Qt offscreen).
KHÔNG thay cho kiểm thử trên Windows + chess.com thật."""
from __future__ import annotations

import chess
import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest

from movetrace.desktop.app import DesktopApp
from movetrace.desktop.capture import CaptureError, CaptureRegion, RegionSelection, _SelectorWindow, grab_region
from movetrace.desktop.mascot.controller import MascotState
from movetrace.desktop.mascot.events import Operation, Outcome
from movetrace.desktop.settings import DesktopSettings
from movetrace.game.session import GameSession
from movetrace.ui.recognition import ModelManager, RecognitionError
from tests.game_fakes import ScriptedPipeline, play, recognition
from tests.ui_fakes import FakeBackend

from .conftest import process, wait_until

REGION = CaptureRegion("fake", QRect(100, 100, 400, 400))


class Rig:
    """Phụ thuộc giả cho GameController: màu, vùng, ảnh chụp, nhận diện xếp hàng, engine giả."""

    def __init__(self):
        self.color = chess.WHITE
        self.region = REGION
        self.placements: list = []
        self.grab_calls = 0
        self.grab_error: Exception | None = None
        self.visible_during_grab: list[bool] = []
        self.watch = []
        self.pipe = ScriptedPipeline()
        self.session = GameSession(self.recognize, self.pipe.analyze, self.pipe.explain)

    def recognize(self, image):
        item = self.placements.pop(0)
        if isinstance(item, Exception):
            raise item
        return recognition(item.board_fen(), self.session.tracker.player)

    def grab(self, region):
        self.grab_calls += 1
        self.visible_during_grab.append(any(w.isVisible() for w in self.watch))
        if self.grab_error:
            raise self.grab_error
        return b"png-bytes"

    def options(self, sync=True):
        opts = dict(ask_color=lambda: self.color, select_region=lambda done: done(self.region), grab=self.grab,
                    capture_delay_ms=10)
        if sync:
            opts["run_async"] = lambda fn, cb: cb(fn())
        return opts


@pytest.fixture
def make(qapp, settings_file):
    made = []

    def _make(rig=None, sync=True, **kw):
        rig = rig or Rig()
        d = DesktopApp(qapp, DesktopSettings.from_file(settings_file), model=ModelManager(FakeBackend()),
                       tray_available=True, load_page=False, quit_fn=lambda: None, game_session=rig.session,
                       game_options=rig.options(sync), **kw)
        rig.watch = [d.overlay, d.panel]
        d.rig = rig
        made.append(d)
        return d
    yield _make
    for d in made:
        d.shutdown()
    process(50)


def events(d):
    return [(e.operation, e.outcome) for e in d.bridge.received]


def start_game(d, color=chess.WHITE):
    d.rig.color = color
    d.act_game_new.trigger()
    process(20)
    assert d.game.active


def capture(d, board):
    d.rig.placements.append(board)
    d.overlay.clicked.emit()
    assert wait_until(lambda: not d.game.busy, 5000)
    process(20)


# ---------------------------------------------------------------- vòng đời ván
def test_no_game_click_still_toggles_panel(make):
    d = make()
    d.overlay.show()
    d.overlay.clicked.emit()
    assert d.panel.isVisible() and d.rig.grab_calls == 0
    assert not d.panel.capture_btn.isVisible() and d.panel.game_btn.text() == "Theo dõi ván ▾"
    assert not d.act_game_capture.isEnabled() and not d.act_game_end.isEnabled()


def test_new_game_asks_color_and_region(make):
    d = make()
    start_game(d, chess.BLACK)
    assert d.game.session.tracker.player == chess.BLACK and d.game.region == REGION
    assert d.act_game_capture.isEnabled() and d.act_game_end.isEnabled()
    assert "Đang theo dõi ván" in d.controller.idle_message
    assert (Operation.ANALYSIS, Outcome.SUCCEEDED) in events(d)


def test_cancel_color_or_region_does_not_start(make):
    d = make()
    d.rig.color = None
    d.act_game_new.trigger()
    assert not d.game.active
    d.rig.color, d.rig.region = chess.WHITE, None
    d.act_game_new.trigger()
    process(20)
    assert not d.game.active and (Operation.ANALYSIS, Outcome.WARNING) in events(d)


def test_click_captures_analyzes_and_shows_report(make):
    d = make()
    d.overlay.show()
    d.window.show()
    d.window.setGeometry(QRect(900, 700, 300, 200))  # không đè lên vùng bàn cờ
    start_game(d)
    capture(d, chess.Board())
    assert d.rig.grab_calls == 1
    assert d.rig.visible_during_grab == [False]  # mascot + panel bị ẩn khi chụp
    assert d.overlay.isVisible() and d.panel.isVisible()  # hiện lại sau khi chụp; panel mở để xem kết quả
    assert d.window.isVisible()  # cửa sổ chính không đè lên vùng -> không bị ẩn
    text = d.panel.game_text.toPlainText()
    assert "Nước nên đi bây giờ" in text and d.panel.game_text.isVisible()
    assert d.controller.state is MascotState.SUCCESS
    assert (Operation.ANALYSIS, Outcome.STARTED) in events(d)
    # giải thích Phase 5 chỉ hiện khi yêu cầu
    assert "Giải thích" not in text
    d.act_game_explain.trigger()
    assert "Giải thích" in d.panel.game_text.toPlainText() and d.panel.explain_btn.text() == "Xem tóm tắt"
    d.panel.explain_btn.click()
    assert "Nước nên đi bây giờ" in d.panel.game_text.toPlainText()


def test_main_window_hidden_only_when_overlapping_region(make):
    d = make()
    start_game(d)
    d.window.show()
    d.window.setGeometry(QRect(150, 150, 300, 300))
    seen = []
    orig = d.rig.grab
    d.game._grab = lambda region: (seen.append(d.window.isVisible()), orig(region))[1]
    capture(d, chess.Board())
    assert seen == [False] and d.window.isVisible()


def test_sequence_with_review_and_chain_break(make):
    d = make()
    d.overlay.show()
    start_game(d)
    capture(d, chess.Board())
    capture(d, play("e4", "e5"))
    text = d.panel.game_text.toPlainText()
    assert "Nước suy ra được: 1. e4 (bạn), 1... e5 (đối thủ)." in text and "Nước của bạn: e4." in text
    capture(d, play("e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5"))
    text = d.panel.game_text.toPlainText()
    assert "đứt mạch" in text and "GIẢ ĐỊNH" in text
    assert d.controller.state is MascotState.WARNING


def test_errors_are_shown_not_raised(make):
    d = make()
    d.overlay.show()
    start_game(d)
    d.rig.grab_error = CaptureError("Không chụp được màn hình (hệ thống không cho phép hoặc màn hình đang khoá).")
    d.overlay.clicked.emit()
    assert wait_until(lambda: not d.game.busy)
    assert d.controller.state is MascotState.ERROR and "Không chụp được" in d.panel.game_text.toPlainText()
    assert d.overlay.isVisible()  # đã hiện lại dù lỗi
    d.rig.grab_error = RuntimeError("boom")
    d.overlay.clicked.emit()
    assert wait_until(lambda: not d.game.busy)
    assert d.controller.state is MascotState.ERROR and "RuntimeError" in d.panel.game_text.toPlainText()
    d.rig.grab_error = None
    capture(d, RecognitionError("model_error", "Model gặp lỗi khi nhận diện ảnh này; không có kết quả."))
    assert d.controller.state is MascotState.ERROR and "Model gặp lỗi" in d.panel.game_text.toPlainText()
    assert d.game.active  # ván vẫn tiếp tục


def test_capture_while_busy_is_ignored_and_threaded_run_returns_to_gui(make):
    d = make(sync=False)
    d.overlay.show()
    start_game(d)
    d.rig.placements.append(chess.Board())
    assert d.game.capture() is True
    assert d.game.capture() is False  # đang bận
    assert wait_until(lambda: not d.game.busy, 10000)
    assert d.rig.grab_calls == 1 and d.game.last_report.status == "ok"
    assert "Nước nên đi" in d.panel.game_text.toPlainText()


def test_capture_without_game_warns(make):
    d = make()
    d.overlay.show()
    assert d.game.capture() is False
    process(20)
    assert (Operation.ANALYSIS, Outcome.WARNING) in events(d)


def test_end_game_and_reselect_region(make):
    d = make()
    start_game(d)
    capture(d, chess.Board())
    new = CaptureRegion("fake", QRect(0, 0, 300, 300))
    d.rig.region = new
    d.act_game_region.trigger()
    assert d.game.region == new and d.game.active
    d.rig.region = None  # hủy chọn lại -> giữ vùng cũ
    d.act_game_region.trigger()
    assert d.game.region == new
    d.act_game_end.trigger()
    assert not d.game.active and d.game.last_report is None and not d.panel.game_text.isVisible()
    assert not d.act_game_capture.isEnabled()
    d.overlay.show()
    d.overlay.clicked.emit()  # hết ván: nhấp mascot lại mở/đóng panel
    assert d.rig.grab_calls == 1


def test_right_click_opens_game_menu(make):
    d = make()
    d.overlay.show()
    got = []
    d.overlay.context_requested.connect(got.append)
    QTest.mouseClick(d.overlay, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, QPoint(10, 10))
    process(20)
    assert got and d.game_menu.isVisible()
    d.game_menu.hide()
    names = [a.text() for a in d.game_menu.actions() if a.text()]
    assert names == ["Phân tích lượt này", "Xem giải thích", "Theo dõi ván mới…", "Chọn lại vùng bàn cờ…", "Kết thúc ván"]


def test_shutdown_during_capture_is_safe(make):
    d = make()
    start_game(d)
    d.rig.placements.append(chess.Board())
    d.game.capture_delay_ms = 200
    d.overlay.show()
    d.game.capture()
    d.shutdown()
    process(300)  # hẹn giờ chụp chạy sau khi đóng: không lỗi


# ---------------------------------------------------------------- chọn vùng / chụp (Qt thật, offscreen)
def test_selector_drag_returns_global_rect(qapp):
    scr = QGuiApplication.primaryScreen()
    w = _SelectorWindow(scr)
    w.show()
    got = []
    w.done.connect(got.append)
    QTest.mousePress(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(10, 20))
    QTest.mouseMove(w, QPoint(200, 220))
    QTest.mouseRelease(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(210, 230))
    assert got and got[0] == QRect(QPoint(10, 20), QPoint(210, 230)).translated(w.geometry().topLeft())
    w.close()


def test_selector_ignores_tiny_drag_and_cancels_on_escape(qapp):
    w = _SelectorWindow(QGuiApplication.primaryScreen())
    w.show()
    got = []
    w.done.connect(got.append)
    QTest.mouseClick(w, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(50, 50))
    assert got == []
    QTest.keyClick(w, Qt.Key.Key_Escape)
    assert got == [None]
    w.close()


def test_region_selection_finishes_once_and_closes_all(qapp):
    sel = RegionSelection()
    out = []
    sel.finished.connect(out.append)
    sel.start()
    assert sel.windows and all(w.isVisible() for w in sel.windows)
    win = sel.windows[0]
    win.done.emit(QRect(5, 5, 100, 100))
    win.done.emit(None)
    assert len(out) == 1 and out[0].rect == QRect(5, 5, 100, 100) and out[0].screen_name == win.screen_name
    assert sel.windows == []


def test_grab_region_returns_png_or_clear_error(qapp):
    scr = QGuiApplication.primaryScreen()
    region = CaptureRegion(scr.name(), QRect(scr.geometry().topLeft() + QPoint(0, 0), scr.geometry().size()) .adjusted(0, 0, -10, -10))
    try:
        data = grab_region(region)
    except CaptureError as e:
        assert str(e)  # nền tảng offscreen có thể không hỗ trợ chụp: lỗi rõ ràng, không sập
    else:
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
    with pytest.raises(CaptureError):
        grab_region(CaptureRegion("none", QRect(-100000, -100000, 50, 50)))
