"""Vòng đời ứng dụng desktop MoveTrace và entry point ``movetrace-desktop``.

Chính sách vòng đời (cũng trong docs/desktop-design.md):
  * App KHÔNG thoát khi cửa sổ cuối cùng đóng (``quitOnLastWindowClosed = False``); chỉ thoát qua ``quit()``:
    menu "Thoát" ở khay, menu "MoveTrace > Thoát MoveTrace" (Ctrl+Q), hoặc chính sách đóng cửa sổ = exit.
  * Đóng cửa sổ chính, chính sách ``hide`` (mặc định): ẩn cửa sổ NẾU còn đường quay lại (khay hệ thống có sẵn,
    hoặc mascot đang hiện); nếu không còn gì hiển thị -> thoát (không để tiến trình chạy ngầm vô hình).
    Chính sách ``exit``: thoát app (đóng cả mascot).
  * Bất kỳ thao tác ẩn nào khiến không còn cửa sổ/mascot/khay -> cửa sổ chính được hiện lại.
  * ``quit()`` -> ``shutdown()`` (idempotent): đóng panel, mascot, khay, cửa sổ, dừng server nội bộ, giải phóng khoá
    single-instance. Web UI không gọi Stockfish; chỉ tính năng theo dõi ván (``game_controller``) chạy Stockfish khi
    người dùng bấm mascot, mỗi lần phân tích một tiến trình và đóng ngay khi xong (``StockfishAdapter``).
  * Theo dõi ván (D-039): khi đang theo dõi một ván, nhấp mascot = chụp vùng bàn cờ + phân tích; chuột phải mascot hoặc
    nút "Ván cờ ▾" trên panel = menu ván (theo dõi ván mới, phân tích lượt này, xem giải thích, chọn lại vùng, kết thúc).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

IS_FROZEN = bool(getattr(sys, "frozen", False))  # True khi chạy từ bản đóng gói PyInstaller


def _fix_std_streams() -> None:
    # Bản đóng gói --windowed không có console: sys.stdout/stderr = None -> print() của thư viện sẽ lỗi.
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))


_fix_std_streams()

from PySide6.QtCore import QCoreApplication, QObject, QPoint, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QAction, QIcon  # noqa: E402
import PySide6.QtWebEngineWidgets  # noqa: E402,F401  (phải import trước khi tạo QApplication)
from PySide6.QtWidgets import QApplication, QMenu  # noqa: E402

from .backend import EmbeddedServer  # noqa: E402
from .game_controller import GameController, build_session  # noqa: E402
from .main_window import MainWindow  # noqa: E402
from .mascot.assets import MascotRegistry, load_app_registry  # noqa: E402
from .mascot.bridge import EventBridge  # noqa: E402
from .mascot.controller import IDLE_MESSAGE, MascotController  # noqa: E402
from .mascot.events import AppEvent, Operation, Outcome  # noqa: E402
from .mascot.overlay import MascotOverlay  # noqa: E402
from .mascot.panel import MascotPanel  # noqa: E402
from .settings import CLOSE_EXIT, DesktopSettings  # noqa: E402
from .single_instance import SingleInstance  # noqa: E402
from .tray import Tray  # noqa: E402


def resource_path(*parts: str) -> Path:
    return Path(__file__).resolve().parent.joinpath(*parts)


def app_icon() -> QIcon:
    p = resource_path("resources", "app.png")
    return QIcon(str(p)) if p.is_file() else QIcon()


class DesktopApp(QObject):
    def __init__(self, qapp: QApplication, settings: DesktopSettings, *, registry: MascotRegistry | None = None,
                 model=None, tray_available: bool | None = None, mascot_override: bool | None = None,
                 load_page: bool = True, quit_fn=None, engine_path: str | None = None, game_session=None,
                 game_options: dict | None = None):
        super().__init__()
        self.qapp = qapp
        self._quit_fn = quit_fn or qapp.quit
        self.settings = settings
        self.cfg = settings.load()
        self.registry = registry if registry is not None else load_app_registry()
        self.quitting = False
        self._closed = False
        self._tray_hint_shown = False
        qapp.setQuitOnLastWindowClosed(False)

        self.controller = MascotController(self._schedule)
        self.bridge = EventBridge(self.controller, self)
        self.server = EmbeddedServer(observer=self.bridge.server_observer, model=model)
        self.server.start()

        self.window = MainWindow(self.server.url, close_handler=self.handle_main_close)
        self.window.setWindowIcon(app_icon())
        self.window.page_loaded.connect(self._on_page_loaded)
        self.window.act_mascot.toggled.connect(lambda on: self.set_mascot_visible(on))
        self.window.act_settings.triggered.connect(self.open_settings)
        self.window.act_exit.triggered.connect(self.quit)

        asset = self.registry.get(self.cfg.mascot_id)
        self.overlay = MascotOverlay(asset)
        self.overlay.clicked.connect(self.on_mascot_clicked)
        self.overlay.context_requested.connect(lambda pos: self.game_menu.popup(pos))
        self.overlay.moved.connect(self._on_mascot_moved)
        self.panel = MascotPanel()
        self.panel.open_main_requested.connect(self._panel_open_main)
        self.panel.hide_mascot_requested.connect(lambda: self.set_mascot_visible(False))
        self.panel.close_requested.connect(self.close_panel)
        self.controller.subscribe(self._on_state)
        self._on_state(self.controller.state, self.controller.message)
        self._init_game(engine_path, game_session, game_options or {})

        self.tray = Tray(app_icon(), tray_available, self)
        self.tray.toggle_window.connect(self.toggle_main)
        self.tray.toggle_mascot.connect(self.toggle_mascot)
        self.tray.open_settings.connect(self.open_settings)
        self.tray.exit_requested.connect(self.quit)
        self.tray.show()

        self.overlay.place(self.cfg.mascot_pos)
        enabled = self.cfg.mascot_enabled if mascot_override is None else mascot_override
        self.set_mascot_visible(enabled, persist=False)
        qapp.aboutToQuit.connect(self.shutdown)
        if load_page:
            self.window.load()

    # ---- theo dõi ván (D-039) ----
    def _init_game(self, engine_path, session, options: dict) -> None:
        if session is None:
            session = build_session(self.server.server.model, engine_path, self.bridge.publish)
        self.game = GameController(session, self.bridge.publish, self._game_windows, parent=self, **options)
        m = self.game_menu = QMenu()
        self.act_game_new = QAction("Theo dõi ván mới…", m)
        self.act_game_capture = QAction("Phân tích lượt này", m)
        self.act_game_explain = QAction("Xem giải thích", m)
        self.act_game_region = QAction("Chọn lại vùng bàn cờ…", m)
        self.act_game_end = QAction("Kết thúc ván", m)
        self.act_game_new.triggered.connect(self.game.new_game)
        self.act_game_capture.triggered.connect(self.game_capture)
        self.act_game_explain.triggered.connect(self.show_game_explanation)
        self.act_game_region.triggered.connect(self.game.reselect_region)
        self.act_game_end.triggered.connect(self.game.end_game)
        for a in (self.act_game_capture, self.act_game_explain, None, self.act_game_new, self.act_game_region,
                  self.act_game_end):
            m.addSeparator() if a is None else m.addAction(a)
        self.panel.set_game_menu(m)
        self.panel.capture_requested.connect(self.game_capture)
        self.game.report_ready.connect(self._on_game_report)
        self.game.changed.connect(self._on_game_changed)
        self._on_game_changed()

    def _game_windows(self):
        return [(self.overlay, False), (self.panel, False), (self.window, True)]

    def _on_game_changed(self) -> None:
        g = self.game
        active, busy = g.active, g.busy or g.selecting
        self.act_game_capture.setEnabled(active and not busy)
        self.act_game_explain.setEnabled(g.last_report is not None)
        self.act_game_region.setEnabled(active and not busy)
        self.act_game_end.setEnabled(active and not g.busy)
        self.act_game_new.setEnabled(not busy)
        self.panel.set_game_state(active, g.busy)
        if g.last_report is None:
            self.panel.set_game_texts(None, None)
        self.controller.set_idle_message(
            "Đang theo dõi ván. Bấm mascot vào lượt của bạn (sau khi bot đi)." if active else IDLE_MESSAGE)

    def _on_game_report(self, _rep) -> None:
        self.panel.set_game_texts(self.game.summary(), self.game.explanation())
        if self.overlay.isVisible() and not self.panel.isVisible():
            self.open_panel()
        elif self.panel.isVisible():
            self.panel.place_near(self.overlay.frameGeometry())

    def on_mascot_clicked(self) -> None:
        if self.game.active:
            self.game_capture()
        else:
            self.toggle_panel()

    def game_capture(self) -> None:
        if not self.game.capture() and self.overlay.isVisible() and not self.panel.isVisible():
            self.open_panel()  # không chụp được (đang bận/chưa có ván): cho người dùng thấy lý do

    def show_game_explanation(self) -> None:
        if self.game.last_report is None:
            return
        if self.overlay.isVisible() and not self.panel.isVisible():
            self.open_panel()
        self.panel.explain_btn.setChecked(True)

    # ---- hẹn giờ cho controller (thread GUI) ----
    def _schedule(self, ms: int, cb) -> None:
        QTimer.singleShot(ms, self, cb)

    # ---- trạng thái ----
    def _on_state(self, state, message: str) -> None:
        self.overlay.set_state(state.value)
        self.panel.set_status(state.value, message)

    def _on_page_loaded(self, ok: bool) -> None:
        if not ok:
            self.bridge.publish(AppEvent(Operation.WINDOW, Outcome.FAILED, "Không tải được giao diện MoveTrace."))

    def _refresh(self) -> None:
        self.tray.update_labels(self.window.isVisible(), self.overlay.isVisible())
        self.window.act_mascot.blockSignals(True)
        self.window.act_mascot.setChecked(self.overlay.isVisible())
        self.window.act_mascot.blockSignals(False)

    def _ensure_reachable(self) -> None:
        if not self.quitting and not self.tray.available and not self.window.isVisible() and not self.overlay.isVisible():
            self.show_main()

    # ---- cửa sổ chính ----
    def show_main(self) -> None:
        if self.window.isMinimized():
            self.window.showNormal()
        else:
            self.window.show()
        self.window.raise_()
        self.window.activateWindow()
        self._refresh()

    def hide_main(self) -> None:
        self.window.hide()
        self._refresh()
        self._ensure_reachable()

    def toggle_main(self) -> None:
        self.hide_main() if self.window.isVisible() and not self.window.isMinimized() else self.show_main()

    def handle_main_close(self) -> bool:
        """Gọi khi người dùng đóng cửa sổ chính. True = app sẽ thoát."""
        cfg = self.settings.load()
        if cfg.close_behavior == CLOSE_EXIT or not (self.tray.available or self.overlay.isVisible()):
            self.quit()
            return True
        self.window.hide()
        self._refresh()
        if not self._tray_hint_shown:
            self._tray_hint_shown = True
            self.tray.notify("MoveTrace vẫn đang chạy", "Mở lại từ khay hệ thống hoặc mascot. Chọn Thoát để tắt hẳn.")
        return False

    # ---- mascot ----
    def set_mascot_visible(self, on: bool, persist: bool = True) -> None:
        if on:
            self.overlay.show()
        else:
            self.close_panel()
            self.overlay.hide()
        if persist:
            self.settings.set_mascot_enabled(on)
        self._refresh()
        self._ensure_reachable()

    def toggle_mascot(self) -> None:
        self.set_mascot_visible(not self.overlay.isVisible())

    def _on_mascot_moved(self, pos: QPoint) -> None:
        self.settings.set_mascot_pos(pos)
        if self.panel.isVisible():
            self.panel.place_near(self.overlay.frameGeometry())

    def toggle_panel(self) -> None:
        self.close_panel() if self.panel.isVisible() else self.open_panel()

    def open_panel(self) -> None:
        self.controller.panel_opened()
        self.panel.set_status(self.controller.state.value, self.controller.message)
        self.panel.place_near(self.overlay.frameGeometry())
        self.panel.show()

    def close_panel(self) -> None:
        if self.panel.isVisible():
            self.panel.hide()
            self.controller.panel_closed()

    def _panel_open_main(self) -> None:
        self.close_panel()
        self.show_main()

    def open_settings(self) -> None:
        from .settings_dialog import SettingsDialog
        cfg = self.settings.load()
        dlg = SettingsDialog(self.registry, self.overlay.isVisible(), cfg.mascot_id, cfg.close_behavior,
                             self.window if self.window.isVisible() else None)
        if dlg.exec() == SettingsDialog.DialogCode.Accepted:
            self.apply_settings(**dlg.values())
        dlg.deleteLater()

    def apply_settings(self, enabled: bool, mascot_id: str | None, close_behavior: str, reset_position: bool = False) -> None:
        self.settings.set_close_behavior(close_behavior)
        if mascot_id is not None and self.registry.get(mascot_id) is not None:
            self.settings.set_mascot_id(mascot_id)
            if self.overlay.asset is None or self.overlay.asset.id != mascot_id:
                self.overlay.set_asset(self.registry.get(mascot_id))
        if reset_position:
            self.settings.set_mascot_pos(None)
            self.overlay.place(None)
        self.set_mascot_visible(enabled)

    # ---- thoát ----
    def quit(self) -> None:
        self.shutdown()
        self._quit_fn()

    def shutdown(self) -> None:
        if self._closed:
            return
        self._closed = True
        self.quitting = True
        self.game.shutdown()
        self.game_menu.close()
        self.panel.close()
        self.overlay.close()
        self.tray.dispose()
        self.window.allow_close = True
        self.window.close()
        self.window.dispose()
        self.server.stop()


def _parse(argv):
    p = argparse.ArgumentParser(prog="movetrace-desktop", description="MoveTrace Desktop (Windows-first, PySide6)")
    p.add_argument("--no-mascot", action="store_true", help="không hiện mascot trong lần chạy này (không đổi cài đặt)")
    p.add_argument("--minimized", action="store_true", help="khởi động ẩn xuống khay hệ thống (nếu có khay)")
    p.add_argument("--settings-file", help="dùng file INI thay cho cài đặt người dùng (portable/kiểm thử)")
    p.add_argument("--allow-multiple", action="store_true", help="bỏ qua kiểm tra một instance")
    p.add_argument("--engine", help="đường dẫn Stockfish cho tính năng theo dõi ván (mặc định: $MOVETRACE_STOCKFISH hoặc PATH)")
    p.add_argument("--self-test", type=float, metavar="GIÂY",
                   help="khởi động, chờ giao diện tải xong, in báo cáo JSON rồi thoát (mã 0 = đạt)")
    p.add_argument("--self-test-report", help="ghi báo cáo self-test vào file này (bản đóng gói không có console)")
    return p.parse_args(argv)


def _self_test(desk: DesktopApp, seconds: float, report_path: str | None) -> None:
    result = {"frozen": IS_FROZEN, "platform": sys.platform, "server_url": desk.server.url, "page_loaded": False,
              "ui_ready": False, "tray_available": desk.tray.available, "mascot_visible": desk.overlay.isVisible(),
              "mascot_asset": desk.overlay.asset.id if desk.overlay.asset else None,
              "registry_rejected": desk.registry.rejected, "ok": False}
    try:  # thông tin: thư viện nhận diện import được (không tải model); không tính vào "ok"
        result["recognizer_version"] = desk.server.server.model.backend.version()
    except Exception as e:  # ví dụ thiếu extra [vision]
        result["recognizer_version"] = None
        result["recognizer_error"] = type(e).__name__
    done = {"v": False}

    def finish():
        if done["v"]:
            return
        done["v"] = True
        result["ok"] = result["page_loaded"] and result["ui_ready"]
        text = json.dumps(result, ensure_ascii=False, indent=2)
        if report_path:
            Path(report_path).write_text(text, encoding="utf-8")
        print(text, flush=True)
        code = 0 if result["ok"] else 1
        # thoát ở vòng lặp kế tiếp: không huỷ page ngay trong callback của chính nó
        QTimer.singleShot(0, lambda: (desk.shutdown(), desk.qapp.exit(code)))

    def on_loaded(ok):
        result["page_loaded"] = bool(ok)
        if not ok:
            return finish()
        desk.window.page.runJavaScript("!!document.getElementById('dropzone') && document.title",
                                       0, lambda v: (result.update(ui_ready=bool(v), page_title=v), finish()))

    desk.window.page_loaded.connect(on_loaded)
    QTimer.singleShot(int(seconds * 1000), finish)


def main(argv: list[str] | None = None) -> int:
    args = _parse(sys.argv[1:] if argv is None else argv)
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    QCoreApplication.setOrganizationName("MoveTrace")
    QCoreApplication.setApplicationName("MoveTrace Desktop")
    if sys.platform == "win32":
        try:  # biểu tượng taskbar riêng (không gộp với python.exe)
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MoveTrace.Desktop")
        except Exception:
            pass
    qapp = QApplication.instance() or QApplication(sys.argv[:1])
    qapp.setWindowIcon(app_icon())

    single = None
    if not (args.allow_multiple or args.self_test):
        single = SingleInstance()
        if single.notify_running():
            print("MoveTrace Desktop đang chạy; đã yêu cầu hiện cửa sổ.", flush=True)
            return 0
        if not single.listen():
            single = None  # không chặn được trùng instance: vẫn chạy

    settings = DesktopSettings.from_file(args.settings_file) if args.settings_file else DesktopSettings()
    try:
        desk = DesktopApp(qapp, settings, mascot_override=False if args.no_mascot else None, engine_path=args.engine)
    except OSError as e:
        print(f"Không khởi động được server giao diện nội bộ: {e}", file=sys.stderr)
        return 1
    if single is not None:
        single.activate_requested.connect(desk.show_main)
        qapp.aboutToQuit.connect(single.close)
    if args.minimized and (desk.tray.available or desk.overlay.isVisible()):
        desk._refresh()
    else:
        desk.show_main()
    if args.self_test:
        _self_test(desk, args.self_test, args.self_test_report)
    code = qapp.exec()
    desk.shutdown()
    return code


if __name__ == "__main__":
    sys.exit(main())
