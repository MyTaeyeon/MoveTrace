"""Cầu nối UI -> spike M0 (``spikes/m0_screenshot/m0spike``): hiệu chuẩn + nhận diện. KHÔNG viết lại thuật toán.

- M0 vẫn EXPERIMENTAL: chỉ kiểm bằng ảnh tổng hợp, chưa xác nhận trên ảnh chess.com thật. Không đổi ngưỡng ở đây.
- Không đóng gói tài sản chess.com: template quân học từ ảnh "thế cờ ban đầu" do chính người dùng đưa (hiệu chuẩn).
- Hồ sơ hiệu chuẩn chỉ nằm trong bộ nhớ của tiến trình server (không ghi đĩa, không lưu ảnh), trừ khi người dùng chỉ định
  ``--profile`` (file .npz do ``python -m m0spike.cli calibrate`` tạo).
- Ô ``uncertain`` luôn được giữ là ``?`` (không bao giờ thành ô trống).
"""
from __future__ import annotations

import importlib
import os
import sys
import threading
from pathlib import Path

from .fen_builder import EMPTY, UNCERTAIN

SPIKE_ENV = "MOVETRACE_M0_PATH"
_m0 = None
_m0_error: str | None = None
_m0_lock = threading.Lock()


class RecognitionUnavailable(Exception):
    """Không nạp được M0 (thiếu thư mục spike/numpy/Pillow). Thông báo tiếng Việt."""


def spike_dir() -> Path:
    env = os.environ.get(SPIKE_ENV)
    return Path(env) if env else Path(__file__).resolve().parents[2] / "spikes" / "m0_screenshot"


def load_m0():
    """Nạp (lười) các module m0spike; trả namespace hoặc ném RecognitionUnavailable."""
    global _m0, _m0_error
    with _m0_lock:
        if _m0 is not None:
            return _m0
        if _m0_error:
            raise RecognitionUnavailable(_m0_error)
        d = spike_dir()
        try:
            if not (d / "m0spike").is_dir():
                raise ImportError(f"không thấy {d / 'm0spike'} (chạy từ bản clone của repo hoặc đặt {SPIKE_ENV})")
            if str(d) not in sys.path:
                sys.path.insert(0, str(d))

            class NS:
                pass
            ns = NS()
            for name in ("recognize", "profile", "config"):
                setattr(ns, name, importlib.import_module(f"m0spike.{name}"))
            _m0 = ns
            return ns
        except ImportError as exc:
            _m0_error = ("Nhận diện bàn cờ (M0) không khả dụng: " + str(exc)
                         + ". Cài: pip install -e \".[vision]\" (cần Pillow + numpy).")
            raise RecognitionUnavailable(_m0_error) from exc


class ProfileStore:
    """Giữ hồ sơ hiệu chuẩn hiện tại (trong bộ nhớ). Thread-safe."""

    def __init__(self):
        self._lock = threading.Lock()
        self._profile = None
        self._source = None        # "start_image" | "file"
        self._highlights = False

    def get(self):
        with self._lock:
            return self._profile

    def status(self) -> dict:
        with self._lock:
            p = self._profile
            if p is None:
                return {"calibrated": False, "labels_found": None, "highlights_calibrated": False, "source": None}
            return {"calibrated": True, "labels_found": p.labels is not None, "highlights_calibrated": self._highlights,
                    "source": self._source, "thresholds_version": p.thresholds_version,
                    "cell_px": round(float(p.diag.get("cell_px", 0)), 1) if p.diag else None}

    def reset(self):
        with self._lock:
            self._profile, self._source, self._highlights = None, None, False

    def calibrate_start(self, image) -> dict:
        m0 = load_m0()
        prof = m0.profile.calibrate(image)           # ném CalibrationError nếu không phải thế cờ ban đầu
        with self._lock:
            self._profile, self._source, self._highlights = prof, "start_image", False
        return self.status()

    def calibrate_highlight(self, image) -> dict:
        m0 = load_m0()
        with self._lock:
            base = self._profile
        if base is None:
            raise m0.profile.CalibrationError("cần hiệu chuẩn bằng ảnh thế cờ ban đầu trước")
        new = m0.profile.calibrate_highlights(base, image)
        with self._lock:
            self._profile, self._highlights = new, True
        return self.status()

    def load_file(self, path: str) -> dict:
        m0 = load_m0()
        prof = m0.profile.Profile.load(path)
        with self._lock:
            self._profile, self._source, self._highlights = prof, "file", bool(prof.tints)
        return self.status()


def open_image(data: bytes):
    """Giải mã bytes (đã qua inspect_image) thành ảnh PIL RGB cho M0 (EXIF, alpha -> nền trắng)."""
    return load_m0().recognize.load_image(data)


def calibration_error_type():
    return load_m0().profile.CalibrationError


def recognize_image(image, profile) -> dict:
    """Chạy M0 và đổi Reading thành JSON cho UI. ``cells`` theo thứ tự ảnh (hàng*8+cột)."""
    m0 = load_m0()
    rd = m0.recognize.recognize(image, profile)
    cells, reasons = [], {}
    for i, s in enumerate(rd.squares):
        lab = s["label"]
        if lab == "uncertain":
            cells.append(UNCERTAIN)
            reasons[str(i)] = s.get("reason", "")
        elif lab == "empty":
            cells.append(EMPTY)
        else:
            cells.append(lab[1] if lab[0] == "w" else lab[1].lower())
    n_unc = len(reasons)
    if rd.status == "ok":
        outcome = "ok"
    elif rd.status == "uncertain":
        outcome = "uncertain"
    elif rd.status == "too_small":
        outcome = "too_small"
    elif rd.status == "rejected":
        outcome = "rejected"
    else:
        outcome = "no_board"
    board_found = rd.grid is not None and len(cells) == 64 and outcome in ("ok", "uncertain")
    return {
        "status": outcome,                     # ok | uncertain | no_board | too_small | rejected
        "reason": rd.reason,
        "board_found": board_found,
        "cells": "".join(cells) if board_found else None,
        "uncertain": reasons if board_found else {},
        "uncertain_count": n_unc if board_found else 0,
        "orientation": rd.orientation if board_found else "unknown",
        "orientation_info": rd.orientation_info if board_found else {},
        "grid": ({"x0": rd.grid.x0, "y0": rd.grid.y0, "size": rd.grid.size, "cell": rd.grid.cell}
                 if rd.grid is not None else None),
        "seconds": round(rd.seconds, 3),
        "algorithm": {"name": "m0spike", "thresholds_version": m0.config.THRESHOLDS_VERSION,
                      "experimental": True, "validated_on": "synthetic_only"},
    }
