"""Pipeline nhận diện: ảnh -> Reading. Thiên về từ chối hơn là đoán."""
from __future__ import annotations

import io
import time
from dataclasses import dataclass, field

import numpy as np
from PIL import Image

from . import config as C
from .classify import analyze, decide, extract_cells
from .geometry import Grid, locate
from .orientation import detect
from .profile import Profile, _expected_colors


@dataclass
class Reading:
    status: str                      # ok | uncertain | no_board | too_small
    reason: str = ""
    grid: Grid | None = None
    orientation: str = "unknown"
    orientation_info: dict = field(default_factory=dict)
    squares: list = field(default_factory=list)   # 64 dict theo hàng ảnh
    seconds: float = 0.0

    @property
    def labels(self):
        return [s["label"] for s in self.squares]

    @property
    def uncertain(self):
        return [i for i, s in enumerate(self.squares) if s["label"] == "uncertain"]


def load_image(data) -> Image.Image:
    if isinstance(data, (bytes, bytearray)):
        data = Image.open(io.BytesIO(data))
    from PIL import ImageOps
    img = ImageOps.exif_transpose(data)
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bgc = Image.new("RGBA", img.size, (255, 255, 255, 255))
        img = Image.alpha_composite(bgc, img)
    return img.convert("RGB")


def recognize(data, profile: Profile, box: tuple | None = None) -> Reading:
    """box=(x0,y0,S): khung do người dùng chỉ định (thay cho tự định vị)."""
    t0 = time.perf_counter()
    img = load_image(data)
    arr = np.asarray(img)
    if box is None:
        grid, why = locate(arr, (profile.c_light, profile.c_dark))
        if grid is None:
            return Reading("too_small" if why == "too_small" else "no_board", why, seconds=time.perf_counter() - t0)
    else:
        grid = Grid(box[0], box[1], box[2], profile.c_light, profile.c_dark, 1.0, 1.0)
    if grid.cell < C.MIN_CELL_PX:
        return Reading("too_small", f"cell={grid.cell:.1f}px < {C.MIN_CELL_PX}", grid, seconds=time.perf_counter() - t0)
    cells = extract_cells(img, grid.x0, grid.y0, grid.cell)
    a = analyze(cells, _expected_colors(profile.c_light, profile.c_dark), profile.tints, profile.labels)
    sq = decide(a, profile)
    _downgrade_near_overlay(sq)
    ori, info = detect(cells, a["bg"], profile, a["near"])
    n_unc = sum(s["label"] == "uncertain" for s in sq)
    if n_unc == 0:
        st, why = "ok", ""
    elif n_unc > C.MAX_FLAGGED:
        st, why = "rejected", f"{n_unc} ô không xác định > {C.MAX_FLAGGED}: không xác định được phạm vi lỗi/che khuất"
    else:
        st, why = "uncertain", f"{n_unc} ô không xác định"
    return Reading(st, why, grid, ori, info, sq, time.perf_counter() - t0)


OVERLAY_REASONS = {"bg_mismatch", "ring_nonuniform", "extra_ink"}


def _downgrade_near_overlay(sq: list) -> None:
    """Ô 'empty' kề (4 hướng) một ô có dấu hiệu lớp phủ (nền sai màu/viền không đồng nhất/mực lạ) có thể bị
    chính lớp phủ đó che mà màu trùng màu ô -> không có bằng chứng -> uncertain. (Ô đơn lẻ bị phủ đúng màu ô,
    không kề ô nào lộ dấu hiệu, là giới hạn thông tin: ảnh giống hệt ô trống.)"""
    flagged = {i for i, s in enumerate(sq) if s["label"] == "uncertain" and s["reason"] in OVERLAY_REASONS}
    for i, s in enumerate(sq):
        if s["label"] != "empty":
            continue
        r, c = divmod(i, 8)
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            rr, cc = r + dr, c + dc
            if 0 <= rr < 8 and 0 <= cc < 8 and rr * 8 + cc in flagged:
                s.update(label="uncertain", reason="adjacent_to_overlay")
                break
