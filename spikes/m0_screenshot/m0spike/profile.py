"""Profile: hiệu chuẩn từ screenshot thế cờ ban đầu (Trắng ở dưới). Lưu/đọc .npz."""
from __future__ import annotations

import io
import json
from dataclasses import dataclass, field

import numpy as np
from PIL import Image

from . import config as C
from .classify import analyze, extract_cells
CELL_N = C.CELL_N
from .geometry import locate

START_ROWS = {0: "RNBQKBNR", 7: "RNBQKBNR"}


def start_layout() -> list[str]:
    lay = ["empty"] * 64
    for c in range(8):
        lay[c] = "b" + "RNBQKBNR"[c]
        lay[8 + c] = "bP"
        lay[48 + c] = "wP"
        lay[56 + c] = "w" + "RNBQKBNR"[c]
    return lay


class CalibrationError(Exception):
    pass


@dataclass
class Profile:
    c_light: tuple
    c_dark: tuple
    templates: dict            # 'wP' -> float 24x24 (0/1)
    areas: dict                # 'wP' -> diện tích tương đối
    lum_white: float
    lum_black: float
    labels: dict | None        # {rank_corner, file_corner, glyphs{'1','8','a','h'}->16x16} hoặc None
    diag: dict = field(default_factory=dict)
    thresholds_version: str = C.THRESHOLDS_VERSION

    def save(self, path: str):
        arrs = {f"tpl_{k}": v for k, v in self.templates.items()}
        meta = dict(c_light=self.c_light, c_dark=self.c_dark, areas=self.areas, lum_white=self.lum_white,
                    lum_black=self.lum_black, diag=self.diag, thresholds_version=self.thresholds_version,
                    labels=None if self.labels is None else dict(rank_corner=self.labels["rank_corner"], file_corner=self.labels["file_corner"]))
        if self.labels:
            for k, v in self.labels["glyphs"].items():
                arrs[f"gly_{k}"] = v
        np.savez_compressed(path, meta=np.frombuffer(json.dumps(meta).encode(), np.uint8), **arrs)

    @staticmethod
    def load(path: str) -> "Profile":
        z = np.load(path)
        meta = json.loads(bytes(z["meta"]).decode())
        tpl = {k[4:]: z[k] for k in z.files if k.startswith("tpl_")}
        labels = None
        if meta["labels"]:
            labels = dict(meta["labels"], glyphs={k[4:]: z[k] for k in z.files if k.startswith("gly_")})
        return Profile(tuple(meta["c_light"]), tuple(meta["c_dark"]), tpl, meta["areas"], meta["lum_white"],
                       meta["lum_black"], labels, meta["diag"], meta["thresholds_version"])


def _expected_colors(cl, cd):
    return np.array([cl if (i // 8 + i % 8) % 2 == 0 else cd for i in range(64)], np.float32)


def _corner_slices(k):
    n, c = CELL_N, C.CORNER
    ys = slice(0, c) if k in (0, 1) else slice(n - c, n)
    xs = slice(0, c) if k in (0, 2) else slice(n - c, n)
    return ys, xs   # k: 0=TL 1=TR 2=BL 3=BR


def ink(cell, bg, k, near=None):
    """Mực của glyph ở góc k; near (mặt nạ quân) -> bỏ pixel thuộc quân để không làm bẩn glyph."""
    ys, xs = _corner_slices(k)
    v = (np.abs(cell[ys, xs] - bg).max(-1) / 255.0).astype(np.float32)
    if near is not None:
        v = v * (~near[ys, xs])
    return v


def calibrate(img: Image.Image) -> Profile:
    """Ảnh phải là thế cờ ban đầu, Trắng ở dưới. Lỗi -> CalibrationError (không đoán)."""
    arr = np.asarray(img.convert("RGB"))
    grid, why = locate(arr, None)
    if grid is None:
        raise CalibrationError(f"không tìm thấy lưới bàn cờ ({why})")
    cells = extract_cells(img.convert("RGB"), grid.x0, grid.y0, grid.cell)
    a = analyze(cells, _expected_colors(grid.c_light, grid.c_dark))
    lay = start_layout()
    for i in range(64):
        if lay[i] == "empty" and a["seed_n"][i] > 0:
            raise CalibrationError(f"ô ảnh {divmod(i, 8)} lẽ ra trống ở thế ban đầu nhưng có mực: đây có phải thế cờ ban đầu, Trắng ở dưới?")
        if lay[i] != "empty" and a["seed_n"][i] == 0:
            raise CalibrationError(f"ô ảnh {divmod(i, 8)} lẽ ra có quân ở thế ban đầu nhưng trống")
    tpl, areas, inst = {}, {}, {}
    for lab in set(x for x in lay if x != "empty"):
        idx = [i for i in range(64) if lay[i] == lab]
        t = a["s24"][idx].mean(0)
        tpl[lab] = (t >= 0.5).astype(np.float32)
        areas[lab] = float(tpl[lab].mean())
        inst[lab] = idx
    lw = float(np.median([a["lum"][i] for i in range(64) if lay[i].startswith("w")]))
    lb = float(np.median([a["lum"][i] for i in range(64) if lay[i].startswith("b")]))
    if lw - lb < 40:
        raise CalibrationError(f"quân trắng/đen không tách được theo độ sáng nội thất ({lw:.0f} vs {lb:.0f})")
    # tự nhất quán: IoU từng instance với template của nó
    self_iou = {}
    for lab, idx in inst.items():
        v = []
        for i in idx:
            s = a["s24"][i].astype(np.float32)
            t = tpl[lab]
            v.append(float((s * t).sum() / max(1.0, ((s + t) > 0).sum())))
        self_iou[lab] = round(min(v), 3)
    # nhãn tọa độ
    def presence(i, k):
        ys, xs = _corner_slices(k)
        return float(((a["diff"][i] > C.LABEL_T) & ~a["near"][i])[ys, xs].mean())
    labels = None
    left, bottom = [r * 8 for r in range(8)], [56 + c for c in range(8)]
    rk = [sum(presence(i, k) >= C.LABEL_PRESENCE for i in left) for k in range(4)]
    fk = [sum(presence(i, k) >= C.LABEL_PRESENCE for i in bottom) for k in range(4)]
    rc, fc = int(np.argmax(rk)), int(np.argmax(fk))
    if rk[rc] >= 6 and fk[fc] >= 6 and sorted(rk)[-2] <= 3 and sorted(fk)[-2] <= 3:
        g = lambda i, k: ink(cells[i], a["bg"][i], k, a["near"][i])
        gly = {str(8 - r): g(r * 8, rc) for r in range(8)}
        gly.update({"abcdefgh"[c]: g(56 + c, fc) for c in range(8)})
        labels = dict(rank_corner=rc, file_corner=fc, glyphs=gly)
    diag = dict(grid=[grid.x0, grid.y0, grid.size], cell_px=grid.cell, parity_ok=grid.parity_ok,
                self_iou_min=self_iou, lum=[lw, lb], labels_found=labels is not None,
                rank_corner_counts=rk, file_corner_counts=fk)
    return Profile(grid.c_light, grid.c_dark, tpl, areas, lw, lb, labels, diag)
