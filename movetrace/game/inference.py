"""Suy ra các nước đã đi giữa hai lần chụp (Python thuần, chỉ dùng luật cờ của python-chess).

Đầu vào: bàn cờ đã biết (``chess.Board`` kèm lịch sử nước của đoạn hiện tại) và vị trí quân nhận diện được
(trường 1 của FEN). Đầu ra: cách giải thích có chi phí nhỏ nhất, hoặc "mơ hồ"/"không khớp".

Quy tắc [Mặc định Dev, chờ PO chốt]:
  * Một "cách giải thích" = lùi ``undo`` nước cuối của lịch sử (đi lại nước/takeback trên chess.com), rồi đi tiếp
    ``f`` nước hợp lệ, sao cho vị trí quân cuối cùng trùng đúng vị trí nhận diện được.
  * Chi phí = ``undo + f``. Chỉ xét chi phí nhỏ nhất có ít nhất một cách khớp (ưu tiên giải thích ít nước nhất).
  * Đúng một cách khớp ở chi phí nhỏ nhất -> nhận. Từ hai cách trở lên -> ``ambiguous`` (không tự chọn).
  * Không có cách nào trong giới hạn -> ``no_match`` (đứt mạch).
  * Giới hạn mặc định: đi tiếp tối đa 2 nước (nước của người chơi + nước của bot), lùi tối đa 6 nước.
So khớp chỉ dựa trên vị trí quân (ảnh không cho biết lượt đi/quyền nhập thành...): các trường còn lại của FEN
được tính từ lịch sử nước bằng python-chess.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import chess

Kind = Literal["unchanged", "moves", "takeback", "takeback_moves", "ambiguous", "no_match"]


@dataclass(frozen=True)
class InferenceLimits:
    max_forward_plies: int = 2   # [Mặc định Dev] nước của người chơi + nước của bot
    max_takeback_plies: int = 6  # [Mặc định Dev] số nước tối đa được lùi lại (takeback)

    def __post_init__(self):
        if not (0 <= self.max_forward_plies <= 3):  # 4 nước trở lên: không gian tìm kiếm quá lớn cho Python
            raise ValueError("max_forward_plies phải trong [0, 3]")
        if not (0 <= self.max_takeback_plies <= 20):
            raise ValueError("max_takeback_plies phải trong [0, 20]")


@dataclass(frozen=True)
class Candidate:
    """Một cách giải thích: lùi ``undo`` nước rồi đi ``moves``."""
    undo: int
    moves: tuple[chess.Move, ...]

    @property
    def cost(self) -> int:
        return self.undo + len(self.moves)


@dataclass(frozen=True)
class InferenceResult:
    kind: Kind
    candidates: tuple[Candidate, ...]  # mọi cách khớp ở chi phí nhỏ nhất (rỗng nếu no_match)

    @property
    def chosen(self) -> Candidate | None:
        return self.candidates[0] if len(self.candidates) == 1 else None


def _kind(c: Candidate) -> Kind:
    if c.undo == 0:
        return "unchanged" if not c.moves else "moves"
    return "takeback" if not c.moves else "takeback_moves"


def _forward(board: chess.Board, target: str, depth: int, prefix: list[chess.Move], out: list[tuple[chess.Move, ...]]):
    if depth == 0:
        if board.board_fen() == target:
            out.append(tuple(prefix))
        return
    for mv in list(board.legal_moves):
        board.push(mv)
        prefix.append(mv)
        _forward(board, target, depth - 1, prefix, out)
        prefix.pop()
        board.pop()


def infer(board: chess.Board, target_placement: str, limits: InferenceLimits = InferenceLimits()) -> InferenceResult:
    """Tìm cách giải thích chi phí nhỏ nhất đưa ``board`` tới ``target_placement``. Không sửa ``board``."""
    target = chess.Board(None)
    target.set_board_fen(target_placement)  # ValueError nếu trường 1 sai định dạng
    target_fen = target.board_fen()
    max_undo = min(limits.max_takeback_plies, len(board.move_stack))
    # Bàn sau khi lùi k nước (k = 0..max_undo), tính một lần.
    undone: list[chess.Board] = []
    b = board.copy()
    for k in range(max_undo + 1):
        if k:
            b.pop()
        undone.append(b.copy())
    for cost in range(max_undo + limits.max_forward_plies + 1):
        found: list[Candidate] = []
        for undo in range(min(cost, max_undo) + 1):
            f = cost - undo
            if f > limits.max_forward_plies:
                continue
            seqs: list[tuple[chess.Move, ...]] = []
            _forward(undone[undo].copy(), target_fen, f, [], seqs)
            found.extend(Candidate(undo, s) for s in seqs)
        if found:
            if len(found) == 1:
                return InferenceResult(_kind(found[0]), (found[0],))
            return InferenceResult("ambiguous", tuple(found))
    return InferenceResult("no_match", ())
