"""Overlay mascot: cửa sổ trong suốt, không viền, luôn trên cùng, không lấy focus bàn phím.

* Kéo bằng chuột trái (vượt ngưỡng ``startDragDistance``); nhả chuột -> ``moved(QPoint)`` (để lưu vị trí).
* Nhấp (không kéo) -> ``clicked``. Chuột phải -> ``context_requested(QPoint toàn cục)`` (menu theo dõi ván).
* Vị trí luôn được kẹp vào vùng làm việc (availableGeometry) của màn hình gần nhất; toạ độ là toạ độ logic của Qt
  (đã tính DPI scaling), ảnh được vẽ theo devicePixelRatio của màn hình hiện tại.
* Hoạt ảnh idle: luân phiên khung theo ``frame_ms`` + nhún nhẹ 1–2 px; dừng khi ẩn.
* Thiếu asset -> vẽ placeholder hình tròn (không lỗi).
Vòng đời độc lập với cửa sổ chính (không có parent).
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QWidget

from .assets import MascotAsset

PLACEHOLDER_SIZE = 96
MARGIN = 16

_PLACEHOLDER_COLOR = {"idle": "#8a8fa3", "listening": "#4678d2", "processing": "#6e6e82",
                      "success": "#2ea05a", "warning": "#e8aa1e", "error": "#d23c3c"}


def window_flags() -> Qt.WindowType:
    return (Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.NoDropShadowWindowHint)


def clamp_to_rect(top_left: QPoint, size: QSize, area: QRect) -> QPoint:
    """Kẹp cửa sổ kích thước ``size`` vào ``area`` (nếu lớn hơn area thì bám góc trên trái)."""
    x = min(max(top_left.x(), area.left()), max(area.left(), area.right() - size.width() + 1))
    y = min(max(top_left.y(), area.top()), max(area.top(), area.bottom() - size.height() + 1))
    return QPoint(x, y)


class MascotOverlay(QWidget):
    clicked = Signal()
    moved = Signal(QPoint)
    context_requested = Signal(QPoint)

    def __init__(self, asset: MascotAsset | None = None):
        super().__init__(None, window_flags())
        self.setObjectName("MoveTraceMascot")
        self.setWindowTitle("MoveTrace mascot")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.state = "idle"
        self.frame_index = 0
        self.bob = 0
        self._press: QPoint | None = None      # vị trí chuột toàn cục lúc nhấn
        self._press_win: QPoint | None = None  # vị trí cửa sổ lúc nhấn
        self.dragging = False
        self._cache: dict[tuple[str, float], QPixmap] = {}
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self.set_asset(asset)

    # ---- asset / trạng thái ----
    def set_asset(self, asset: MascotAsset | None) -> None:
        self.asset = asset
        self._cache.clear()
        side = asset.display_size if asset else PLACEHOLDER_SIZE
        self.setFixedSize(side, side + 4)  # +4 px cho biên độ nhún
        self._timer.setInterval(asset.frame_ms if asset else 500)
        self.frame_index = 0
        self.update()

    def set_state(self, state: str) -> None:
        if state != self.state:
            self.state = state
            self.frame_index = 0
            self.update()

    def frame_paths(self) -> tuple[Path, ...]:
        return self.asset.frames(self.state) if self.asset else ()

    def _tick(self) -> None:
        n = len(self.frame_paths()) or 1
        self.frame_index = (self.frame_index + 1) % n
        self.bob = (self.bob + 1) % 4 if self.state == "idle" else 0
        self.update()

    def _pixmap(self, path: Path, dpr: float) -> QPixmap | None:
        key = (str(path), dpr)
        if key not in self._cache:
            pm = QPixmap(str(path))
            if pm.isNull():
                self._cache[key] = None  # file hỏng -> placeholder
            else:
                side = round(self.asset.display_size * dpr)
                pm = pm.scaled(side, side, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                pm.setDevicePixelRatio(dpr)
                self._cache[key] = pm
        return self._cache[key]

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.fillRect(self.rect(), Qt.GlobalColor.transparent)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        dy = (0, 1, 2, 1)[self.bob]
        paths = self.frame_paths()
        pm = self._pixmap(paths[self.frame_index % len(paths)], self.devicePixelRatioF()) if paths else None
        if pm is not None:
            p.drawPixmap(0, dy, pm)
        else:
            c = QColor(_PLACEHOLDER_COLOR.get(self.state, "#8a8fa3"))
            p.setBrush(c)
            p.setPen(QColor("#34303c"))
            s = self.width() - 8
            p.drawEllipse(4, 4 + dy, s, s)
        p.end()

    # ---- hiển thị ----
    def showEvent(self, ev) -> None:
        self._timer.start()
        super().showEvent(ev)

    def hideEvent(self, ev) -> None:
        self._timer.stop()
        super().hideEvent(ev)

    def default_position(self) -> QPoint:
        scr = QGuiApplication.primaryScreen()
        area = scr.availableGeometry() if scr else QRect(0, 0, 1280, 720)
        return QPoint(area.right() - self.width() - MARGIN, area.bottom() - self.height() - MARGIN)

    @staticmethod
    def _area_for(point: QPoint) -> QRect:
        scr = QGuiApplication.screenAt(point) or QGuiApplication.primaryScreen()
        return scr.availableGeometry() if scr else QRect(0, 0, 1280, 720)

    def place(self, pos: QPoint | None) -> QPoint:
        """Đặt mascot tại ``pos`` (đã lưu) nếu nằm trên một màn hình hiện có; ngược lại về vị trí mặc định."""
        if pos is None or QGuiApplication.screenAt(pos + QPoint(self.width() // 2, self.height() // 2)) is None:
            pos = self.default_position()
        center = pos + QPoint(self.width() // 2, self.height() // 2)
        target = clamp_to_rect(pos, self.size(), self._area_for(center))
        self.move(target)
        return target

    # ---- chuột ----
    def mousePressEvent(self, ev) -> None:
        if ev.button() == Qt.MouseButton.LeftButton:
            self._press = ev.globalPosition().toPoint()
            self._press_win = self.pos()
            self.dragging = False
            ev.accept()
        elif ev.button() == Qt.MouseButton.RightButton:
            self.context_requested.emit(ev.globalPosition().toPoint())
            ev.accept()
        else:
            ev.ignore()

    def mouseMoveEvent(self, ev) -> None:
        if self._press is None:
            return
        g = ev.globalPosition().toPoint()
        delta = g - self._press
        if not self.dragging and delta.manhattanLength() >= QApplication.startDragDistance():
            self.dragging = True
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        if self.dragging:
            target = self._press_win + delta
            self.move(clamp_to_rect(target, self.size(), self._area_for(g)))
        ev.accept()

    def mouseReleaseEvent(self, ev) -> None:
        if ev.button() != Qt.MouseButton.LeftButton or self._press is None:
            return
        was_drag = self.dragging
        self._press, self._press_win, self.dragging = None, None, False
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        if was_drag:
            self.moved.emit(self.pos())
        else:
            self.clicked.emit()
        ev.accept()
