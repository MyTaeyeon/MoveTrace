"""Panel tương tác nhỏ cạnh mascot. KHÔNG phải trợ lý AI: chỉ hiện thông điệp trạng thái do controller cung cấp
(lấy từ sự kiện thật của ứng dụng) và vài nút thao tác cố định."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .overlay import clamp_to_rect

STATE_LABEL = {"idle": "Sẵn sàng", "listening": "Đang chờ bạn", "processing": "Đang xử lý",
               "success": "Hoàn tất", "warning": "Cần bạn kiểm tra", "error": "Có lỗi"}


class MascotPanel(QFrame):
    open_main_requested = Signal()
    hide_mascot_requested = Signal()
    close_requested = Signal()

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
        lay = QVBoxLayout(self)
        lay.addWidget(self.state_label)
        lay.addWidget(self.message_label)
        lay.addWidget(self.note)
        lay.addLayout(row)
        self.setFixedWidth(300)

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
