"""Phân tích 64 ô (vector hoá): nền, mực, silhouette, màu nội thất, so khớp template."""
from __future__ import annotations

import numpy as np
from PIL import Image

from . import config as C

N = C.CELL_N
PIECES = ("P", "N", "B", "R", "Q", "K")
_ring = np.ones((N, N), bool)
_ring[C.RING_W:-C.RING_W, C.RING_W:-C.RING_W] = False
_center = np.zeros((N, N), bool)
_center[C.SEED_LO:C.SEED_HI, C.SEED_LO:C.SEED_HI] = True
_corner = np.zeros((N, N), bool)
for ys in (slice(0, C.CORNER), slice(N - C.CORNER, N)):
    for xs in (slice(0, C.CORNER), slice(N - C.CORNER, N)):
        _corner[ys, xs] = True
_border = np.zeros((N, N), bool)
_border[0, :] = _border[-1, :] = _border[:, 0] = _border[:, -1] = True


def extract_cells(img: Image.Image, x0: float, y0: float, cs: float) -> np.ndarray:
    out = np.empty((64, N, N, 3), np.float32)
    for r in range(8):
        for c in range(8):
            ins = C.CELL_INSET * cs   # co vào để lệch lưới ~1px không kéo màu ô bên cạnh vào
            box = (x0 + c * cs + ins, y0 + r * cs + ins, x0 + (c + 1) * cs - ins, y0 + (r + 1) * cs - ins)
            out[r * 8 + c] = np.asarray(img.resize((N, N), Image.BILINEAR, box=box), np.float32)
    return out


def _dil(a):
    p = np.pad(a, ((0, 0), (1, 1), (1, 1)))
    o = a.copy()
    for dy in (0, 1, 2):
        for dx in (0, 1, 2):
            o |= p[:, dy:dy + N, dx:dx + N]
    return o


def _grow(seed, allowed):
    cur = seed & allowed
    for _ in range(N * 2):
        nxt = _dil(cur) & allowed
        if (nxt == cur).all():
            break
        cur = nxt
    return cur


def _tint_match(bg: np.ndarray, tints: dict | None) -> np.ndarray:
    """Nền lệch màu ô kỳ vọng chỉ được chấp nhận nếu khớp một màu highlight ĐÃ HỌC từ ảnh hiệu chuẩn (theo parity)."""
    ok = np.zeros(64, bool)
    if not tints:
        return ok
    for i in range(64):
        for col in tints.get("light" if (i // 8 + i % 8) % 2 == 0 else "dark", []):
            if np.abs(bg[i] - np.array(col, np.float32)).max() <= C.BG_TOL:
                ok[i] = True
                break
    return ok


def _cblock(k: int) -> np.ndarray:
    m = np.zeros((N, N), bool)
    ys = slice(0, C.CORNER) if k in (0, 1) else slice(N - C.CORNER, N)
    xs = slice(0, C.CORNER) if k in (0, 2) else slice(N - C.CORNER, N)
    m[ys, xs] = True
    return m


def _dilate2d(m: np.ndarray, r: int) -> np.ndarray:
    p = np.pad(m, r)
    out = np.zeros_like(m)
    h, w = m.shape
    for dy in range(2 * r + 1):
        for dx in range(2 * r + 1):
            out |= p[dy:dy + h, dx:dx + w]
    return out


def label_zone_mask(labels: dict | None) -> np.ndarray:
    """(64,N,N): vùng ĐƯỢC PHÉP có mực nhãn tọa độ = vết (footprint) của glyph kỳ vọng, KHÔNG phải cả khối góc.
    Ô cột trái: số hạng (8-r) hoặc (r+1) tùy hướng (hai giả thuyết); ô hàng dưới: chữ cái cột c hoặc 7-c.
    Vết = glyph đã học (hiệu chuẩn) giãn GLYPH_FOOTPRINT_PX; mực lạ ngoài vết (vd quân kéo ở đỉnh lưới) vẫn bị đếm."""
    z = np.zeros((64, N, N), bool)
    if not labels:
        return z
    gl = labels["glyphs"]

    def put(i, k, glyph_keys):
        blk = _cblock(k)
        ys, xs = np.where(blk)
        y0, x0 = ys.min(), xs.min()
        for key in glyph_keys:
            fp = _dilate2d(gl[key] > C.GLYPH_INK_MIN, C.GLYPH_FOOTPRINT_PX)
            z[i, y0:y0 + fp.shape[0], x0:x0 + fp.shape[1]] |= fp

    for i in range(64):
        r, c = divmod(i, 8)
        if c == 0:
            put(i, labels["rank_corner"], {str(8 - r), str(r + 1)})
        if r == 7:
            put(i, labels["file_corner"], {"abcdefgh"[c], "abcdefgh"[7 - c]})
    return z


def analyze(cells: np.ndarray, expected: np.ndarray, tints: dict | None = None, labels: dict | None = None) -> dict:
    """cells (64,N,N,3); expected (64,3) màu ô kỳ vọng theo parity; tints: highlight đã học (hoặc None)."""
    ringpix = cells[:, _ring, :]
    bg = np.median(ringpix, axis=1)
    uni = (np.abs(ringpix - bg[:, None, :]).max(-1) <= C.RING_UNIFORM_TOL).mean(1)
    bg_dev = np.abs(bg - expected).max(-1)
    bg_ok = bg_dev <= C.BG_TOL
    tinted = (~bg_ok) & (uni >= C.RING_UNIFORM_FRAC) & _tint_match(bg, tints)
    ring_ok = uni >= C.RING_UNIFORM_FRAC
    diff = np.abs(cells - bg[:, None, None, :]).max(-1)
    mask = diff > C.MASK_T
    seed = mask & _center
    seed_n = seed.reshape(64, -1).sum(1)
    comp = _grow(seed, mask)
    out = _grow(_border[None] & ~comp, ~comp)
    sil = ~out
    near = sil
    for _ in range(3):
        near = _dil(near)
    extra = (mask & ~near & ~label_zone_mask(labels)).reshape(64, -1).sum(1) / (N * N)
    # silhouette 24x24 (khối 2x2)
    s24 = sil.reshape(64, N // 2, 2, N // 2, 2).mean((2, 4)) >= 0.5
    # màu nội thất: erode 3 lần
    inter = sil.copy()
    for _ in range(3):
        p = np.pad(inter, ((0, 0), (1, 1), (1, 1)), constant_values=False)
        e = inter.copy()
        for dy in (0, 1, 2):
            for dx in (0, 1, 2):
                e &= p[:, dy:dy + N, dx:dx + N]
        inter = e
    # hình học silhouette (48x48): hộp bao + trọng tâm -> phát hiện quân lệch tâm/khác cỡ (quân kéo, che một phần)
    idx = np.arange(N)
    gs = sil & ~_corner[None]   # bỏ khối góc: glyph tọa độ dính vào quân không làm lệch số đo
    tot = np.maximum(gs.reshape(64, -1).sum(1), 1)

    def extent(counts):   # khoảng giữa phân vị 3% và 97% (bền với phần nhô mảnh/glyph dính vào quân)
        cum = np.cumsum(counts, 1) / tot[:, None]
        return (cum >= C.EXTENT_Q).argmax(1), (cum >= 1 - C.EXTENT_Q).argmax(1)

    x_lo, x_hi = extent(gs.sum(1))
    y_lo, y_hi = extent(gs.sum(2))
    geom = np.stack([(gs * idx[None, None, :]).sum((1, 2)) / tot, (gs * idx[None, :, None]).sum((1, 2)) / tot,
                     (x_hi - x_lo + 1).astype(np.float32), (y_hi - y_lo + 1).astype(np.float32)], 1)  # cx, cy, w, h
    lum = cells @ np.array([0.299, 0.587, 0.114], np.float32)
    lum_med = np.zeros(64, np.float32)
    for i in range(64):
        m = inter[i] if inter[i].sum() >= 8 else sil[i]
        lum_med[i] = np.median(lum[i][m]) if m.any() else 0.0
    return dict(geom=geom, bg=bg, uni=uni, bg_ok=bg_ok, tinted=tinted, ring_ok=ring_ok, bg_dev=bg_dev, seed_n=seed_n,
                extra=extra, near=near, diff=diff, s24=s24, area=s24.reshape(64, -1).mean(1), lum=lum_med, mask=mask)


def _shift_variants(t: np.ndarray):
    S = C.SHIFTS
    p = np.pad(t, S)
    h = t.shape[0]
    return np.stack([p[S + dy:S + dy + h, S + dx:S + dx + h] for dy in range(-S, S + 1) for dx in range(-S, S + 1)])


def make_template_bank(templates: dict) -> tuple:
    """templates: {'wP': float 24x24 binary, ...} -> (bank (K,576), keys list[(label, nshift)])"""
    rows, keys = [], []
    for lab, t in templates.items():
        v = _shift_variants(t.astype(np.float32))
        rows.append(v.reshape(len(v), -1))
        keys += [lab] * len(v)
    return np.concatenate(rows), keys


def match(s24: np.ndarray, templates: dict) -> np.ndarray:
    """IoU tốt nhất (qua dịch) giữa mỗi silhouette và mỗi template. Trả (64, nlabels) + nhãn."""
    bank, keys = make_template_bank(templates)
    s = s24.reshape(64, -1).astype(np.float32)
    inter = s @ bank.T
    union = s.sum(1, keepdims=True) + bank.sum(1)[None] - inter
    iou = inter / np.maximum(union, 1)
    labs = list(templates.keys())
    out = np.zeros((64, len(labs)), np.float32)
    keys_arr = np.array(keys)
    for j, lab in enumerate(labs):
        out[:, j] = iou[:, keys_arr == lab].max(1)
    return out, labs


def decide(a: dict, profile, tint_overflow: bool = False) -> list[dict]:
    """Quyết định từng ô: label/iou/margin/color_conf/reason. Không đoán: không đủ chắc -> 'uncertain'."""
    iou, labs = match(a["s24"], profile.templates)
    mid = (profile.lum_white + profile.lum_black) / 2
    half = max(1e-6, (profile.lum_white - profile.lum_black) / 2)
    res = []
    for i in range(64):
        r = dict(label="uncertain", iou=0.0, margin=0.0, color_conf=0.0, top1=None, top2=None, reason="")
        if not a["bg_ok"][i] and not a["tinted"][i]:
            r["reason"] = "bg_mismatch" if a["ring_ok"][i] else "ring_nonuniform"
            res.append(r)
            continue
        if not a["ring_ok"][i]:
            r["reason"] = "ring_nonuniform"
            res.append(r)
            continue
        if a["seed_n"][i] <= C.EMPTY_SEED_MAX:
            if a["extra"][i] > C.EXTRA_INK_MAX:
                r["reason"] = "extra_ink"
            else:
                r.update(label="empty", reason="tinted_bg" if a["tinted"][i] else "")
            res.append(r)
            continue
        if a["extra"][i] > C.EXTRA_INK_MAX:
            r["reason"] = "extra_ink"
            res.append(r)
            continue
        # loại quân: max qua hai màu
        types = {}
        for j, lab in enumerate(labs):
            t = lab[1]
            if iou[i, j] > types.get(t, (-1, None))[0]:
                types[t] = (float(iou[i, j]), lab)
        order = sorted(types.items(), key=lambda kv: -kv[1][0])
        (t1, (s1, lab1)), (t2, (s2, lab2)) = order[0], order[1]
        r.update(iou=s1, margin=s1 - s2, top1=lab1, top2=lab2)
        cs = (a["lum"][i] - mid) / half
        r["color_conf"] = float(min(1.0, abs(cs)))
        colour = "w" if cs > 0 else "b"
        tmpl_area = profile.areas[lab1]
        ratio = a["area"][i] / max(tmpl_area, 1e-6)
        if s1 < C.TAU_IOU:
            r["reason"] = "low_iou"
        elif s1 - s2 < C.TAU_MARGIN:
            r["reason"] = "low_margin"
        elif abs(cs) < C.TAU_COLOR:
            r["reason"] = "color_ambiguous"
        elif not (C.AREA_MIN <= ratio <= C.AREA_MAX):
            r["reason"] = "area_out_of_range"
        elif not _geom_ok(a["geom"][i], profile.geom.get(colour + t1)):
            r["reason"] = "geometry_off"
        else:
            # màu theo độ sáng quyết định; nhãn = loại quân thắng + màu đó (template của màu đó phải khớp đủ)
            lab = colour + t1
            j = labs.index(lab)
            if iou[i, j] < C.TAU_IOU:
                r["reason"] = "color_shape_conflict"
            else:
                r.update(label=lab, reason="")
        res.append(r)
    return res


def _geom_ok(g, tg) -> bool:
    """Quân thật nằm đúng tâm ô và đúng cỡ template; lệch tâm/khác cỡ -> không tin (quân kéo, che một phần)."""
    if tg is None:
        return False
    return (abs(g[0] - tg[0]) <= C.GEOM_CENTROID_PX and abs(g[1] - tg[1]) <= C.GEOM_CENTROID_PX
            and abs(g[2] / tg[2] - 1) <= C.GEOM_SCALE_TOL and abs(g[3] / tg[3] - 1) <= C.GEOM_SCALE_TOL)
