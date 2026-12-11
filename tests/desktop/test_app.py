"""Vòng đời app desktop, khay, panel, cầu sự kiện thật (UIServer nhúng + backend nhận diện giả)."""
from __future__ import annotations

import io
import json
import socket
import urllib.request

import pytest
from PIL import Image
from PySide6.QtCore import QPoint
from PySide6.QtGui import QGuiApplication

from movetrace.desktop.app import DesktopApp
from movetrace.desktop.mascot.controller import MascotState
from movetrace.desktop.settings import CLOSE_EXIT, DesktopSettings
from movetrace.desktop.single_instance import SingleInstance
from movetrace.ui.recognition import ModelManager
from tests.ui_fakes import FakeBackend

from .conftest import process, wait_until


@pytest.fixture
def make(qapp, settings_file):
    made = []

    def _make(tray=True, load_page=False, backend=None, **kw):
        quits = []
        d = DesktopApp(qapp, DesktopSettings.from_file(settings_file), model=ModelManager(backend or FakeBackend()),
                       tray_available=tray, load_page=load_page, quit_fn=lambda: quits.append(1), **kw)
        d.quits = quits
        made.append(d)
        return d
    yield _make
    for d in made:
        d.shutdown()
    process(50)


def _port_open(url):
    port = int(url.rsplit(":", 1)[1].strip("/"))
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _post(url, path, data, ctype):
    port = url.rsplit(":", 1)[1].strip("/")
    req = urllib.request.Request(url.rstrip("/") + path, data=data, method="POST",
                                 headers={"Content-Type": ctype, "Host": f"127.0.0.1:{port}"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _png(w):
    b = io.BytesIO()
    Image.new("RGB", (w, w), (180, 180, 180)).save(b, "PNG")
    return b.getvalue()


# ---------------------------------------------------------------- khởi động / cửa sổ
def test_starts_server_window_mascot(make):
    d = make()
    assert d.server.running and _port_open(d.server.url)
    d.show_main()
    assert d.window.isVisible() and d.window.windowTitle() == "MoveTrace"
    assert d.overlay.isVisible() and d.overlay.asset.id == "movetrace-pawn"
    assert d.qapp.quitOnLastWindowClosed() is False


def test_main_window_loads_existing_web_ui(make):
    d = make(load_page=True)
    loaded = []
    d.window.page_loaded.connect(loaded.append)
    d.show_main()
    assert wait_until(lambda: loaded, 20000) and loaded[0] is True
    got = []
    d.window.page.runJavaScript("JSON.stringify([document.title, !!document.getElementById('dropzone')])",
                                 0, got.append)
    assert wait_until(lambda: got, 5000) and json.loads(got[0]) == ["MoveTrace", True]


def test_hide_show_toggle(make):
    d = make()
    d.show_main(); d.hide_main()
    assert not d.window.isVisible()
    d.toggle_main()
    assert d.window.isVisible()
    d.toggle_main()
    assert not d.window.isVisible()
    assert d.tray.act_window.text() == "Hiện cửa sổ MoveTrace"


# ---------------------------------------------------------------- chính sách đóng cửa sổ
def test_close_hides_when_tray_available(make):
    d = make(tray=True)
    d.show_main()
    d.window.close()
    assert not d.window.isVisible() and d.quits == [] and d.server.running


def test_close_hides_when_no_tray_but_mascot_visible(make):
    d = make(tray=False)
    d.show_main()
    d.window.close()
    assert not d.window.isVisible() and d.overlay.isVisible() and d.quits == []


def test_close_exits_when_nothing_else_visible(make):
    d = make(tray=False, mascot_override=False)
    d.show_main()
    d.window.close()
    assert d.quits == [1] and not d.server.running and not d.overlay.isVisible()


def test_close_behavior_exit(make):
    d = make(tray=True)
    d.settings.set_close_behavior(CLOSE_EXIT)
    d.show_main(); d.window.close()
    assert d.quits == [1] and not d.server.running


def test_hiding_last_visible_thing_reshows_main_window(make):
    d = make(tray=False)
    d.show_main(); d.window.close()  # còn mascot
    d.set_mascot_visible(False)       # không còn gì -> hiện lại cửa sổ
    assert d.window.isVisible()


# ---------------------------------------------------------------- thoát
def test_quit_shuts_everything_down_idempotently(make):
    d = make()
    d.show_main(); d.open_panel()
    url = d.server.url
    d.quit(); d.quit(); d.shutdown()
    process(50)
    assert d.quits == [1, 1]
    assert not d.server.running and not _port_open(url)
    assert not d.window.isVisible() and not d.overlay.isVisible() and not d.panel.isVisible()
    assert not d.tray.icon.isVisible()


def test_tray_actions(make):
    d = make(tray=True)
    assert [a.text() for a in d.tray.menu.actions() if a.text()] == ["Hiện cửa sổ MoveTrace", "Ẩn mascot", "Cài đặt mascot…", "Thoát"]
    d.tray.act_window.trigger()
    assert d.window.isVisible() and d.tray.act_window.text() == "Ẩn cửa sổ MoveTrace"
    d.tray.act_mascot.trigger()
    assert not d.overlay.isVisible() and d.tray.act_mascot.text() == "Hiện mascot"
    assert DesktopSettings(d.settings.q).load().mascot_enabled is False
    d.tray.act_mascot.trigger()
    assert d.overlay.isVisible()
    d.tray.act_exit.trigger()
    assert d.quits == [1] and not d.server.running


def test_tray_unavailable_is_handled(make):
    d = make(tray=False)
    assert d.tray.available is False and not d.tray.icon.isVisible()
    d.tray.notify("x", "y")  # không lỗi


def test_settings_menu_and_tray_settings_open_dialog(make, monkeypatch):
    from movetrace.desktop import settings_dialog
    opened = []
    monkeypatch.setattr(settings_dialog.SettingsDialog, "exec", lambda self: opened.append(self.values()) or 0)
    d = make()
    d.tray.act_settings.trigger(); d.window.act_settings.trigger()
    assert len(opened) == 2 and opened[0]["mascot_id"] == "movetrace-pawn"


def test_apply_settings_persists(make, settings_file):
    d = make()
    d.overlay.move(d.overlay.pos() + QPoint(-30, -30)); d._on_mascot_moved(d.overlay.pos())
    d.apply_settings(enabled=False, mascot_id="movetrace-pawn", close_behavior=CLOSE_EXIT, reset_position=True)
    cfg = DesktopSettings.from_file(settings_file).load()
    assert cfg.mascot_enabled is False and cfg.mascot_id == "movetrace-pawn" and cfg.close_behavior == CLOSE_EXIT
    assert cfg.mascot_pos is None and d.overlay.pos() == d.overlay.default_position()


def test_mascot_position_persisted_and_restored(make, settings_file):
    d = make()
    area = QGuiApplication.primaryScreen().availableGeometry()
    target = area.topLeft() + QPoint(77, 66)
    d.overlay.move(target); d.overlay.moved.emit(target)
    d.shutdown()
    d2 = make()
    assert d2.overlay.pos() == target


def test_mascot_disabled_setting_respected_and_no_mascot_flag_not_persisted(make, settings_file):
    d = make(mascot_override=False)
    assert not d.overlay.isVisible()
    assert DesktopSettings.from_file(settings_file).load().mascot_enabled is True  # --no-mascot không ghi
    d.shutdown()
    DesktopSettings.from_file(settings_file).set_mascot_enabled(False)
    assert not make().overlay.isVisible()


def test_unknown_saved_mascot_falls_back(make, settings_file):
    DesktopSettings.from_file(settings_file).set_mascot_id("đã-bị-xoá")
    assert make().overlay.asset.id == "movetrace-pawn"


# ---------------------------------------------------------------- panel
def test_click_toggles_panel_and_listening(make):
    d = make()
    d.overlay.clicked.emit()
    assert d.panel.isVisible() and d.controller.state is MascotState.LISTENING
    assert d.panel.message_label.text() == d.controller.message
    d.overlay.clicked.emit()
    assert not d.panel.isVisible() and d.controller.state is MascotState.IDLE


def test_panel_actions(make):
    d = make()
    d.open_panel(); d.panel.open_btn.click()
    assert d.window.isVisible() and not d.panel.isVisible()
    d.open_panel(); d.panel.close_btn.click()
    assert not d.panel.isVisible() and d.overlay.isVisible()
    d.open_panel(); d.panel.hide_btn.click()
    assert not d.panel.isVisible() and not d.overlay.isVisible()


# ---------------------------------------------------------------- cầu sự kiện với request thật
def _states(d):
    seen = []
    d.controller.subscribe(lambda s, m: seen.append((s, m)))
    return seen


def test_real_recognition_success_flow(make):
    d = make()
    d.controller.durations[MascotState.SUCCESS] = 200
    seen = _states(d)
    st, _ = _post(d.server.url, "/api/recognize", _png(300), "image/png")
    if st == 202:
        d.server.server.model.wait(5)
        st, _ = _post(d.server.url, "/api/recognize", _png(300), "image/png")
    assert st == 200
    assert wait_until(lambda: d.controller.state is MascotState.SUCCESS)
    assert MascotState.PROCESSING in [s for s, _ in seen]
    assert wait_until(lambda: d.controller.state is MascotState.IDLE, 3000)


def test_real_recognition_warning_flow(make):
    d = make()
    st, body = _post(d.server.url, "/api/recognize", _png(302), "image/png")  # 302 px = độ tin cậy thấp (ui_fakes)
    if st == 202:
        d.server.server.model.wait(5)
        st, body = _post(d.server.url, "/api/recognize", _png(302), "image/png")
    assert st == 200 and body["recognition"]["warnings"]
    assert wait_until(lambda: d.controller.state is MascotState.WARNING)
    assert f"{len(body['recognition']['warnings'])} cảnh báo" in d.controller.message


def test_real_recognition_error_flow(make):
    d = make()
    st, _ = _post(d.server.url, "/api/recognize", _png(304), "image/png")  # 304 px: backend ném lỗi
    if st == 202:
        d.server.server.model.wait(5)
        st, _ = _post(d.server.url, "/api/recognize", _png(304), "image/png")
    assert st >= 400
    assert wait_until(lambda: d.controller.state is MascotState.ERROR)
    assert MascotState.SUCCESS not in [d.controller.state]


def test_real_fen_warning_flow_and_bad_image_error(make):
    d = make()
    st, body = _post(d.server.url, "/api/fen", json.dumps({"cells": "x"}).encode(), "application/json")
    assert st == 200 and body["result"]["fen"] is None
    assert wait_until(lambda: d.controller.state is MascotState.WARNING)
    st, _ = _post(d.server.url, "/api/image", b"not an image", "image/png")
    assert st >= 400
    assert wait_until(lambda: d.controller.state is MascotState.ERROR)


def test_overlay_follows_controller_state(make):
    d = make()
    from movetrace.desktop.mascot.events import AppEvent, Operation, Outcome
    d.bridge.publish(AppEvent(Operation.FEN, Outcome.SUCCEEDED, "Đã tạo FEN đã xác nhận."))
    assert wait_until(lambda: d.overlay.state == "success")
    assert d.panel.message_label.text() == "Đã tạo FEN đã xác nhận."


def test_page_load_failure_reports_error(make):
    d = make()
    d._on_page_loaded(False)
    assert wait_until(lambda: d.controller.state is MascotState.ERROR)


# ---------------------------------------------------------------- một instance
def test_single_instance(qapp):
    import uuid
    key = "movetrace-test-" + uuid.uuid4().hex[:8]
    first = SingleInstance(key)
    assert first.notify_running(200) is False
    assert first.listen()
    hits = []
    first.activate_requested.connect(lambda: hits.append(1))
    second = SingleInstance(key)
    assert second.notify_running(1000) is True
    assert wait_until(lambda: hits, 3000)
    first.close()
    assert SingleInstance(key).notify_running(200) is False
