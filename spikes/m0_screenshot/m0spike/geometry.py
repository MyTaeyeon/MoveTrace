"""Định vị lưới 8x8 + ánh xạ toạ độ. Chỉ Pillow/numpy."""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

import numpy as np

from . import config as C


@dataclass
class Grid:
    x0: float
    y0: float
    size: float           # cạnh bàn cờ (px)
    c_light: tuple
    c_dark: tuple
    line_score: float     # độ sắc của các đường lưới (0..1)
    parity_ok: float      # tỉ lệ ô khớp màu kỳ vọng
    sx: float = 0.0
    sy: float = 0.0

    @property
    def cell(self) -> float:
        return self.size / 8


def map_to_square(row: int, col: int, orientation: str) -> str:
    """Ô cờ (a1..h8) của ô ảnh (row, col) 0-index từ trên-trái."""
    files = "abcdefgh"
    if orientation == "white_bottom":
        return f"{files[col]}{8 - row}"
    if orientation == "black_bottom":
        return f"{files[7 - col]}{row + 1}"
    raise ValueError(f"orientation không hợp lệ: {orientation!r}")


def _near(arr, c, tol):
    return (np.abs(arr.astype(np.int16) - np.array(c, np.int16)).max(-1) <= tol)


def _top_colors(arr, k=8):
    q = (arr >> 4).astype(np.int32)
    code = ((q[..., 0] << 8) | (q[..., 1] << 4) | q[..., 2]).ravel()
    cnt = np.bincount(code, minlength=4096)
    out = []
    for b in np.argsort(cnt)[::-1][:k]:
        if cnt[b] < 0.004 * code.size:
            break
        m = code == b
        out.append(tuple(int(round(arr.reshape(-1, 3)[m, ch].mean())) for ch in range(3)))
    return out


def _longest_run(counts, frac=0.25, gap=2):
    thr = frac * counts.max()
    if counts.max() <= 0:
        return None
    idx = np.where(counts >= thr)[0]
    if idx.size == 0:
        return None
    cuts = np.where(np.diff(idx) > gap + 1)[0]
    segs = np.split(idx, cuts + 1)
    seg = max(segs, key=len)
    return int(seg[0]), int(seg[-1]) + 1


def _edge_profile(arr, cl, cd, rows, cols, axis):
    """Tổng |dt| theo trục, t = vị trí trên đoạn dark->light; chỉ tính pixel gần đoạn đó."""
    sub = arr[rows[0]:rows[1], cols[0]:cols[1]].astype(np.float32)
    cl, cd = np.array(cl, np.float32), np.array(cd, np.float32)
    v = cl - cd
    n2 = float((v * v).sum()) or 1.0
    t = ((sub - cd) @ v) / n2
    proj = cd + t[..., None] * v
    valid = np.abs(sub - proj).max(-1) <= C.COLOR_TOL
    t = np.clip(t, 0, 1)
    if axis == 1:   # biên dọc: đạo hàm theo x
        dt = np.abs(np.diff(t, axis=1)) * (valid[:, 1:] & valid[:, :-1])
        prof = dt.sum(0)  # dt[i] = giữa pixel i và i+1 -> biên tại i+1
        return np.concatenate([[0], prof])
    dt = np.abs(np.diff(t, axis=0)) * (valid[1:] & valid[:-1])
    return np.concatenate([[0], dt.sum(1)])


def _fit_axis(prof, start, size, rng_start, rng_size):
    """Tìm (x0, S) cực đại hoá tổng độ sắc tại 9 đường lưới."""
    p = np.convolve(prof, [0.25, 0.5, 0.25], mode="same")
    best, bs = (-1.0, start, size), None
    ks = np.arange(9)
    n = len(prof)
    for s in np.arange(size - rng_size, size + rng_size + 0.01, 0.5):
        for x in range(int(start) - rng_start, int(start) + rng_start + 1):
            pos = np.rint(x + ks * s / 8).astype(int)
            if pos.min() < 0 or pos.max() >= n:
                continue
            sc = float(p[pos].sum())
            if sc > best[0]:
                best = (sc, x, s)
    return best


def _parity_ok(arr, g_x0, g_y0, cs, cl, cd):
    H, W = arr.shape[:2]
    ok = 0
    inset = max(2.0, 0.15 * cs)
    for r in range(8):
        for c in range(8):
            exp = cl if (r + c) % 2 == 0 else cd
            hits = 0
            for fx, fy in ((inset, inset), (cs - inset, inset), (inset, cs - inset), (cs - inset, cs - inset)):
                x, y = int(g_x0 + c * cs + fx), int(g_y0 + r * cs + fy)
                if 0 <= x < W and 0 <= y < H and np.abs(arr[y, x].astype(int) - np.array(exp)).max() <= C.COLOR_TOL:
                    hits += 1
            ok += hits >= 3
    return ok / 64.0


def _locate_pair(arr, small, f, cl, cd):
    m = _near(small, cl, C.COLOR_TOL) | _near(small, cd, C.COLOR_TOL)
    ry, rx = _longest_run(m.sum(1)), _longest_run(m.sum(0))
    if ry is None or rx is None:
        return None
    h, w = ry[1] - ry[0], rx[1] - rx[0]
    if min(h, w) * f < 8 * C.MIN_CELL_PX * 0.5 or abs(h - w) > 0.15 * max(h, w):
        return None
    H, W = arr.shape[:2]
    pad = f + 4
    r0, r1 = max(0, ry[0] * f - pad), min(H, ry[1] * f + pad)
    c0, c1 = max(0, rx[0] * f - pad), min(W, rx[1] * f + pad)
    px = _edge_profile(arr, cl, cd, (r0, r1), (c0, c1), 1)
    py = _edge_profile(arr, cl, cd, (r0, r1), (c0, c1), 0)
    sx0, sw = rx[0] * f - c0, w * f
    sy0, sh = ry[0] * f - r0, h * f
    rs, rz = f + 3, 8 + f
    bx, x0, Sx = _fit_axis(px, sx0, sw, rs, rz)
    by, y0, Sy = _fit_axis(py, sy0, sh, rs, rz)
    if abs(Sx - Sy) > C.GRID_SQUARE_TOL * max(Sx, Sy):
        return ("not_square", None)
    S = (Sx + Sy) / 2
    gx, gy = x0 + c0, y0 + r0
    par = _parity_ok(arr, gx, gy, S / 8, cl, cd)
    # độ sắc chuẩn hoá: trung bình tại 9 đường / cực đại có thể (chiều dài đường ~ S)
    ls = float(min(1.0, (bx + by) / 2 / (9 * 0.5 * S)))
    return ("ok", Grid(gx, gy, S, cl, cd, ls, par, Sx, Sy))


def locate(arr: np.ndarray, colors: tuple | None = None):
    """Trả (Grid | None, reason). colors=(c_light, c_dark) nếu đã biết (có profile)."""
    H, W = arr.shape[:2]
    if min(H, W) < 8 * C.MIN_CELL_PX * 0.9:
        return None, "too_small"
    f = max(1, int(round(max(H, W) / 640)))
    small = arr[::f, ::f]
    if colors is not None:
        pairs = [colors]
    else:
        cols = _top_colors(small)
        pairs = []
        for a, b in combinations(cols, 2):
            if np.abs(np.array(a) - np.array(b)).max() >= 25:
                pairs.append((a, b) if sum(a) > sum(b) else (b, a))
    best, reason = None, "no_board"
    for cl, cd in pairs:
        res = _locate_pair(arr, small, f, cl, cd)
        if res is None:
            continue
        if res[0] == "not_square":
            reason = "not_square"
            continue
        g = res[1]
        if g.parity_ok >= C.GRID_MIN_PARITY and (best is None or (g.parity_ok, g.line_score) > (best.parity_ok, best.line_score)):
            best = g
    if best is None:
        return None, reason
    return best, "ok"
