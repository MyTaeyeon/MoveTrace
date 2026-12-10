"""Quy tắc chấp nhận -> placement. CHỈ dùng trong spike để kiểm chứng "không tạo FEN khi còn ô chưa xác định".
Không phải API sản phẩm. Hàm này là cổng duy nhất biến Reading thành trường 1 của FEN."""
from __future__ import annotations

from .geometry import map_to_square
from .recognize import Reading


class BoardNotAccepted(Exception):
    """Ảnh không đủ bằng chứng để tạo placement."""


def accept_reasons(r: Reading, orientation: str | None = None) -> list[str]:
    """Các lý do KHÔNG chấp nhận (rỗng = chấp nhận). Quy tắc chấp nhận:
    R1 có lưới 8x8 đủ tin cậy; R2 đủ 64 ô đều xác định (không uncertain); R3 status 'ok';
    R4 hướng xác định: tự phát hiện hoặc do người dùng chỉ định, và không mâu thuẫn nhau.
    Người dùng xác nhận bàn cờ KHÔNG thay thế R1-R3."""
    why = []
    if r.status != "ok":
        why.append(f"status={r.status}" + (f" ({r.reason})" if r.reason else ""))
    if len(r.squares) != 64:
        why.append("không có đủ 64 ô")
    elif r.uncertain:
        why.append(f"{len(r.uncertain)} ô uncertain")
    if orientation not in (None, "white_bottom", "black_bottom"):
        why.append(f"orientation không hợp lệ: {orientation!r}")
    elif r.orientation == "unknown" and orientation is None:
        why.append("hướng bàn cờ chưa xác định (cần người dùng chọn)")
    elif orientation and r.orientation != "unknown" and orientation != r.orientation:
        why.append(f"hướng người dùng ({orientation}) mâu thuẫn hướng tự phát hiện ({r.orientation})")
    return why


def placement_field(r: Reading, orientation: str | None = None) -> str:
    why = accept_reasons(r, orientation)
    if why:
        raise BoardNotAccepted("; ".join(why))
    ori = orientation or r.orientation
    sq = {map_to_square(i // 8, i % 8, ori): s["label"] for i, s in enumerate(r.squares)}
    rows = []
    for rank in range(8, 0, -1):
        out, empty = "", 0
        for f in "abcdefgh":
            lab = sq[f"{f}{rank}"]
            if lab == "empty":
                empty += 1
                continue
            out += (str(empty) if empty else "") + (lab[1] if lab[0] == "w" else lab[1].lower())
            empty = 0
        rows.append(out + (str(empty) if empty else ""))
    return "/".join(rows)
