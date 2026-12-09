"""Position Delta Analyzer (Phase 3).

So sánh position TRƯỚC và SAU một nước đi và ghi lại các sự kiện có thể kiểm chứng trực tiếp.
Không đánh giá tốt/xấu, không phát hiện chiến thuật. Luật cờ do python-chess xử lý.

Quy ước số event cho một nước đi:
- đúng 1 event chuyển động: piece_move | promotion | castling
- tối đa 1 event bắt quân: capture | en_passant (bắt-phong cấp = promotion + capture)
- tối đa 1 material_change (tổng hợp từ capture/en_passant/promotion, có `derived_from`)
- mỗi trường trạng thái thay đổi: 1 state_change
"""

from __future__ import annotations

from collections import Counter

import chess

from .errors import MoveTraceError
from .schema import (
    CaptureEvent,
    CastlingEvent,
    DeltaEvent,
    EnPassantEvent,
    MaterialChangeEvent,
    MaterialCountChange,
    PieceMoveEvent,
    PromotionEvent,
    StateChangeEvent,
)

_COLOR = {chess.WHITE: "white", chess.BLACK: "black"}
_COUNTED = (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)


class DeltaAnalysisError(MoveTraceError):
    """Không thể phân tích delta (nước đi không hợp lệ hoặc position sau không khớp dữ kiện)."""


def _name(sq: int) -> str:
    return chess.square_name(sq)


def _counts(board: chess.Board) -> Counter:
    return Counter((p.color, p.piece_type) for p in board.piece_map().values())


def _ep(board: chess.Board) -> str | None:
    # Khớp với FEN do python-chess xuất: chỉ tính ô en passant khi có bắt tốt hợp lệ.
    return _name(board.ep_square) if board.ep_square is not None and board.has_legal_en_passant() else None


def analyze_move_delta(before: chess.Board, move: chess.Move, step_id: str) -> list[DeltaEvent]:
    """Trả danh sách delta event của `move` trên `before` (board không bị sửa)."""
    if not before.is_legal(move):
        raise DeltaAnalysisError(f"Nước đi {move.uci()} không hợp lệ trong position gốc; không phân tích delta.")

    piece = before.piece_at(move.from_square)
    color = piece.color
    uci = move.uci()
    san = before.san(move)
    is_ep = before.is_en_passant(move)
    is_castle = before.is_castling(move)

    after = before.copy(stack=False)
    after.push(move)

    events: list[DeltaEvent] = []
    common = {"step_ref": step_id}

    def eid(suffix: str) -> str:
        return f"{step_id}.{suffix}"

    # 1. Chuyển động (đúng một event)
    if is_castle:
        kingside = before.is_kingside_castling(move)
        rank = chess.square_rank(move.from_square)
        king_to = chess.square(6 if kingside else 2, rank)
        rook_from = chess.square(7 if kingside else 0, rank)
        rook_to = chess.square(5 if kingside else 3, rank)
        _expect(after, king_to, chess.KING, color)
        _expect(after, rook_to, chess.ROOK, color)
        events.append(CastlingEvent(id=eid("castling"), color=_COLOR[color], side="kingside" if kingside else "queenside",
                                    king_from=_name(move.from_square), king_to=_name(king_to),
                                    rook_from=_name(rook_from), rook_to=_name(rook_to), uci=uci, san=san, **common))
    elif move.promotion:
        _expect(after, move.to_square, move.promotion, color)
        events.append(PromotionEvent(id=eid("promotion"), color=_COLOR[color], from_square=_name(move.from_square),
                                     to_square=_name(move.to_square), promoted_to=chess.piece_name(move.promotion),
                                     uci=uci, san=san, **common))
    else:
        _expect(after, move.to_square, piece.piece_type, color)
        events.append(PieceMoveEvent(id=eid("piece_move"), color=_COLOR[color], piece=chess.piece_name(piece.piece_type),
                                     from_square=_name(move.from_square), to_square=_name(move.to_square),
                                     uci=uci, san=san, **common))

    # 2. Bắt quân (tối đa một event)
    capture_id = None
    if is_ep:
        cap_sq = chess.square(chess.square_file(move.to_square), chess.square_rank(move.from_square))
        victim = before.piece_at(cap_sq)
        if victim is None or victim.piece_type != chess.PAWN or victim.color == color or after.piece_at(cap_sq) is not None:
            raise DeltaAnalysisError("En passant: quân bị bắt không khớp position trước/sau.")
        capture_id = eid("en_passant")
        events.append(EnPassantEvent(id=capture_id, capturing_color=_COLOR[color], from_square=_name(move.from_square),
                                     to_square=_name(move.to_square), captured_color=_COLOR[victim.color],
                                     captured_square=_name(cap_sq), **common))
    elif before.is_capture(move):
        victim = before.piece_at(move.to_square)
        capture_id = eid("capture")
        events.append(CaptureEvent(id=capture_id, capturing_color=_COLOR[color], capturing_piece=chess.piece_name(piece.piece_type),
                                   from_square=_name(move.from_square), square=_name(move.to_square),
                                   captured_color=_COLOR[victim.color], captured_piece=chess.piece_name(victim.piece_type),
                                   **common))

    # 3. Material (tổng hợp từ các event ở trên)
    cb, ca = _counts(before), _counts(after)
    changes = [
        MaterialCountChange(color=_COLOR[c], piece=chess.piece_name(pt), before=cb[(c, pt)], after=ca[(c, pt)])
        for c in (chess.WHITE, chess.BLACK)
        for pt in _COUNTED
        if cb[(c, pt)] != ca[(c, pt)]
    ]
    if changes:
        derived = [e.id for e in events if e.event_type in ("capture", "en_passant", "promotion")]
        events.append(MaterialChangeEvent(
            id=eid("material"), changes=changes,
            total_before={_COLOR[c]: chess.popcount(before.occupied_co[c]) for c in (chess.WHITE, chess.BLACK)},
            total_after={_COLOR[c]: chess.popcount(after.occupied_co[c]) for c in (chess.WHITE, chess.BLACK)},
            derived_from=derived, **common))

    # 4. Trạng thái position (chỉ trường thay đổi)
    states = [
        ("side_to_move", _COLOR[before.turn], _COLOR[after.turn]),
        ("castling_rights", before.castling_xfen(), after.castling_xfen()),
        ("en_passant_square", _ep(before), _ep(after)),
        ("halfmove_clock", before.halfmove_clock, after.halfmove_clock),
        ("fullmove_number", before.fullmove_number, after.fullmove_number),
    ]
    for name, b, a in states:
        if b != a:
            events.append(StateChangeEvent(id=eid(f"state.{name}"), field=name, before=b, after=a, **common))

    return events


def _expect(board: chess.Board, square: int, piece_type: int, color: bool) -> None:
    p = board.piece_at(square)
    if p is None or p.piece_type != piece_type or p.color != color:
        raise DeltaAnalysisError(f"Position sau nước đi không khớp dữ kiện tại ô {_name(square)}.")
