"""Panel tương tác nhỏ cạnh mascot. KHÔNG phải trợ lý AI: chỉ hiện thông điệp trạng thái do controller cung cấp
(lấy từ sự kiện thật của ứng dụng), kết quả theo dõi ván (văn bản dựng từ dữ liệu đã kiểm chứng, ``movetrace.game.report``)
và vài nút thao tác cố định."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QMenu, QPlainTextEdit, QPushButton, QToolButton,
                               QVBoxLayout, QWidget)

from .overlay import clamp_to_rect

STATE_LABEL = {"idle": "Sẵn sàng", "listening": "Đang chờ bạn", "processing": "Đang xử lý",
               "success": "Hoàn tất", "warning": "Cần bạn kiểm tra", "error": "Có lỗi"}


class MascotPanel(QFrame):
    open_main_requested = Signal()
    hide_mascot_requested = Signal()
    close_requested = Signal()
    capture_requested = Signal()

    def __init__(self):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setObjectName("MoveTraceMascotPanel")
        self.setWindowTitle("MoveTrace mascot")
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)  # góc bo tròn không có nền vuông
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setStyleSheet("#MoveTraceMascotPanel{background:#fffdf7;border:1px solid #8a8399;border-radius:8px}"
                           "QLabel#state{font-weight:bold}")
        self.state_label = QLabel(objectName="state")
        self.message_label = QLabel(objectName="message")
        self.message_label.setWordWrap(True)
        self.message_label.setTextFormat(Qt.TextFormat.PlainText)  # thông điệp không bao giờ được hiểu là HTML
        self.note = QLabel("Thông báo trạng thái tự động; không phải trợ lý AI.")
        self.note.setStyleSheet("color:#6b6577;font-size:11px")
        self.open_btn = QPushButton("Mở MoveTrace")
        self.hide_btn = QPushButton("Ẩn mascot")
        self.close_btn = QPushButton("Đóng")
        for b in (self.open_btn, self.hide_btn, self.close_btn):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.open_btn.clicked.connect(self.open_main_requested)
        self.hide_btn.clicked.connect(self.hide_mascot_requested)
        self.close_btn.clicked.connect(self.close_requested)
        row = QHBoxLayout()
        for b in (self.open_btn, self.hide_btn, self.close_btn):
            row.addWidget(b)
        # ---- theo dõi ván ----
        self.game_text = QPlainTextEdit(objectName="gameText")
        self.game_text.setReadOnly(True)
        self.game_text.setMinimumHeight(180)
        self.game_text.setMaximumHeight(320)
        self.game_text.hide()
        self.capture_btn = QPushButton("Phân tích lượt này")
        self.explain_btn = QPushButton("Xem giải thích")
        self.explain_btn.setCheckable(True)
        self.game_btn = QToolButton(text="Ván cờ ▾")
        self.game_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        for b in (self.capture_btn, self.explain_btn, self.game_btn):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.capture_btn.clicked.connect(self.capture_requested)
        self.explain_btn.toggled.connect(lambda _on: self._show_game_text())
        game_row = QHBoxLayout()
        for b in (self.capture_btn, self.explain_btn, self.game_btn):
            game_row.addWidget(b)
        self._summary: str | None = None
        self._explanation: str | None = None
        lay = QVBoxLayout(self)
        lay.addWidget(self.state_label)
        lay.addWidget(self.message_label)
        lay.addWidget(self.game_text)
        lay.addLayout(game_row)
        lay.addWidget(self.note)
        lay.addLayout(row)
        self.setFixedWidth(300)
        self.set_game_state(False, False)

    # ---- theo dõi ván ----
    def set_game_menu(self, menu: QMenu) -> None:
        self.game_btn.setMenu(menu)

    def set_game_state(self, active: bool, busy: bool) -> None:
        self.capture_btn.setVisible(active)
        self.capture_btn.setEnabled(active and not busy)
        self.capture_btn.setText("Đang phân tích…" if busy else "Phân tích lượt này")
        self.explain_btn.setVisible(active)
        self.game_btn.setText("Ván cờ ▾" if active else "Theo dõi ván ▾")

    def set_game_texts(self, summary: str | None, explanation: str | None) -> None:
        """Kết quả lượt gần nhất (giữ nguyên tới lượt sau / ván mới), độc lập với thông điệp trạng thái tạm thời."""
        self._summary, self._explanation = summary, explanation
        self.explain_btn.blockSignals(True)
        self.explain_btn.setChecked(False)
        self.explain_btn.blockSignals(False)
        self.explain_btn.setEnabled(explanation is not None)
        self._show_game_text()

    def _show_game_text(self) -> None:
        showing_expl = self.explain_btn.isChecked() and self._explanation is not None
        text = self._explanation if showing_expl else self._summary
        self.explain_btn.setText("Xem tóm tắt" if showing_expl else "Xem giải thích")
        self.game_text.setPlainText(text or "")
        self.game_text.setVisible(bool(text))
        self.setFixedWidth(400 if text else 300)
        self.adjustSize()

    def set_status(self, state: str, message: str) -> None:
        self.state_label.setText(STATE_LABEL.get(state, state))
        self.message_label.setText(message)
        self.adjustSize()

    def place_near(self, anchor: QRect) -> None:
        """Đặt panel phía trên (hoặc dưới) mascot, trong vùng làm việc của màn hình."""
        self.adjustSize()
        scr = QGuiApplication.screenAt(anchor.center()) or QGuiApplication.primaryScreen()
        area = scr.availableGeometry() if scr else QRect(0, 0, 1280, 720)
        x = anchor.center().x() - self.width() // 2
        y = anchor.top() - self.height() - 8
        if y < area.top():
            y = anchor.bottom() + 8
        self.move(clamp_to_rect(QPoint(x, y), self.size(), area))
