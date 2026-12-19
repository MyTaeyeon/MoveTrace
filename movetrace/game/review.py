"""Nhận xét nước của người chơi so với nước tốt nhất của engine (Python thuần).

Chỉ dùng dữ liệu đã kiểm chứng:
  * ``before``: ``EvidencePackage`` của thế cờ TRƯỚC nước người chơi (người chơi đến lượt): nước tốt nhất + đánh giá.
  * ``after``: ``EvidencePackage`` của thế cờ SAU nước người chơi (đối thủ đến lượt), hoặc None nếu nước đó kết thúc
    ván (khi đó chỉ nêu dữ kiện luật cờ: chiếu hết / hòa).
Mức chênh lệch = đánh giá (cp, góc nhìn người chơi) của nước tốt nhất − đánh giá sau nước người chơi, cùng độ sâu.

Phân loại theo ngưỡng là QUY ƯỚC [Mặc định Dev, chờ PO chốt], cấu hình được qua :class:`ReviewThresholds`; không phải
dữ kiện của engine. Không phân loại khi có điểm chiếu hết (mate) ở một trong hai phía hoặc khi nước trùng nước tốt nhất
(trùng -> nêu dữ kiện "trùng nước engine đề xuất", không trừ hai lần tìm kiếm cho nhau).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import chess

from ..schema import EvidencePackage


@dataclass(frozen=True)
class ReviewThresholds:
    """[Mặc định Dev] ngưỡng chênh lệch (centipawn) — chờ PO chốt. Mức >= ngưỡng thì vào nhóm tương ứng."""
    inaccuracy: int = 50
    mistake: int = 100
    blunder: int = 300

    def __post_init__(self):
        if not (0 < self.inaccuracy <= self.mistake <= self.blunder):
            raise ValueError("Cần 0 < inaccuracy <= mistake <= blunder")

    def classify(self, loss_cp: int) -> str:
        if loss_cp >= self.blunder:
            return "blunder"
        if loss_cp >= self.mistake:
            return "mistake"
        if loss_cp >= self.inaccuracy:
            return "inaccuracy"
        return "small"


LABEL = {"best": "trùng nước tốt nhất của engine", "small": "chênh lệch nhỏ (dưới ngưỡng)",
         "inaccuracy": "thiếu chính xác", "mistake": "sai lầm", "blunder": "sai lầm nghiêm trọng"}


@dataclass(frozen=True)
class EvalView:
    type: str        # "cp" | "mate"
    value: int       # góc nhìn NGƯỜI CHƠI (dương = có lợi cho người chơi)
    depth: int

    def text(self) -> str:
        if self.type == "mate":
            who = "bạn" if self.value > 0 else "đối thủ"
            return f"chiếu hết sau {abs(self.value)} nước ({who} chiếu hết)"
        return f"{self.value / 100:+.2f}"


@dataclass(frozen=True)
class MoveReview:
    player_move_san: str
    player_move_uci: str
    fen_before: str
    fen_after: str
    best_move_san: str
    best_move_uci: str
    eval_best: EvalView                  # đánh giá thế trước (nước tốt nhất), góc nhìn người chơi
    eval_after: EvalView | None          # đánh giá sau nước người chơi, góc nhìn người chơi
    terminal: str | None                 # "checkmate" | "stalemate" | ... nếu nước người chơi kết thúc ván
    loss_cp: int | None                  # None khi không tính được (trùng nước tốt nhất / mate / kết thúc ván)
    category: str | None                 # khoá trong LABEL, hoặc None nếu không phân loại
    thresholds: ReviewThresholds
    engine: str
    notes: tuple[str, ...] = field(default_factory=tuple)
    # Phát hiện lỗi (``movetrace.game.mistakes``); rỗng = chưa chạy. Điền bởi GameSession, không bởi review_move.
    mistakes: tuple = field(default_factory=tuple)
    mistakes_error: str | None = None


def _view(pkg: EvidencePackage, player: chess.Color) -> EvalView:
    ev = pkg.best_line.eval
    side = chess.WHITE if pkg.input.side_to_move == "white" else chess.BLACK
    value = ev.value if side == player else -ev.value
    return EvalView(ev.type, value, pkg.best_line.depth)


def _terminal(board: chess.Board) -> str | None:
    if board.is_checkmate():
        return "checkmate"
    if board.is_stalemate():
        return "stalemate"
    if board.is_insufficient_material():
        return "insufficient_material"
    return None


def review_move(player: chess.Color, fen_before: str, move_uci: str, before: EvidencePackage,
                after: EvidencePackage | None, thresholds: ReviewThresholds = ReviewThresholds()) -> MoveReview:
    board = chess.Board(fen_before)
    mv = chess.Move.from_uci(move_uci)
    if board.turn != player or mv not in board.legal_moves:
        raise ValueError("Nước cần nhận xét không phải nước hợp lệ của người chơi ở thế cờ đã cho.")
    if before.input.fen.split()[:4] != fen_before.split()[:4]:
        raise ValueError("Phân tích 'before' không thuộc thế cờ trước nước của người chơi.")
    san = board.san(mv)
    board.push(mv)
    fen_after = board.fen()
    terminal = _terminal(board)
    if after is not None and after.input.fen.split()[:4] != fen_after.split()[:4]:
        raise ValueError("Phân tích 'after' không thuộc thế cờ sau nước của người chơi.")
    best = _view(before, player)
    after_view = _view(after, player) if after is not None else None
    notes: list[str] = []
    loss = category = None
    if mv.uci() == before.best_move.uci:
        category = "best"
    elif terminal is not None:
        notes.append("Nước này kết thúc ván theo luật cờ; không có đánh giá engine sau nước để so sánh.")
    elif after_view is None:
        notes.append("Không có phân tích sau nước của bạn; không so sánh được.")
    elif best.type == "mate" or after_view.type == "mate":
        notes.append("Có điểm chiếu hết trong đánh giá: không quy đổi ra centipawn, không phân loại.")
    else:
        loss = max(0, best.value - after_view.value)
        category = thresholds.classify(loss)
        if after_view.value > best.value:
            notes.append("Đánh giá sau nước của bạn không thấp hơn đánh giá của nước tốt nhất: hai lần tìm kiếm độc lập "
                         "có sai số, chênh lệch được tính là 0.")
    if after_view is not None and after_view.depth != best.depth:
        notes.append(f"Hai lần phân tích có độ sâu khác nhau ({best.depth} và {after_view.depth}).")
    return MoveReview(san, mv.uci(), fen_before, fen_after, before.best_move.san, before.best_move.uci, best, after_view,
                      terminal, loss, category, thresholds, before.meta.engine.name, tuple(notes))
