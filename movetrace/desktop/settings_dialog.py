"""Hộp thoại cài đặt mascot: bật/tắt, chọn mascot, hành vi khi đóng cửa sổ, đặt lại vị trí; hiện nguồn/giấy phép."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QPushButton,
                               QVBoxLayout)

from .mascot.assets import MascotRegistry
from .settings import CLOSE_EXIT, CLOSE_HIDE


class SettingsDialog(QDialog):
    def __init__(self, registry: MascotRegistry, enabled: bool, mascot_id: str | None, close_behavior: str,
                 parent=None):
        super().__init__(parent)
        self.setWindowTitle("Cài đặt mascot — MoveTrace")
        self.registry = registry
        self.reset_position = False
        self.enabled = QCheckBox("Hiện mascot trên màn hình")
        self.enabled.setChecked(enabled)
        self.mascot = QComboBox()
        for a in registry.mascots.values():
            self.mascot.addItem(a.display_name, a.id)
        cur = registry.resolve_id(mascot_id)
        if cur is not None:
            self.mascot.setCurrentIndex(self.mascot.findData(cur))
        self.mascot.setEnabled(self.mascot.count() > 0)
        self.close_behavior = QComboBox()
        self.close_behavior.addItem("Ẩn cửa sổ, MoveTrace tiếp tục chạy (khay hệ thống / mascot)", CLOSE_HIDE)
        self.close_behavior.addItem("Thoát MoveTrace", CLOSE_EXIT)
        self.close_behavior.setCurrentIndex(max(0, self.close_behavior.findData(close_behavior)))
        self.reset_btn = QPushButton("Đặt lại vị trí mascot")
        self.reset_btn.clicked.connect(self._reset)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setTextFormat(Qt.TextFormat.PlainText)
        self.mascot.currentIndexChanged.connect(self._update_info)
        self._update_info()
        form = QFormLayout()
        form.addRow(self.enabled)
        form.addRow("Mascot:", self.mascot)
        form.addRow("Khi đóng cửa sổ:", self.close_behavior)
        form.addRow(self.reset_btn)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(self.info)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _reset(self) -> None:
        self.reset_position = True
        self.reset_btn.setText("Vị trí sẽ được đặt lại khi bấm OK")

    def _update_info(self) -> None:
        a = self.registry.get(self.mascot.currentData())
        if a is None:
            self.info.setText("Không có mascot nào hợp lệ; sẽ hiển thị hình thay thế đơn giản.")
        else:
            self.info.setText(f"Nguồn: {a.source}\nGhi công: {a.attribution}\nGiấy phép: {a.license}")

    def values(self) -> dict:
        return {"enabled": self.enabled.isChecked(), "mascot_id": self.mascot.currentData(),
                "close_behavior": self.close_behavior.currentData(), "reset_position": self.reset_position}
