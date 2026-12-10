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
    a = analyze(cells, _expected_colors(profile.c_light, profile.c_dark))
    sq = decide(a, profile)
    ori, info = detect(cells, a["bg"], profile, a["near"])
    st = "ok" if all(s["label"] != "uncertain" for s in sq) else "uncertain"
    return Reading(st, "", grid, ori, info, sq, time.perf_counter() - t0)
