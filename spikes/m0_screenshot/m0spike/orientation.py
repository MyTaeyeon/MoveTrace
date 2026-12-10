"""Hướng bàn cờ từ glyph nhãn tọa độ: giải mã 8 số hạng (cột trái) + 8 chữ cái (hàng dưới), bỏ phiếu.
Không đủ tín hiệu -> 'unknown' (không chọn mặc định)."""
from __future__ import annotations

import numpy as np

from . import config as C
from .profile import ink


def ncc(a, b):
    a = a.ravel() - a.mean()
    b = b.ravel() - b.mean()
    d = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(a @ b / d) if d > 1e-6 else 0.0


def ncc_shift(a, g, s=2):
    """NCC tốt nhất khi dịch glyph +-s px (nhãn lệch vài px do sai số lưới)."""
    n = a.shape[0]
    pg = np.pad(g, s)
    best = -1.0
    for dy in range(2 * s + 1):
        for dx in range(2 * s + 1):
            best = max(best, ncc(a, pg[dy:dy + n, dx:dx + n]))
    return best


def _decode(patch, glyphs: dict):
    sc = sorted(((ncc_shift(patch, g), k) for k, g in glyphs.items()), reverse=True)
    (s1, k1), (s2, _) = sc[0], sc[1]
    return (k1 if (s1 >= C.GLYPH_MIN and s1 - s2 >= C.GLYPH_GAP) else None), s1, s1 - s2


def detect(cells, bg, profile, near=None):
    """Trả (orientation, info)."""
    if profile.labels is None:
        return "unknown", dict(reason="profile_without_labels")
    L = profile.labels
    rg = {k: v for k, v in L["glyphs"].items() if k.isdigit()}
    fg = {k: v for k, v in L["glyphs"].items() if k.isalpha()}
    rc, fc = L["rank_corner"], L["file_corner"]
    votes_w = votes_b = decoded = 0
    for r in range(8):
        i = r * 8
        k, _, _ = _decode(ink(cells[i], bg[i], rc, None if near is None else near[i]), rg)
        if k is not None:
            decoded += 1
            votes_w += int(k) == 8 - r
            votes_b += int(k) == r + 1
    for c in range(8):
        i = 56 + c
        k, _, _ = _decode(ink(cells[i], bg[i], fc, None if near is None else near[i]), fg)
        if k is not None:
            decoded += 1
            votes_w += k == "abcdefgh"[c]
            votes_b += k == "abcdefgh"[7 - c]
    info = dict(votes_white=int(votes_w), votes_black=int(votes_b), decoded=decoded)
    if decoded < C.ORI_MIN_DECODED:
        info["reason"] = "no_labels_in_image" if decoded == 0 else "too_few_glyphs"
        return "unknown", info
    if votes_w >= C.ORI_MIN_VOTES and votes_b <= C.ORI_MAX_OTHER:
        return "white_bottom", info
    if votes_b >= C.ORI_MIN_VOTES and votes_w <= C.ORI_MAX_OTHER:
        return "black_bottom", info
    info["reason"] = "ambiguous"
    return "unknown", info
