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
    geom: dict = field(default_factory=dict)      # 'wP' -> (cx, cy, w, h) trung bình khi hiệu chuẩn
    tints: dict = field(default_factory=dict)     # {'light': [rgb..], 'dark': [rgb..]} học từ ảnh highlight
    thresholds_version: str = C.THRESHOLDS_VERSION

    def save(self, path: str):
        arrs = {f"tpl_{k}": v for k, v in self.templates.items()}
        meta = dict(c_light=self.c_light, c_dark=self.c_dark, areas=self.areas, lum_white=self.lum_white,
                    lum_black=self.lum_black, diag=self.diag, geom=self.geom, tints=self.tints, thresholds_version=self.thresholds_version,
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
                       meta["lum_black"], labels, meta["diag"], {k: tuple(v) for k, v in meta.get("geom", {}).items()}, meta.get("tints", {}), meta["thresholds_version"])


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
    tpl, areas, inst, geom = {}, {}, {}, {}
    for lab in set(x for x in lay if x != "empty"):
        idx = [i for i in range(64) if lay[i] == lab]
        t = a["s24"][idx].mean(0)
        tpl[lab] = (t >= 0.5).astype(np.float32)
        areas[lab] = float(tpl[lab].mean())
        inst[lab] = idx
        geom[lab] = tuple(float(v) for v in a["geom"][idx].mean(0))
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
    return Profile(grid.c_light, grid.c_dark, tpl, areas, lw, lb, labels, diag, geom)


def calibrate_highlights(profile: Profile, img: Image.Image) -> Profile:
    """Học màu ô được highlight (nước vừa đi...) từ MỘT ảnh có highlight của cùng theme. Không có bước này,
    mọi ô lệch màu nền đều bị coi là bằng chứng không đáng tin (fail-closed). Chỉ học ô có viền đồng nhất và
    không có mực ở vùng giữa ô lệch hẳn (tránh học nhầm popup/mũi tên)."""
    arr = np.asarray(img.convert("RGB"))
    grid, why = locate(arr, (profile.c_light, profile.c_dark))
    if grid is None:
        raise CalibrationError(f"không tìm thấy lưới trong ảnh highlight ({why})")
    cells = extract_cells(img.convert("RGB"), grid.x0, grid.y0, grid.cell)
    a = analyze(cells, _expected_colors(profile.c_light, profile.c_dark), None)
    found = {"light": [], "dark": []}
    for i in range(64):
        if a["bg_ok"][i] or a["uni"][i] < C.RING_UNIFORM_FRAC:
            continue
        found["light" if (i // 8 + i % 8) % 2 == 0 else "dark"].append(tuple(float(v) for v in a["bg"][i]))
    n = len(found["light"]) + len(found["dark"])
    if n == 0:
        raise CalibrationError("ảnh không có ô highlight nào (nền mọi ô đúng màu ô)")
    if n > 4:
        raise CalibrationError(f"quá nhiều ô lệch màu ({n} > 4): ảnh highlight phải chỉ có nước vừa đi")
    if not found["light"] or not found["dark"]:
        raise CalibrationError("ảnh highlight phải có ít nhất một ô sáng và một ô tối được highlight (để kiểm tra đúng là lớp phủ highlight)")
    new = {}
    for k, v in found.items():
        arrv = np.array(v)
        if len(v) > 1 and np.abs(arrv - arrv.mean(0)).max() > C.BG_TOL:
            raise CalibrationError(f"màu highlight không nhất quán giữa các ô {k}")
        new[k] = [tuple(float(x) for x in arrv.mean(0))]
    # Mô hình lớp phủ trong suốt: obs = k*base + (1-k)*T, cùng T cho hai loại ô -> obs_sáng - obs_tối = k*(sáng - tối).
    # Popup đục cùng màu lên cả hai loại ô cho k = 0 (không giữ nền ô) -> bị từ chối, không học nhầm popup thành highlight.
    L, D = np.array(profile.c_light, np.float32), np.array(profile.c_dark, np.float32)
    ol, od = np.array(new["light"][0], np.float32), np.array(new["dark"][0], np.float32)
    k = (ol - od) / (L - D)
    if k.max() - k.min() > 0.2 or not (0.1 <= float(k.mean()) <= 0.9):
        raise CalibrationError(f"màu các ô lệch không giống lớp phủ trong suốt (k={k.round(2).tolist()}): có thể là popup/vật che, không học làm highlight")
    import dataclasses
    return dataclasses.replace(profile, tints=new)
