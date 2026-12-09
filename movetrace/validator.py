"""Input Validator: parse + kiểm tra FEN bằng python-chess (không tự viết luật cờ)."""

from __future__ import annotations

import chess

from .errors import GameOverError, InvalidFenError, InvalidPositionError

MAX_FEN_LENGTH = 100

_STATUS_MESSAGES = {
    chess.Status.EMPTY: "bàn cờ trống",
    chess.Status.NO_WHITE_KING: "thiếu vua trắng",
    chess.Status.NO_BLACK_KING: "thiếu vua đen",
    chess.Status.TOO_MANY_KINGS: "có nhiều hơn một vua mỗi bên",
    chess.Status.TOO_MANY_WHITE_PAWNS: "Trắng có quá 8 tốt",
    chess.Status.TOO_MANY_BLACK_PAWNS: "Đen có quá 8 tốt",
    chess.Status.PAWNS_ON_BACKRANK: "có tốt ở hàng 1 hoặc hàng 8",
    chess.Status.TOO_MANY_WHITE_PIECES: "Trắng có quá 16 quân",
    chess.Status.TOO_MANY_BLACK_PIECES: "Đen có quá 16 quân",
    chess.Status.BAD_CASTLING_RIGHTS: "quyền nhập thành không khớp vị trí vua/xe",
    chess.Status.INVALID_EP_SQUARE: "ô bắt tốt qua đường (en passant) không hợp lệ",
    chess.Status.OPPOSITE_CHECK: "bên không có lượt đang bị chiếu",
    chess.Status.TOO_MANY_CHECKERS: "vua bị chiếu bởi quá nhiều quân",
    chess.Status.IMPOSSIBLE_CHECK: "thế chiếu không thể xảy ra",
}


def validate_fen(fen: str) -> chess.Board:
    """Trả về `chess.Board` hợp lệ, còn nước đi, hoặc ném lỗi rõ ràng.

    - `InvalidFenError`: chuỗi sai định dạng.
    - `InvalidPositionError`: đúng định dạng nhưng thế cờ không hợp lệ.
    - `GameOverError`: chiếu hết hoặc hòa bí (không gọi engine).
    """
    if not isinstance(fen, str) or not fen.strip():
        raise InvalidFenError("FEN rỗng.")
    fen = fen.strip()
    if len(fen) > MAX_FEN_LENGTH:
        raise InvalidFenError(f"FEN quá dài (tối đa {MAX_FEN_LENGTH} ký tự).")

    try:
        board = chess.Board(fen)
    except ValueError as exc:
        raise InvalidFenError(f"FEN sai định dạng: {exc}") from exc

    status = board.status()
    if status != chess.STATUS_VALID:
        problems = [msg for flag, msg in _STATUS_MESSAGES.items() if status & flag]
        raise InvalidPositionError("Thế cờ không hợp lệ: " + "; ".join(problems or [f"mã trạng thái {int(status)}"]) + ".")

    if not any(board.legal_moves):
        if board.is_checkmate():
            side = "Trắng" if board.turn == chess.WHITE else "Đen"
            raise GameOverError(f"Thế cờ đã kết thúc: {side} bị chiếu hết.", "checkmate")
        raise GameOverError("Thế cờ đã kết thúc: hòa bí (stalemate).", "stalemate")

    return board
