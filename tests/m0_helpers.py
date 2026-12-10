"""Hỗ trợ test Screenshot → FEN: dựng ảnh TỔNG HỢP bằng bộ dựng của spike M0 (sprite tự vẽ, không dùng tài sản chess.com)."""
import io
import random

import chess
import pytest

from movetrace.ui import recognition


def require_m0():
    """Bỏ qua test nếu không nạp được M0 (thiếu spike/numpy/Pillow)."""
    pytest.importorskip("PIL")
    pytest.importorskip("numpy")
    try:
        recognition.load_m0()
    except recognition.RecognitionUnavailable as exc:  # pragma: no cover
        pytest.skip(str(exc))
    import m0spike.dataset as dataset
    import m0spike.render as render
    return render, dataset


def png(img) -> bytes:
    b = io.BytesIO()
    img.save(b, "PNG")
    return b.getvalue()


def placement_to_letters(pl: dict) -> dict:
    """{'e1':'wK'} -> {'e1':'K'} (chữ hoa Trắng, chữ thường Đen)."""
    return {sq: (v[1] if v[0] == "w" else v[1].lower()) for sq, v in pl.items()}


def cells_from_placement(pl: dict, orientation: str) -> str:
    """64 ký tự theo thứ tự ảnh từ placement (độc lập với bộ dựng FEN của UI: dùng python-chess)."""
    letters = placement_to_letters(pl)
    out = []
    for i in range(64):
        r, c = divmod(i, 8)
        f, rank = (c, 8 - r) if orientation == "white_bottom" else (7 - c, r + 1)
        out.append(letters.get(f"{'abcdefgh'[f]}{rank}", "."))
    return "".join(out)


def expected_fen(pl: dict, side="w", castling="-", ep="-", half=0, full=1) -> str:
    board = chess.Board(None)
    for sq, v in placement_to_letters(pl).items():
        board.set_piece_at(chess.parse_square(sq), chess.Piece.from_symbol(v))
    return f"{board.board_fen()} {side} {castling} {ep} {half} {full}"


def random_pl(seed: int, plies: int = 30) -> dict:
    _, dataset = require_m0()
    return dataset.random_placement(random.Random(seed), plies)
