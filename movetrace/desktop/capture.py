"""Chọn vùng bàn cờ trên màn hình và chụp đúng vùng đó (chỉ khi người dùng yêu cầu; không chụp định kỳ).

* :class:`RegionSelection` mở một lớp phủ mờ trên MỖI màn hình; người dùng kéo chuột chọn hình chữ nhật trên một màn
  hình. Nhả chuột -> xong; Esc / chuột phải -> hủy. Vùng quá nhỏ (< ``MIN_SIDE`` px logic) bị bỏ qua.
* :func:`grab_region` chụp vùng bằng ``QScreen.grabWindow(0, …)`` (toạ độ logic tương đối với màn hình), trả PNG bytes
  trong bộ nhớ (không ghi đĩa, không gửi đi đâu).
Ẩn mascot/panel/cửa sổ app trước khi chụp là việc của ``game_controller``.
"""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QBuffer, QIODevice, QObject, QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen, QScreen
from PySide6.QtWidgets import QWidget

MIN_SIDE = 32
HINT = ("Kéo chuột để chọn vùng BÀN CỜ (chỉ 8×8 ô, càng sát mép càng tốt). "
        "Esc hoặc chuột phải: hủy.")


class CaptureError(Exception):
    pass


@dataclass(frozen=True)
class CaptureRegion:
    screen_name: str
    rect: QRect          # toạ độ logic toàn cục

    def describe(self) -> str:
        r = self.rect
        return f"{r.width()}×{r.height()} tại ({r.x()}, {r.y()}) trên màn hình {self.screen_name or '?'}"


def _screen_for(region: CaptureRegion) -> QScreen | None:
    for s in QGuiApplication.screens():
        if s.name() == region.screen_name and s.geometry().intersects(region.rect):
            return s
    return QGuiApplication.screenAt(region.rect.center())


def grab_region(region: CaptureRegion) -> bytes:
    screen = _screen_for(region)
    if screen is None:
        raise CaptureError("Không tìm thấy màn hình chứa vùng bàn cờ đã chọn (màn hình đã bị tháo?). Hãy chọn lại vùng.")
    geo = screen.geometry()
    r = region.rect.intersected(geo)
    if r.width() < MIN_SIDE or r.height() < MIN_SIDE:
        raise CaptureError("Vùng bàn cờ đã chọn không còn nằm trên màn hình. Hãy chọn lại vùng.")
    pm = screen.grabWindow(0, r.x() - geo.x(), r.y() - geo.y(), r.width(), r.height())
    if pm.isNull() or pm.width() < MIN_SIDE or pm.height() < MIN_SIDE:
        raise CaptureError("Không chụp được màn hình (hệ thống không cho phép hoặc màn hình đang khoá).")
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    if not pm.save(buf, "PNG"):
        raise CaptureError("Không mã hoá được ảnh chụp.")
    return bytes(buf.data())


class _SelectorWindow(QWidget):
    done = Signal(object)  # QRect toàn cục | None

    def __init__(self, screen: QScreen):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setObjectName("MoveTraceRegionSelector")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.screen_name = screen.name()
        self.setGeometry(screen.geometry())
        self._start: QPoint | None = None
        self._end: QPoint | None = None

    def selection(self) -> QRect | None:
        if self._start is None or self._end is None:
            return None
        return QRect(self._start, self._end).normalized()

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(20, 20, 30, 110))
        sel = self.selection()
        if sel is not None:
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            p.fillRect(sel, Qt.GlobalColor.transparent)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            p.setPen(QPen(QColor("#ffd84a"), 2))
            p.drawRect(sel.adjusted(0, 0, -1, -1))
            p.drawText(sel.bottomLeft() + QPoint(4, 16), f"{sel.width()} × {sel.height()}")
        p.setPen(QColor("white"))
        p.drawText(self.rect().adjusted(16, 16, -16, -16), Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter, HINT)
        p.end()

    def mousePressEvent(self, ev) -> None:
        if ev.button() == Qt.MouseButton.RightButton:
            self.done.emit(None)
            return
        if ev.button() == Qt.MouseButton.LeftButton:
            self._start = self._end = ev.position().toPoint()
            self.update()

    def mouseMoveEvent(self, ev) -> None:
        if self._start is not None:
            self._end = ev.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, ev) -> None:
        if ev.button() != Qt.MouseButton.LeftButton or self._start is None:
            return
        self._end = ev.position().toPoint()
        sel = self.selection()
        self._start = self._end = None
        self.update()
        if sel is None or sel.width() < MIN_SIDE or sel.height() < MIN_SIDE:
            return  # quá nhỏ (có thể là cú nhấp nhầm): chờ kéo lại
        self.done.emit(sel.translated(self.geometry().topLeft()))

    def keyPressEvent(self, ev) -> None:
        if ev.key() == Qt.Key.Key_Escape:
            self.done.emit(None)
        else:
            super().keyPressEvent(ev)


class RegionSelection(QObject):
    """Một lượt chọn vùng trên mọi màn hình. ``finished(CaptureRegion | None)`` phát đúng một lần."""
    finished = Signal(object)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.windows: list[_SelectorWindow] = []
        self._done = False

    def start(self) -> None:
        for s in QGuiApplication.screens():
            w = _SelectorWindow(s)
            w.done.connect(lambda rect, w=w: self._finish(w, rect))
            self.windows.append(w)
            w.show()
        target = QGuiApplication.screenAt(QGuiApplication.primaryScreen().geometry().center()) if self.windows else None
        for w in self.windows:
            if target is None or w.screen_name == target.name():
                w.raise_()
                w.activateWindow()
                w.setFocus()
                break
        if not self.windows:
            self._finish(None, None)

    def _finish(self, window: _SelectorWindow | None, rect: QRect | None) -> None:
        if self._done:
            return
        self._done = True
        region = CaptureRegion(window.screen_name, rect) if (window is not None and rect is not None) else None
        self.close()
        self.finished.emit(region)

    def close(self) -> None:
        for w in self.windows:
            w.hide()
            w.deleteLater()
        self.windows = []
