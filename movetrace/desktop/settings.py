"""Cài đặt desktop lưu bằng QSettings (Windows: registry HKCU\\Software\\MoveTrace\\MoveTrace Desktop).

Chỉ lưu tùy chọn giao diện: bật/tắt mascot, mascot đã chọn, vị trí mascot, hành vi khi đóng cửa sổ.
Không lưu ảnh, FEN, đường dẫn file, thông tin đăng nhập hay dữ liệu nhạy cảm.
Giá trị thiếu/hỏng/sai kiểu/phiên bản cũ -> dùng mặc định (không ném lỗi).
"""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPoint, QSettings

ORG, APP = "MoveTrace", "MoveTrace Desktop"
SETTINGS_VERSION = 1
CLOSE_HIDE, CLOSE_EXIT = "hide", "exit"
CLOSE_BEHAVIORS = (CLOSE_HIDE, CLOSE_EXIT)


def _bool(v, default: bool) -> bool:
    if isinstance(v, bool):
        return v
    if isinstance(v, str) and v.lower() in ("true", "1", "false", "0"):
        return v.lower() in ("true", "1")
    if isinstance(v, int) and v in (0, 1):
        return bool(v)
    return default


@dataclass
class DesktopSettingsData:
    mascot_enabled: bool = True
    mascot_id: str | None = None
    mascot_pos: QPoint | None = None
    close_behavior: str = CLOSE_HIDE


class DesktopSettings:
    def __init__(self, qsettings: QSettings | None = None):
        self.q = qsettings if qsettings is not None else QSettings(QSettings.Format.NativeFormat,
                                                                   QSettings.Scope.UserScope, ORG, APP)
        self._migrate()

    @classmethod
    def from_file(cls, path: str) -> "DesktopSettings":
        return cls(QSettings(path, QSettings.Format.IniFormat))

    def _migrate(self) -> None:
        raw = self.q.value("settings_version")
        try:
            ver = int(raw) if raw is not None else None
        except (TypeError, ValueError):
            ver = None
        if ver != SETTINGS_VERSION:
            # Phiên bản lạ/cũ/hỏng: chỉ giữ các khoá đã biết (mỗi khoá vẫn được kiểm khi đọc); xoá khoá lạ.
            known = {"settings_version", "mascot/enabled", "mascot/id", "mascot/pos", "window/close_behavior"}
            for k in self.q.allKeys():
                if k not in known:
                    self.q.remove(k)
            self.q.setValue("settings_version", SETTINGS_VERSION)
            self.q.sync()

    # ---- đọc ----
    def load(self) -> DesktopSettingsData:
        d = DesktopSettingsData()
        d.mascot_enabled = _bool(self.q.value("mascot/enabled"), True)
        mid = self.q.value("mascot/id")
        d.mascot_id = mid if isinstance(mid, str) and 0 < len(mid) <= 64 else None
        d.mascot_pos = self._pos(self.q.value("mascot/pos"))
        cb = self.q.value("window/close_behavior")
        d.close_behavior = cb if cb in CLOSE_BEHAVIORS else CLOSE_HIDE
        return d

    @staticmethod
    def _pos(v) -> QPoint | None:
        if isinstance(v, QPoint):
            return v
        if isinstance(v, (list, tuple)) and len(v) == 2:
            v = ",".join(str(x) for x in v)
        if isinstance(v, str):
            parts = v.split(",")
            if len(parts) == 2:
                try:
                    x, y = int(parts[0]), int(parts[1])
                except ValueError:
                    return None
                if abs(x) < 100_000 and abs(y) < 100_000:
                    return QPoint(x, y)
        return None

    # ---- ghi ----
    def set_mascot_enabled(self, on: bool) -> None:
        self.q.setValue("mascot/enabled", bool(on)); self.q.sync()

    def set_mascot_id(self, mascot_id: str) -> None:
        self.q.setValue("mascot/id", str(mascot_id)); self.q.sync()

    def set_mascot_pos(self, pos: QPoint | None) -> None:
        if pos is None:
            self.q.remove("mascot/pos")
        else:
            self.q.setValue("mascot/pos", f"{int(pos.x())},{int(pos.y())}")
        self.q.sync()

    def set_close_behavior(self, behavior: str) -> None:
        if behavior not in CLOSE_BEHAVIORS:
            raise ValueError(behavior)
        self.q.setValue("window/close_behavior", behavior); self.q.sync()
