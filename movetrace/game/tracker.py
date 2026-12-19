"""Trạng thái một ván đang theo dõi (Python thuần).

Ván gồm một hoặc nhiều **đoạn liền mạch** (segment). Đoạn đầu bắt đầu từ thế cờ chuẩn (mọi trường FEN đã biết).
Khi không suy ra được nước đi (đứt mạch) hoặc suy luận mơ hồ, một đoạn mới bắt đầu từ vị trí quân nhận diện được,
các trường FEN không suy ra được được đặt theo **giả định** và được đánh dấu.

Nguồn gốc từng trường FEN của thế cờ hiện tại (``assumed_fields``) [Mặc định Dev]:
  * ``side_to_move``, ``fullmove_number``: giả định nếu thế cờ gốc của đoạn là giả định (lịch sử nước của đoạn không
    chứng minh được giá trị tuyệt đối của chúng).
  * ``castling``: quyền nhập thành chỉ có thể mất đi. Quyền đã mất (theo lịch sử, hoặc vì vua/xe không ở ô gốc) là dữ
    kiện; quyền còn lại trong một đoạn có gốc giả định là giả định.
  * ``en_passant``: suy ra khi đoạn đã có ít nhất một nước (do nước cuối quyết định); ở gốc đoạn, là giả định chỉ khi
    về hình học có thể có một nước bắt tốt qua đường.
  * ``halfmove_clock``: suy ra sau nước tốt/bắt quân đầu tiên của đoạn; trước đó giả định nếu gốc là giả định.
Giả định khi đứt mạch: đến lượt người chơi (người chơi bấm mascot vào lượt mình), quyền nhập thành = những quyền vua/xe
còn ở ô gốc VÀ chưa mất ở thế cờ sớm nhất trong phạm vi takeback của đoạn trước, không có ô bắt tốt qua đường, bộ đếm nửa nước = 0, số nước = số nước của
thế cờ đã biết trước đó.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import chess

from .inference import Candidate, InferenceLimits, InferenceResult, infer

FEN_FIELDS = ("side_to_move", "castling", "en_passant", "halfmove_clock", "fullmove_number")
FIELD_LABEL = {"side_to_move": "lượt đi", "castling": "quyền nhập thành", "en_passant": "ô bắt tốt qua đường",
               "halfmove_clock": "bộ đếm nửa nước", "fullmove_number": "số thứ tự nước"}


def color_name(color: chess.Color) -> str:
    return "Trắng" if color == chess.WHITE else "Đen"


@dataclass(frozen=True)
class MoveRecord:
    ply: int                # số nửa nước tính từ gốc của đoạn (1 = nước đầu của đoạn)
    color: chess.Color
    uci: str
    san: str
    fen_before: str
    fen_after: str
    by_player: bool


@dataclass
class Segment:
    index: int
    base_fen: str
    base_assumed: frozenset[str]
    reason: str              # "start" | "chain_break" | "ambiguous"
    board: chess.Board = field(repr=False)

    @property
    def moves(self) -> list[chess.Move]:
        return list(self.board.move_stack)


@dataclass(frozen=True)
class Observation:
    """Kết quả một lần quan sát (một lần chụp)."""
    kind: str                                  # unchanged|moves|takeback|takeback_moves|chain_break|ambiguous
    undone: tuple[MoveRecord, ...]             # các nước bị lùi lại (takeback), mới nhất trước
    added: tuple[MoveRecord, ...]              # các nước suy ra được, theo thứ tự
    fen: str                                   # FEN thế cờ hiện tại (đã gồm các trường giả định nếu có)
    assumed_fields: tuple[str, ...]            # trường FEN là giả định
    candidates: tuple[tuple[str, ...], ...] = ()  # khi ambiguous: mỗi cách giải thích dạng danh sách SAN/“lùi”
    segment_index: int = 0
    notes: tuple[str, ...] = ()

    @property
    def player_move(self) -> MoveRecord | None:
        """Nước gần nhất của người chơi trong các nước vừa suy ra (None nếu không có)."""
        for rec in reversed(self.added):
            if rec.by_player:
                return rec
        return None

    @property
    def chain_intact(self) -> bool:
        return self.kind not in ("chain_break", "ambiguous")


def _ep_possible(board: chess.Board) -> bool:
    """Về hình học có thể có nước bắt tốt qua đường cho bên đang đi không (nếu nước trước là tốt đi 2 ô)?"""
    them = not board.turn
    rank = 3 if them == chess.WHITE else 4           # hàng tốt đối phương sau khi đi 2 ô (0-index)
    step = 8 if them == chess.WHITE else -8
    for sq in board.pieces(chess.PAWN, them):
        if chess.square_rank(sq) != rank:
            continue
        passed, origin = sq - step, sq - 2 * step     # ô tốt đã đi qua và ô xuất phát phải trống
        if board.piece_at(passed) or board.piece_at(origin):
            continue
        f = chess.square_file(sq)
        for df in (-1, 1):
            if 0 <= f + df <= 7:
                p = board.piece_at(chess.square(f + df, rank))
                if p and p.piece_type == chess.PAWN and p.color == board.turn:
                    return True
    return False


def _placement_castling(board: chess.Board) -> int:
    """Quyền nhập thành mà vị trí quân còn cho phép (vua/xe ở ô gốc)."""
    rights = 0
    for color, king_sq, rooks in ((chess.WHITE, chess.E1, (chess.H1, chess.A1)), (chess.BLACK, chess.E8, (chess.H8, chess.A8))):
        if board.piece_at(king_sq) != chess.Piece(chess.KING, color):
            continue
        for r in rooks:
            if board.piece_at(r) == chess.Piece(chess.ROOK, color):
                rights |= chess.BB_SQUARES[r]
    return rights


def assumed_base(placement: str, player: chess.Color, prev: chess.Board | None,
                 fullmove: int | None = None) -> tuple[chess.Board, frozenset[str]]:
    """Thế cờ gốc cho đoạn mới khi đứt mạch/mơ hồ + tập trường FEN là giả định.
    ``prev``: thế cờ dùng làm căn cứ quyền nhập thành đã mất; ``fullmove``: số nước (giả định) — mặc định của ``prev``."""
    b = chess.Board(None)
    b.set_board_fen(placement)
    b.turn = player
    rights = _placement_castling(b)
    if prev is not None:
        rights &= prev.castling_rights  # quyền đã mất không bao giờ có lại (dữ kiện)
    b.castling_rights = rights
    b.ep_square = None
    b.halfmove_clock = 0
    b.fullmove_number = fullmove if fullmove is not None else (prev.fullmove_number if prev is not None else 1)
    assumed = {"side_to_move", "halfmove_clock", "fullmove_number"}
    if rights:
        assumed.add("castling")
    if _ep_possible(b):
        assumed.add("en_passant")
    return b, frozenset(assumed)


def assumed_fields(seg: Segment) -> tuple[str, ...]:
    if not seg.base_assumed:
        return ()
    b = seg.board
    out = []
    if "side_to_move" in seg.base_assumed:
        out.append("side_to_move")
    if "castling" in seg.base_assumed and b.castling_rights:
        out.append("castling")
    if "en_passant" in seg.base_assumed and not b.move_stack:
        out.append("en_passant")
    if "halfmove_clock" in seg.base_assumed:
        replay = chess.Board(seg.base_fen)
        zeroed = False
        for mv in b.move_stack:
            zeroed = zeroed or replay.is_zeroing(mv)
            replay.push(mv)
        if not zeroed:
            out.append("halfmove_clock")
    if "fullmove_number" in seg.base_assumed:
        out.append("fullmove_number")
    return tuple(f for f in FEN_FIELDS if f in out)


TAKEBACK_TIE_NOTE = ("Coi là đi lại nước (takeback). Ảnh cũng khớp với việc hai bên đi lui quân về đúng chỗ cũ; "
                     "hai cách này cho cùng vị trí quân, lượt đi, quyền nhập thành và ô bắt tốt qua đường, chỉ có thể khác "
                     "bộ đếm nửa nước và số thứ tự nước.")


class InvalidPlacement(ValueError):
    """Không suy ra được nước đi và vị trí quân cũng không tạo được thế cờ hợp lệ (với giả định đến lượt người chơi)."""

    def __init__(self, status: int, reason: str | None = None):
        super().__init__(reason or f"Vị trí quân không tạo thành thế cờ hợp lệ (mã trạng thái {int(status)}).")
        self.status = status


_INITIAL = {chess.QUEEN: 1, chess.ROOK: 2, chess.BISHOP: 2, chess.KNIGHT: 2}


def promotion_count_problem(board: chess.Board) -> str | None:
    """Số quân vượt số ban đầu phải đến từ phong cấp, nên không thể nhiều hơn số tốt đã mất. python-chess vẫn coi
    là hợp lệ, nhưng Stockfish 19 từ chối ("Too many pieces"); thường là dấu hiệu nhận diện sai."""
    for color in (chess.WHITE, chess.BLACK):
        extra = sum(max(0, len(board.pieces(pt, color)) - n) for pt, n in _INITIAL.items())
        if extra > 8 - len(board.pieces(chess.PAWN, color)):
            return f"{color_name(color)} có nhiều quân hơn mức có thể đạt được bằng phong cấp"
    return None


class GameTracker:
    def __init__(self, player: chess.Color, limits: InferenceLimits = InferenceLimits(), start_fen: str = chess.STARTING_FEN):
        self.player = player
        self.limits = limits
        self.segments: list[Segment] = [Segment(0, start_fen, frozenset(), "start", chess.Board(start_fen))]
        self.observations = 0

    # ---- truy vấn ----
    @property
    def segment(self) -> Segment:
        return self.segments[-1]

    @property
    def board(self) -> chess.Board:
        return self.segment.board

    @property
    def fen(self) -> str:
        return self.board.fen()

    def assumed_fields(self) -> tuple[str, ...]:
        return assumed_fields(self.segment)

    def move_list(self) -> list[str]:
        """SAN các nước của đoạn hiện tại (để hiển thị)."""
        b = chess.Board(self.segment.base_fen)
        out = []
        for mv in self.board.move_stack:
            out.append(b.san(mv))
            b.push(mv)
        return out

    # ---- cập nhật ----
    def _record(self, board: chess.Board, mv: chess.Move) -> MoveRecord:
        before = board.fen()
        san = board.san(mv)
        color = board.turn
        board.push(mv)
        return MoveRecord(len(board.move_stack), color, mv.uci(), san, before, board.fen(), color == self.player)

    def _describe(self, c: Candidate) -> tuple[str, ...]:
        b = self.board.copy()
        out = []
        for _ in range(c.undo):
            mv = b.pop()
            out.append(f"lùi {b.san(mv)}")
        for mv in c.moves:
            out.append(b.san(mv))
            b.push(mv)
        return tuple(out)

    def _earliest_reachable(self) -> chess.Board:
        """Thế cờ sớm nhất trong phạm vi takeback: quyền nhập thành chỉ giảm dần theo lịch sử, và takeback có thể khôi
        phục quyền đã mất, nên chỉ quyền đã mất TỪ TRƯỚC phạm vi này mới được coi là dữ kiện khi đứt mạch."""
        b = self.board.copy()
        for _ in range(min(self.limits.max_takeback_plies, len(b.move_stack))):
            b.pop()
        return b

    def _fen4(self, c: Candidate) -> list[str]:
        b = self.board.copy()
        for _ in range(c.undo):
            b.pop()
        for mv in c.moves:
            b.push(mv)
        return b.fen().split()[:4]

    def _takeback_tiebreak(self, cands: tuple[Candidate, ...]) -> Candidate | None:
        """[Mặc định Dev] Takeback hòa chi phí với các nước đi lui về đúng chỗ cũ (vd. lùi Nf3 Nc6 so với Ng1 Nb8).
        Chọn takeback thuần CHỈ KHI mọi cách khớp cho cùng vị trí quân, lượt đi, quyền nhập thành và ô bắt tốt qua
        đường (chỉ có thể khác bộ đếm nửa nước/số nước). Ngược lại vẫn là mơ hồ."""
        pure = [c for c in cands if not c.moves]
        if len(pure) != 1:
            return None
        ref = self._fen4(pure[0])
        return pure[0] if all(self._fen4(c) == ref for c in cands) else None

    def observe(self, placement: str) -> Observation:
        """Cập nhật ván theo vị trí quân nhận diện được. ``ValueError`` nếu ``placement`` sai định dạng
        (không đổi trạng thái)."""
        result: InferenceResult = infer(self.board, placement, self.limits)
        chosen = result.chosen
        notes: tuple[str, ...] = ()
        if chosen is None and result.kind == "ambiguous":
            chosen = self._takeback_tiebreak(result.candidates)
            if chosen is not None:
                notes = (TAKEBACK_TIE_NOTE,)
                result = InferenceResult("takeback", (chosen,))
        if chosen is None:
            base, assumed = assumed_base(placement, self.player, self._earliest_reachable(),
                                         self.board.fullmove_number)
            status = base.status()
            if status != chess.STATUS_VALID:
                # Vị trí quân không thể là một thế cờ hợp lệ (thường do nhận diện sai): KHÔNG đổi trạng thái ván.
                raise InvalidPlacement(status)
            problem = promotion_count_problem(base)
            if problem:
                raise InvalidPlacement(status, problem)
        self.observations += 1
        if chosen is not None:
            undone = []
            for _ in range(chosen.undo):
                mv = self.board.pop()
                rec_board = self.board.copy()
                undone.append(self._record(rec_board, mv))
            added = tuple(self._record(self.board, mv) for mv in chosen.moves)
            return Observation(result.kind, tuple(undone), added, self.fen, self.assumed_fields(),
                               segment_index=self.segment.index, notes=notes)
        cands = tuple(self._describe(c) for c in result.candidates)
        kind = "ambiguous" if result.kind == "ambiguous" else "chain_break"
        seg = Segment(len(self.segments), base.fen(), assumed, kind, base)
        self.segments.append(seg)
        return Observation(kind, (), (), self.fen, self.assumed_fields(), cands, seg.index)
