"""Phát hiện lỗi trong nước của người chơi (theo dõi ván, D-039) — `docs/technical-design-mistake-detection.md`.

Stockfish không trả nhãn lỗi. Mỗi kết luận ở đây được SUY RA bằng cách ghép:
  * dữ kiện engine đã có trong hai ``EvidencePackage`` (thế trước / sau nước người chơi): nước tốt nhất, điểm cp/mate,
    độ sâu, PV đã được Evidence Builder tái dựng và kiểm hợp lệ bằng python-chess;
  * dữ kiện luật cờ (python-chess): quân bị tấn công/bảo vệ (pseudo như attack/defense map Phase 4: bỏ ghim, không x-ray),
    vật chất (P1 N3 B3 R5 Q9, D-030), nước chiếu, chiếu hết, chỉ số an toàn vua của Phase 4.

Mức triển khai: "tối thiểu" của tài liệu thiết kế (§7) — KHÔNG chạy thêm Stockfish (không MultiPV, không searchmoves).
Bước nào cần thêm dữ liệu engine thì trả ``undetermined``/``not_detected`` kèm ghi chú, không đoán.

Mọi ngưỡng/quy ước ở :class:`MistakeThresholds` là [Mặc định Dev, chờ PO chốt].
Python thuần, không Qt, không gọi engine: test được bằng ``EvidencePackage`` giả.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import chess

from ..features import PIECE_VALUES, compute_snapshot
from ..schema import EvidencePackage, Step
from .review import EvalView, MoveReview

DETECTED, NOT_DETECTED, NOT_APPLICABLE, UNDETERMINED = "detected", "not_detected", "not_applicable", "undetermined"

# Thứ tự hiển thị (tài liệu thiết kế §2.4; material_loss đứng ngay sau hanging_piece vì là dạng "không gọi được là treo").
KINDS = ("missed_mate", "king_danger", "hanging_piece", "material_loss", "missed_capture", "undefended_piece")


@dataclass(frozen=True)
class MistakeThresholds:
    """[Mặc định Dev, chờ PO chốt] — tài liệu thiết kế §10.

    * ``loss_cp``: chênh lệch tối thiểu để một dấu hiệu được gọi là lỗi ("lỗi phải có giá"); None = dùng
      ``ReviewThresholds.inaccuracy`` của nhận xét nước (mặc định 50 cp).
    * ``material_points``: vật chất tối thiểu (điểm) mất/được dọc PV để gọi là treo quân / bỏ lỡ bắt quân.
    * ``max_mate_moves``: chỉ khẳng định "bỏ lỡ chiếu hết" khi engine thấy chiếu hết trong ≤ N nước.
    * ``king_attack``: bật mức có điều kiện "vua bị tấn công" (5.4, định nghĩa "nguy hiểm" chưa được PO chốt).
    * ``king_attack_plies``: số nửa nước đầu PV của đối thủ được xét tìm nước chiếu.
    * ``quiet_plies``: số nửa nước liên tiếp không bắt quân/phong cấp để coi vật chất là "ổn định" dọc PV.
    * ``capture_window_plies``: đợt bắt quân phải BẮT ĐẦU trong chừng này nửa nước đầu PV mới được tính.
    """
    loss_cp: int | None = None
    material_points: int = 2
    max_mate_moves: int = 5
    king_attack: bool = True
    king_attack_plies: int = 4
    quiet_plies: int = 2
    capture_window_plies: int = 4

    def __post_init__(self):
        if self.loss_cp is not None and self.loss_cp <= 0:
            raise ValueError("loss_cp phải > 0")
        if self.material_points < 1 or self.max_mate_moves < 1 or self.king_attack_plies < 1 or self.quiet_plies < 1 \
                or self.capture_window_plies < 1:
            raise ValueError("các tham số số nửa nước / điểm phải >= 1")


@dataclass(frozen=True)
class Fact:
    """Một dữ kiện nguyên văn. ``source``: "engine" (điểm, PV, độ sâu) | "rules" (python-chess, chính xác)."""
    id: str
    source: str
    data: dict[str, Any]


@dataclass(frozen=True)
class MistakeFinding:
    kind: str                          # một trong KINDS
    status: str                        # detected | not_detected | not_applicable | undetermined
    level: str | None = None           # phân loại con (vd king_danger: forced_mate_against | king_attack)
    squares: tuple[str, ...] = ()
    facts: tuple[Fact, ...] = ()       # mọi dữ kiện dùng cho kết luận (và cho câu hiển thị)
    notes: tuple[str, ...] = ()        # lý do not_applicable/undetermined, giới hạn, quy ước

    def fact(self, fid: str) -> Fact | None:
        return next((f for f in self.facts if f.id == fid), None)


# ----------------------------------------------------------------------------------------- luật cờ
def material_balance(board: chess.Board, color: chess.Color) -> int:
    """Vật chất của ``color`` trừ vật chất đối phương (vua không tính)."""
    total = 0
    for p in board.piece_map().values():
        if p.piece_type != chess.KING:
            total += PIECE_VALUES[p.piece_type] * (1 if p.color == color else -1)
    return total


def piece_exposure(board: chess.Board, square: chess.Square) -> dict[str, Any]:
    """Dữ kiện luật cờ về quân ở ``square``: quân tấn công (đối phương) và quân bảo vệ (cùng màu).

    Pseudo-attack như attack/defense map Phase 4 (python-chess ``attackers``): không xét ghim, không x-ray.
    ``threatened`` = có kẻ tấn công và (không có quân bảo vệ hoặc có kẻ tấn công giá trị thấp hơn quân này) — chỉ là
    ỨNG VIÊN theo luật cờ, cần engine xác nhận (tài liệu thiết kế §4.2).
    """
    p = board.piece_at(square)
    attackers = sorted(board.attackers(not p.color, square))
    defenders = sorted(board.attackers(p.color, square))
    value = PIECE_VALUES.get(p.piece_type, 0)
    cheaper = [s for s in attackers if PIECE_VALUES.get(board.piece_type_at(s), 99) < value]
    return {"square": chess.square_name(square), "color": "white" if p.color else "black",
            "piece": chess.piece_name(p.piece_type), "value": value,
            "attackers": [chess.square_name(s) for s in attackers],
            "attacker_pieces": [chess.piece_name(board.piece_type_at(s)) for s in attackers],
            "defenders": [chess.square_name(s) for s in defenders],
            "cheaper_attackers": [chess.square_name(s) for s in cheaper],
            "threatened": bool(attackers) and (not defenders or bool(cheaper))}


def _captured_square(board: chess.Board, move: chess.Move) -> chess.Square | None:
    if board.is_en_passant(move):
        return move.to_square + (-8 if board.turn == chess.WHITE else 8)
    return move.to_square if board.is_capture(move) else None


@dataclass(frozen=True)
class MaterialTrace:
    """Vật chất (góc nhìn ``color``) dọc một PV đã tái dựng (tài liệu thiết kế §4.1)."""
    start: int
    settle_ply: int | None      # số nửa nước tới điểm ổn định; None = PV dừng khi còn bắt quân (horizon)
    settle: int | None
    captures: tuple[dict, ...]  # các nước bắt quân/phong cấp trong PV tới điểm ổn định
    quiet: int = 0              # số nửa nước yên tĩnh dùng để xác định điểm ổn định

    @property
    def delta(self) -> int | None:
        return None if self.settle is None else self.settle - self.start

    def as_fact(self, fid: str) -> Fact:
        return Fact(fid, "rules", {"start_balance": self.start, "settle_ply": self.settle_ply, "quiet_plies": self.quiet,
                                   "settle_balance": self.settle, "delta": self.delta, "events": list(self.captures)})


def material_along_pv(fen: str, steps: list[Step], color: chess.Color, quiet: int, window: int) -> MaterialTrace:
    """Vật chất dọc PV tới "điểm ổn định" [quy ước Mặc định Dev, chờ PO chốt]:

    * tìm nước bắt quân/phong cấp ĐẦU TIÊN trong ``window`` nửa nước đầu PV;
    * không có: nếu PV đủ ``window`` nửa nước (hoặc kết thúc ván) -> ổn định tại vị trí xuất phát (không đổi vật chất);
      PV ngắn hơn -> không xác định (``settle=None``);
    * có: điểm ổn định = vị trí đầu tiên SAU nước đó mà ``quiet`` nửa nước tiếp theo đều không bắt quân/phong cấp, hoặc
      cuối PV nếu PV kết thúc ván; không có -> ``settle=None`` (PV dừng giữa chuỗi bắt quân, horizon). Không đoán.
    """
    board = chess.Board(fen)
    balances = [material_balance(board, color)]
    noisy: list[bool] = []
    events: list[dict] = []
    for i, st in enumerate(steps, 1):
        mv = chess.Move.from_uci(st.move.uci)
        capsq = _captured_square(board, mv)
        captured = board.piece_at(capsq) if capsq is not None else None
        noisy.append(capsq is not None or mv.promotion is not None)
        if noisy[-1]:
            events.append({"ply": i, "san": st.move.san, "by": "white" if board.turn else "black",
                           "captured_piece": chess.piece_name(captured.piece_type) if captured else None,
                           "captured_square": chess.square_name(capsq) if capsq is not None else None,
                           "promotion": chess.piece_name(mv.promotion) if mv.promotion else None})
        board.push(mv)
        balances.append(material_balance(board, color))
    n = len(steps)
    ended = board.is_game_over()
    first = next((i for i in range(min(window, n)) if noisy[i]), None)
    settle = None
    if first is None:
        settle = 0 if (n >= window or ended) else None
    else:
        settle = next((i for i in range(first + 1, n + 1) if i + quiet <= n and not any(noisy[i:i + quiet])), None)
        if settle is None and ended:
            settle = n
    if settle is None:
        return MaterialTrace(balances[0], None, None, tuple(events), quiet)
    return MaterialTrace(balances[0], settle, balances[settle], tuple(e for e in events if e["ply"] <= settle), quiet)


def _shield(board: chess.Board, color: chess.Color) -> list[str]:
    """Tốt của ``color`` ở 3 ô ngay trước vua (hình học thuần, không đánh giá)."""
    ksq = board.king(color)
    if ksq is None:
        return []
    r = chess.square_rank(ksq) + (1 if color == chess.WHITE else -1)
    if not 0 <= r <= 7:
        return []
    out = []
    for f in (chess.square_file(ksq) - 1, chess.square_file(ksq), chess.square_file(ksq) + 1):
        if 0 <= f <= 7:
            sq = chess.square(f, r)
            p = board.piece_at(sq)
            if p and p.piece_type == chess.PAWN and p.color == color:
                out.append(chess.square_name(sq))
    return out


# ----------------------------------------------------------------------------------------- engine
def _pv_fact(fid: str, pkg: EvidencePackage, view: EvalView) -> Fact:
    line = pkg.best_line
    return Fact(fid, "engine", {"fen": pkg.input.fen, "best_move_san": pkg.best_move.san, "best_move_uci": pkg.best_move.uci,
                                "eval_type": view.type, "eval_value_player_pov": view.value, "depth": line.depth,
                                "pv_san": [s.move.san for s in line.steps],
                                "pv_ends_in_checkmate": bool(line.steps) and line.steps[-1].is_checkmate,
                                "engine": pkg.meta.engine.name})


@dataclass(frozen=True)
class _Ctx:
    review: MoveReview
    before: EvidencePackage
    after: EvidencePackage | None
    player: chess.Color
    t: MistakeThresholds
    loss_threshold: int


def _loss(ctx: _Ctx) -> tuple[str, str]:
    """("significant" | "insignificant" | "unknown", lý do). Quy ước [Mặc định Dev]: với điểm mate, chỉ coi là có giá
    khi mất thế chiếu hết có lợi hoặc chuyển sang bị chiếu hết; không quy đổi mate ra cp."""
    r = ctx.review
    b, a = r.eval_best, r.eval_after
    if a is None:
        return "unknown", "không có đánh giá sau nước của bạn"
    if b.type == "mate" and b.value < 0:
        return "unknown", "engine thấy bạn đã bị chiếu hết bắt buộc ngay ở thế trước nước đi; không chấm giá của nước"
    if b.type == "mate":  # bạn chiếu hết được
        if a.type == "mate" and a.value > 0:
            return "insignificant", "vẫn chiếu hết được sau nước của bạn"
        return "significant", "mất thế chiếu hết bắt buộc"
    if a.type == "mate":
        return ("significant", "chuyển sang bị chiếu hết bắt buộc") if a.value < 0 else ("insignificant", "vẫn thắng")
    loss = max(0, b.value - a.value)
    if loss >= ctx.loss_threshold:
        return "significant", f"chênh lệch {loss} cp ≥ {ctx.loss_threshold} cp"
    return "insignificant", f"chênh lệch {loss} cp < {ctx.loss_threshold} cp"


def _loss_fact(ctx: _Ctx, state: str, reason: str) -> Fact:
    r = ctx.review
    return Fact("engine.loss", "engine", {"state": state, "reason": reason, "loss_cp": r.loss_cp,
                                          "threshold_cp": ctx.loss_threshold,
                                          "eval_best": [r.eval_best.type, r.eval_best.value, r.eval_best.depth],
                                          "eval_after": None if r.eval_after is None else
                                          [r.eval_after.type, r.eval_after.value, r.eval_after.depth]})


# ----------------------------------------------------------------------------------------- từng lỗi
def _missed_mate(ctx: _Ctx) -> MistakeFinding:
    r, b, a = ctx.review, ctx.review.eval_best, ctx.review.eval_after
    if not (b.type == "mate" and b.value > 0):
        return MistakeFinding("missed_mate", NOT_APPLICABLE, notes=("Engine không thấy chiếu hết cho bạn ở thế trước nước đi.",))
    facts = [_pv_fact("engine.before", ctx.before, b)]
    if r.player_move_uci == r.best_move_uci or r.terminal == "checkmate":
        return MistakeFinding("missed_mate", NOT_DETECTED, facts=tuple(facts), notes=("Bạn đã đi nước chiếu hết / theo nước của engine.",))
    if r.terminal is not None:  # hòa theo luật cờ khi đang có chiếu hết
        facts.append(Fact("rules.terminal", "rules", {"terminal": r.terminal}))
    elif a is None:
        return MistakeFinding("missed_mate", UNDETERMINED, facts=tuple(facts), notes=("Không có đánh giá sau nước của bạn.",))
    else:
        facts.append(_pv_fact("engine.after", ctx.after, a))
        if a.type == "mate" and a.value > 0:
            return MistakeFinding("missed_mate", NOT_DETECTED, facts=tuple(facts),
                                  notes=(f"Vẫn chiếu hết được sau nước của bạn (engine: trước {b.value} nước, sau nước của bạn "
                                         f"còn {a.value} nước) — không tính là bỏ lỡ.",))
    if b.value > ctx.t.max_mate_moves:
        return MistakeFinding("missed_mate", UNDETERMINED, facts=tuple(facts),
                              notes=(f"Chiếu hết engine thấy dài hơn {ctx.t.max_mate_moves} nước: chưa khẳng định "
                                     "[giới hạn Mặc định Dev, chờ PO chốt].",))
    notes = () if ctx.before.best_line.steps[-1].is_checkmate else (
        "PV của engine dừng trước nước chiếu hết; chiếu hết chỉ dựa trên điểm mate của engine.",)
    return MistakeFinding("missed_mate", DETECTED, squares=(r.best_move_uci[2:4],), facts=tuple(facts), notes=notes)


def _king_danger(ctx: _Ctx, state: str, reason: str) -> MistakeFinding:
    r, b, a = ctx.review, ctx.review.eval_best, ctx.review.eval_after
    if a is None:
        return MistakeFinding("king_danger", NOT_APPLICABLE if r.terminal else UNDETERMINED,
                              notes=("Nước của bạn kết thúc ván." if r.terminal else "Không có đánh giá sau nước của bạn.",))
    facts = [_pv_fact("engine.after", ctx.after, a)]
    if a.type == "mate" and a.value < 0:
        if b.type == "mate" and b.value < 0:
            return MistakeFinding("king_danger", NOT_DETECTED, facts=tuple(facts),
                                  notes=("Thế trước nước đi đã bị chiếu hết bắt buộc theo engine; nước này không tạo ra nguy hiểm mới.",))
        notes = () if ctx.after.best_line.steps[-1].is_checkmate else (
            "PV của engine dừng trước nước chiếu hết; chiếu hết chỉ dựa trên điểm mate của engine.",)
        ksq = chess.Board(r.fen_after).king(ctx.player)
        return MistakeFinding("king_danger", DETECTED, "forced_mate_against",
                              squares=(chess.square_name(ksq),) if ksq is not None else (),
                              facts=tuple(facts + [_pv_fact("engine.before", ctx.before, b)]), notes=notes)
    if not ctx.t.king_attack:
        return MistakeFinding("king_danger", NOT_DETECTED, facts=tuple(facts),
                              notes=("Chỉ kiểm mức chiếu hết bắt buộc (mức 'vua bị tấn công' đang tắt).",))
    if state != "significant":
        return MistakeFinding("king_danger", NOT_DETECTED if state == "insignificant" else UNDETERMINED,
                              facts=tuple(facts), notes=(f"Không có giá: {reason}.",))
    # Mức có điều kiện [Mặc định Dev, chờ PO định nghĩa "nguy hiểm"]
    board = chess.Board(r.fen_after)
    checks = []
    for i, st in enumerate(ctx.after.best_line.steps[:ctx.t.king_attack_plies], 1):
        if board.turn != ctx.player and st.gives_check:
            checks.append({"ply": i, "san": st.move.san})
        board.push(chess.Move.from_uci(st.move.uci))
    if not checks:
        return MistakeFinding("king_danger", NOT_DETECTED, facts=tuple(facts),
                              notes=(f"Trong {ctx.t.king_attack_plies} nửa nước đầu PV của engine, đối thủ không chiếu.",))
    color = "white" if ctx.player == chess.WHITE else "black"
    ks_b = getattr(compute_snapshot(chess.Board(r.fen_before), "before"), color).king_safety
    ks_a = getattr(compute_snapshot(chess.Board(r.fen_after), "after"), color).king_safety
    worse = []
    if ks_b.status == ks_a.status == "available":
        if len(ks_a.zone_attacked_squares) > len(ks_b.zone_attacked_squares):
            worse.append({"indicator": "zone_attacked_squares", "before": ks_b.zone_attacked_squares,
                          "after": ks_a.zone_attacked_squares})
    sh_b, sh_a = _shield(chess.Board(r.fen_before), ctx.player), _shield(chess.Board(r.fen_after), ctx.player)
    if len(sh_a) < len(sh_b):
        worse.append({"indicator": "shield_pawns", "before": sh_b, "after": sh_a})
    facts += [Fact("engine.after.checks", "engine", {"checks": checks, "plies": ctx.t.king_attack_plies}),
              Fact("rules.king_safety", "rules", {"king_before": ks_b.king_square, "king_after": ks_a.king_square,
                                                    "worsened": worse}),
              _loss_fact(ctx, state, reason)]
    if not worse:
        return MistakeFinding("king_danger", NOT_DETECTED, facts=tuple(facts),
                              notes=("Đối thủ có nước chiếu trong PV nhưng nước của bạn không làm chỉ số an toàn vua nào "
                                     "xấu đi (ô quanh vua bị tấn công, tốt che vua).",))
    return MistakeFinding("king_danger", DETECTED, "king_attack", squares=(ks_a.king_square,), facts=tuple(facts),
                          notes=("Mức 'vua bị tấn công' là quy ước [Mặc định Dev, chờ PO định nghĩa], không phải dữ kiện engine.",))


def _hanging(ctx: _Ctx, state: str, reason: str) -> tuple[MistakeFinding, MistakeFinding]:
    """(hanging_piece, material_loss)."""
    r, a = ctx.review, ctx.review.eval_after

    def both(status, note, facts=()):
        return (MistakeFinding("hanging_piece", status, facts=tuple(facts), notes=(note,)),
                MistakeFinding("material_loss", status, facts=tuple(facts), notes=(note,)))

    if a is None:
        return both(NOT_APPLICABLE if r.terminal else UNDETERMINED,
                    "Nước của bạn kết thúc ván." if r.terminal else "Không có đánh giá sau nước của bạn.")
    if a.type == "mate" and a.value < 0 and not (r.eval_best.type == "mate" and r.eval_best.value < 0):
        return both(NOT_APPLICABLE, "Đối thủ có chiếu hết bắt buộc — xem 'để vua nguy hiểm'.")
    lf = _loss_fact(ctx, state, reason)
    if state != "significant":
        return both(NOT_DETECTED if state == "insignificant" else NOT_APPLICABLE, f"Không có giá: {reason}.", [lf])
    steps = ctx.after.best_line.steps
    trace = material_along_pv(r.fen_after, steps, ctx.player, ctx.t.quiet_plies, ctx.t.capture_window_plies)
    facts = [lf, _pv_fact("engine.after", ctx.after, a), trace.as_fact("rules.material_along_after_pv")]
    if trace.delta is None:
        return both(UNDETERMINED, "PV của engine quá ngắn hoặc dừng giữa chuỗi bắt quân: không xác định được vật chất (horizon).", facts)
    if trace.delta > -ctx.t.material_points:
        return both(NOT_DETECTED, f"Dọc PV của engine bạn không mất ≥ {ctx.t.material_points} điểm vật chất "
                                  f"(thay đổi {trace.delta:+d}).", facts)
    board = chess.Board(r.fen_after)
    first = chess.Move.from_uci(steps[0].move.uci)
    capsq = _captured_square(board, first)
    if capsq is not None:
        exp = piece_exposure(board, capsq)
        facts.append(Fact("rules.exposure_after", "rules", exp))
        if exp["threatened"]:
            sq = exp["square"]
            if sq == r.player_move_uci[2:4]:
                level = "moved_into_attack"
            else:
                bb = chess.Board(r.fen_before)
                pb = bb.piece_at(capsq)
                exp_b = piece_exposure(bb, capsq) if pb is not None and pb.color == ctx.player else None
                if exp_b is not None:
                    facts.append(Fact("rules.exposure_before", "rules", exp_b))
                level = "not_rescued" if exp_b is not None and exp_b["threatened"] else "exposed_by_move"
            hang = MistakeFinding("hanging_piece", DETECTED, level, (sq,), tuple(facts),
                                  ("Quân bị tấn công/bảo vệ theo pseudo-attack (bỏ ghim, không x-ray); mất vật chất theo PV "
                                   "của engine.",))
            return hang, MistakeFinding("material_loss", NOT_APPLICABLE, notes=("Đã báo trong 'treo quân'.",))
        note = "Nước bắt quân đầu PV nhắm vào quân không phải ứng viên bị đe dọa theo luật cờ: không gọi là treo quân."
    else:
        note = "Nước đầu PV của engine không phải nước bắt quân: không gọi là treo quân."
    return (MistakeFinding("hanging_piece", NOT_DETECTED, facts=tuple(facts), notes=(note,)),
            MistakeFinding("material_loss", DETECTED, None, (), tuple(facts),
                           ("Không gán tên đòn chiến thuật (thuộc Tactical Detector, chưa làm).",)))


def _missed_capture(ctx: _Ctx, state: str, reason: str) -> MistakeFinding:
    r, b = ctx.review, ctx.review.eval_best
    if b.type == "mate":
        return MistakeFinding("missed_capture", NOT_APPLICABLE, notes=("Thế trước có điểm chiếu hết — xem 'bỏ lỡ chiếu hết'.",))
    if r.player_move_uci == r.best_move_uci:
        return MistakeFinding("missed_capture", NOT_DETECTED, notes=("Bạn đã đi nước tốt nhất của engine.",))
    steps = ctx.before.best_line.steps
    board = chess.Board(r.fen_before)
    best = chess.Move.from_uci(steps[0].move.uci)
    capsq = _captured_square(board, best)
    if capsq is None:
        return MistakeFinding("missed_capture", NOT_DETECTED,
                              notes=("Nước tốt nhất của engine không phải nước bắt quân (không kiểm các nước bắt quân ngoài "
                                     "PV #1: MultiPV chưa bật).",))
    lf = _loss_fact(ctx, state, reason)
    if state != "significant":
        return MistakeFinding("missed_capture", NOT_DETECTED if state == "insignificant" else NOT_APPLICABLE,
                              facts=(lf,), notes=(f"Không có giá: {reason}.",))
    trace = material_along_pv(r.fen_before, steps, ctx.player, ctx.t.quiet_plies, ctx.t.capture_window_plies)
    facts = [lf, _pv_fact("engine.before", ctx.before, b), trace.as_fact("rules.material_along_before_pv"),
             Fact("rules.exposure_before", "rules", piece_exposure(board, capsq))]
    pm = chess.Move.from_uci(r.player_move_uci)
    pm_cap = _captured_square(board, pm)
    if pm_cap is not None:
        facts.append(Fact("rules.player_capture", "rules", {"square": chess.square_name(pm_cap),
                                                             "piece": chess.piece_name(board.piece_type_at(pm_cap))}))
    if trace.delta is None:
        return MistakeFinding("missed_capture", UNDETERMINED, facts=tuple(facts),
                              notes=("PV của engine quá ngắn hoặc dừng giữa chuỗi bắt quân: không xác định được vật chất (horizon).",))
    if trace.delta < ctx.t.material_points:
        return MistakeFinding("missed_capture", NOT_DETECTED, facts=tuple(facts),
                              notes=(f"Dọc PV của nước bắt quân, bạn không được ≥ {ctx.t.material_points} điểm vật chất "
                                     f"(thay đổi {trace.delta:+d}).",))
    return MistakeFinding("missed_capture", DETECTED, "other_capture" if pm_cap is not None else None,
                          (chess.square_name(capsq),), tuple(facts))


def _undefended(ctx: _Ctx, state: str, reason: str, hanging: MistakeFinding) -> MistakeFinding:
    r, a = ctx.review, ctx.review.eval_after
    if a is None:
        return MistakeFinding("undefended_piece", NOT_APPLICABLE if r.terminal else UNDETERMINED,
                              notes=("Nước của bạn kết thúc ván." if r.terminal else "Không có đánh giá sau nước của bạn.",))
    board, bb = chess.Board(r.fen_after), chess.Board(r.fen_before)
    cands = []
    for sq, p in board.piece_map().items():
        if p.color != ctx.player or p.piece_type == chess.KING:
            continue
        exp = piece_exposure(board, sq)
        if exp["attackers"] and not exp["defenders"]:
            pb = bb.piece_at(sq)
            was = (pb is not None and pb == p and chess.square_name(sq) != r.player_move_uci[2:4]
                   and (e := piece_exposure(bb, sq))["attackers"] and not e["defenders"])
            exp["new"] = not was
            cands.append(exp)
    cands.sort(key=lambda e: chess.parse_square(e["square"]))
    facts = [Fact("rules.undefended_attacked_after", "rules", {"pieces": cands})]
    if not cands:
        return MistakeFinding("undefended_piece", NOT_DETECTED, facts=tuple(facts),
                              notes=("Sau nước của bạn không có quân nào (trừ vua) vừa bị tấn công vừa không được bảo vệ.",))
    steps = ctx.after.best_line.steps
    first = chess.Move.from_uci(steps[0].move.uci)
    capsq = _captured_square(board, first)
    target = chess.square_name(capsq) if capsq is not None else None
    confirmed = [c for c in cands if c["square"] == target]
    facts.append(_pv_fact("engine.after", ctx.after, a))
    if not confirmed:
        return MistakeFinding("undefended_piece", NOT_DETECTED, squares=tuple(c["square"] for c in cands), facts=tuple(facts),
                              notes=("Engine không bắt quân này ở nước đầu PV — không xác nhận là lỗi (có thể là quân độc "
                                     "hoặc có phản đòn; searchmoves chưa bật).",))
    if hanging.status == DETECTED and target in hanging.squares:
        return MistakeFinding("undefended_piece", NOT_APPLICABLE, squares=(target,), facts=tuple(facts),
                              notes=("Cùng quân đã báo trong 'treo quân' (dữ kiện 0 quân bảo vệ nằm trong bằng chứng ở đó).",))
    lf = _loss_fact(ctx, state, reason)
    facts.append(lf)
    if state != "significant":
        return MistakeFinding("undefended_piece", NOT_DETECTED if state == "insignificant" else NOT_APPLICABLE,
                              squares=(target,), facts=tuple(facts), notes=(f"Engine bắt quân này nhưng không có giá: {reason}.",))
    return MistakeFinding("undefended_piece", DETECTED, "created_by_move" if confirmed[0]["new"] else "left_undefended",
                          (target,), tuple(facts))


# ----------------------------------------------------------------------------------------- điểm vào
def detect_mistakes(review: MoveReview, before: EvidencePackage, after: EvidencePackage | None,
                    thresholds: MistakeThresholds = MistakeThresholds()) -> tuple[MistakeFinding, ...]:
    """Một :class:`MistakeFinding` cho mỗi loại trong :data:`KINDS`, theo đúng thứ tự đó.

    ``review``/``before``/``after`` phải là bộ đã dùng cho :func:`movetrace.game.review.review_move` (cùng thế cờ).
    """
    if before.input.fen.split()[:4] != review.fen_before.split()[:4]:
        raise ValueError("Phân tích 'before' không thuộc thế cờ trước nước của người chơi.")
    if after is not None and after.input.fen.split()[:4] != review.fen_after.split()[:4]:
        raise ValueError("Phân tích 'after' không thuộc thế cờ sau nước của người chơi.")
    if review.eval_after is not None and after is None:
        raise ValueError("Thiếu phân tích 'after'.")
    player = chess.Board(review.fen_before).turn
    ctx = _Ctx(review, before, after, player, thresholds,
               thresholds.loss_cp if thresholds.loss_cp is not None else review.thresholds.inaccuracy)
    if review.category == "best":
        note = ("Bạn đã đi đúng nước tốt nhất của engine.",)
        return tuple(MistakeFinding(k, NOT_DETECTED, notes=note) for k in KINDS)
    state, reason = _loss(ctx)
    hanging, material = _hanging(ctx, state, reason)
    out = {"missed_mate": _missed_mate(ctx), "king_danger": _king_danger(ctx, state, reason),
           "hanging_piece": hanging, "material_loss": material,
           "missed_capture": _missed_capture(ctx, state, reason),
           "undefended_piece": _undefended(ctx, state, reason, hanging)}
    return tuple(out[k] for k in KINDS)
