"""Overlay mascot + panel (nền tảng offscreen)."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QSize, Qt
from PySide6.QtGui import QGuiApplication, QMouseEvent
from PySide6.QtWidgets import QApplication

from movetrace.desktop.mascot.assets import load_registry
from movetrace.desktop.mascot.overlay import MascotOverlay, clamp_to_rect, window_flags
from movetrace.desktop.mascot.panel import MascotPanel

from .conftest import process


def overlay():
    return MascotOverlay(load_registry().get("movetrace-pawn"))


def mouse(w, kind, local: QPoint, button=Qt.MouseButton.LeftButton):
    buttons = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else button
    g = w.mapToGlobal(local)
    QApplication.sendEvent(w, QMouseEvent(kind, QPointF(local), QPointF(g), button, buttons,
                                          Qt.KeyboardModifier.NoModifier))


def test_window_configuration(qapp):
    o = overlay()
    f = o.windowFlags()
    for flag in (Qt.WindowType.FramelessWindowHint, Qt.WindowType.WindowStaysOnTopHint, Qt.WindowType.Tool,
                 Qt.WindowType.WindowDoesNotAcceptFocus):
        assert f & flag
    assert window_flags() & Qt.WindowType.FramelessWindowHint
    assert o.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    assert o.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    assert not o.testAttribute(Qt.WidgetAttribute.WA_QuitOnClose)
    assert o.focusPolicy() == Qt.FocusPolicy.NoFocus
    assert o.parent() is None  # vòng đời độc lập với cửa sổ chính


def test_transparent_render(qapp):
    o = overlay()
    o.resize(o.size())
    img = o.grab().toImage()
    assert img.hasAlphaChannel()
    assert img.pixelColor(0, 0).alpha() == 0  # góc nền trong suốt
    c = img.pixelColor(img.width() // 2, int(img.height() * 0.6))
    assert c.alpha() == 255  # thân quân tốt


def test_show_hide_and_animation(qapp):
    o = overlay()
    o.show(); process(10)
    assert o.isVisible() and o._timer.isActive()
    assert QApplication.focusWidget() is not o
    o.hide()
    assert not o.isVisible() and not o._timer.isActive()


def test_animation_cycles_frames(qapp):
    o = overlay()
    n = len(o.frame_paths())
    assert n > 1
    seen = set()
    for _ in range(n):
        o._tick(); seen.add(o.frame_index)
    assert seen == set(range(n))
    o.set_state("processing")
    assert o.frame_index == 0 and o.frame_paths() == o.asset.frames("processing")


def test_click_emits_clicked_not_moved(qapp):
    o = overlay(); o.place(None); o.show()
    clicks, moves = [], []
    o.clicked.connect(lambda: clicks.append(1)); o.moved.connect(moves.append)
    mouse(o, QEvent.Type.MouseButtonPress, QPoint(20, 20))
    mouse(o, QEvent.Type.MouseButtonRelease, QPoint(21, 20))
    assert clicks == [1] and moves == []
    o.hide()


def test_drag_moves_and_emits_position(qapp):
    o = overlay()
    area = QGuiApplication.primaryScreen().availableGeometry()
    o.move(area.left() + 300, area.top() + 300); o.show(); process(10)
    start = o.pos()
    clicks, moves = [], []
    o.clicked.connect(lambda: clicks.append(1)); o.moved.connect(moves.append)
    mouse(o, QEvent.Type.MouseButtonPress, QPoint(10, 10))
    QApplication.sendEvent(o, QMouseEvent(QEvent.Type.MouseMove, QPointF(10, 10), QPointF(o.mapToGlobal(QPoint(10, 10)) + QPoint(-120, 40)),
                                          Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    assert o.dragging
    mouse(o, QEvent.Type.MouseButtonRelease, QPoint(10, 10))
    assert clicks == [] and moves == [start + QPoint(-120, 40)] and o.pos() == start + QPoint(-120, 40)
    o.hide()


def test_drag_is_clamped_to_screen(qapp):
    o = overlay()
    area = QGuiApplication.primaryScreen().availableGeometry()
    o.move(area.left() + 10, area.top() + 10); o.show(); process(10)
    mouse(o, QEvent.Type.MouseButtonPress, QPoint(10, 10))
    QApplication.sendEvent(o, QMouseEvent(QEvent.Type.MouseMove, QPointF(10, 10), QPointF(-5000, -5000),
                                          Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    mouse(o, QEvent.Type.MouseButtonRelease, QPoint(10, 10))
    assert area.contains(o.frameGeometry()) and o.pos() == area.topLeft()
    o.hide()


def test_clamp_to_rect():
    area = QRect(0, 0, 1920, 1040)
    s = QSize(112, 116)
    assert clamp_to_rect(QPoint(-50, -50), s, area) == QPoint(0, 0)
    assert clamp_to_rect(QPoint(5000, 5000), s, area) == QPoint(1920 - 112, 1040 - 116)
    assert clamp_to_rect(QPoint(100, 200), s, area) == QPoint(100, 200)
    # màn hình thứ hai ở toạ độ âm (bên trái màn hình chính)
    left = QRect(-1280, 0, 1280, 1024)
    assert clamp_to_rect(QPoint(-2000, 10), s, left) == QPoint(-1280, 10)
    # vùng nhỏ hơn cửa sổ: bám góc trên trái
    assert clamp_to_rect(QPoint(50, 50), s, QRect(0, 0, 50, 50)) == QPoint(0, 0)


def test_place_restores_valid_and_resets_offscreen(qapp):
    o = overlay()
    area = QGuiApplication.primaryScreen().availableGeometry()
    assert o.place(area.topLeft() + QPoint(40, 50)) == area.topLeft() + QPoint(40, 50)
    off = o.place(QPoint(99999, 99999))  # màn hình đã bị tháo/đổi độ phân giải
    assert off == o.default_position() and area.contains(QRect(off, o.size()))
    assert o.place(None) == o.default_position()
    # vị trí lệch một phần ra ngoài -> kẹp lại
    p = o.place(QPoint(area.right() - 20, area.top() + 10))
    assert area.contains(QRect(p, o.size()))


def test_dpi_pixmap_matches_device_pixel_ratio(qapp):
    o = overlay()
    path = o.frame_paths()[0]
    for dpr in (1.0, 1.25, 1.5, 2.0):
        pm = o._pixmap(path, dpr)
        assert pm.devicePixelRatio() == dpr
        assert pm.width() == round(o.asset.display_size * dpr)
        assert round(pm.deviceIndependentSize().width()) == o.asset.display_size  # kích thước logic không đổi


def test_missing_asset_uses_placeholder(qapp):
    o = MascotOverlay(None)
    assert o.frame_paths() == ()
    img = o.grab().toImage()
    assert img.pixelColor(img.width() // 2, img.height() // 2).alpha() == 255


def test_corrupt_frame_uses_placeholder(qapp, tmp_path):
    import dataclasses
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"not a png")
    a = load_registry().get("movetrace-pawn")
    o = MascotOverlay(dataclasses.replace(a, states={"idle": (bad,)}))
    img = o.grab().toImage()
    assert img.pixelColor(img.width() // 2, img.height() // 2).alpha() == 255


def test_panel_configuration_and_text(qapp):
    p = MascotPanel()
    assert p.windowFlags() & Qt.WindowType.WindowStaysOnTopHint and p.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    p.set_status("warning", "<b>x</b> 2 cảnh báo")
    assert p.state_label.text() == "Cần bạn kiểm tra"
    assert p.message_label.textFormat() == Qt.TextFormat.PlainText
    assert "trợ lý AI" in p.note.text()
    area = QGuiApplication.primaryScreen().availableGeometry()
    p.place_near(QRect(area.left(), area.top(), 112, 116))  # mascot ở góc trên -> panel nằm dưới, trong màn hình
    assert area.contains(p.frameGeometry())
