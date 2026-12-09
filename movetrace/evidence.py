"""Evidence Builder (Phase 2: tối thiểu) - dựng EvidencePackage từ Board + kết quả engine.

Gộp trách nhiệm tái dựng vị trí (M2). Delta (M3) và tactics (M4) chưa triển khai: không có trường
tương ứng trong package, không đoán.
"""

from __future__ import annotations

import chess

from . import __version__
from .delta import analyze_move_delta
from .engine import EngineLine, EngineResult
from .errors import EngineCommunicationError
from .schema import (
    Candidate,
    EngineMeta,
    Evaluation,
    EvidencePackage,
    InputInfo,
    Meta,
    MoveInfo,
    Step,
)

_COLOR = {chess.WHITE: "white", chess.BLACK: "black"}
LIMITATIONS = [
    "Dữ kiện gồm: engine (PV, evaluation), luật cờ (bắt quân, chiếu) và delta của NƯỚC ĐẦU TIÊN trong PV #1 (`deltas`). Không phân tích các nước tiếp theo của PV hay PV khác.",
    "Chưa có phát hiện đòn chiến thuật và không có đánh giá tốt/xấu ngoài evaluation của engine.",
    "Các candidate chỉ gồm MultiPV đã cấu hình; không có thông tin về nước ngoài danh sách này.",
]


def _move_info(board: chess.Board, move: chess.Move) -> MoveInfo:
    piece = board.piece_at(move.from_square)
    return MoveInfo(
        uci=move.uci(),
        san=board.san(move),
        piece=chess.piece_name(piece.piece_type),
        from_square=chess.square_name(move.from_square),
        to_square=chess.square_name(move.to_square),
        promotion=chess.piece_name(move.promotion) if move.promotion else None,
    )


def reconstruct_pv(board: chess.Board, pv: list[chess.Move], line_id: str) -> list[Step]:
    """Áp lần lượt từng nước PV lên bản sao của board; nước không hợp lệ -> lỗi (không bỏ qua)."""
    work = board.copy(stack=False)
    steps: list[Step] = []
    for ply, move in enumerate(pv, start=1):
        if not work.is_legal(move):
            raise EngineCommunicationError(f"PV chứa nước không hợp lệ ở ply {ply}: {move.uci()}")
        info = _move_info(work, move)
        mover = _COLOR[work.turn]
        captured = None
        if work.is_en_passant(move):
            captured = "pawn"
        elif work.is_capture(move):
            captured = chess.piece_name(work.piece_at(move.to_square).piece_type)
        gives_check = work.gives_check(move)
        work.push(move)
        steps.append(
            Step(
                id=f"{line_id}.S{ply}",
                source="rules",
                confidence="exact",
                ply=ply,
                mover=mover,
                move=info,
                captured=captured,
                gives_check=gives_check,
                is_checkmate=work.is_checkmate(),
                fen_after=work.fen(),
            )
        )
    return steps


def _evaluation(board: chess.Board, line: EngineLine) -> Evaluation:
    rel = line.score.relative
    white = line.score.white()
    if rel.is_mate():
        return Evaluation(type="mate", value=rel.mate(), white_value=white.mate())
    return Evaluation(type="cp", value=rel.score(), white_value=white.score())


def build_evidence(fen_original: str, board: chess.Board, result: EngineResult) -> EvidencePackage:
    if not result.lines:
        raise EngineCommunicationError("Engine không trả về dòng phân tích nào.")
    cfg = result.config
    candidates = []
    ordered = sorted(result.lines, key=lambda l: l.rank)
    for line in ordered:
        cid = f"L{line.rank}"
        steps = reconstruct_pv(board, line.pv, cid)
        candidates.append(
            Candidate(
                id=cid,
                source="engine",
                confidence="engine",
                rank=line.rank,
                depth=line.depth,
                seldepth=line.seldepth,
                eval=_evaluation(board, line),
                first_move=steps[0].move,
                steps=steps,
            )
        )
    # Phase 3: delta chỉ cho nước đầu tiên của PV #1 (quyết định PO).
    best = candidates[0]
    deltas = analyze_move_delta(board, ordered[0].pv[0], best.steps[0].id)
    return EvidencePackage(
        meta=Meta(
            movetrace_version=__version__,
            chess_library_version=chess.__version__,
            engine=EngineMeta(
                name=result.engine_name,
                depth_limit=cfg.depth,
                multipv=cfg.multipv,
                threads=cfg.threads,
                hash_mb=cfg.hash_mb,
            ),
        ),
        input=InputInfo(
            id="INPUT",
            source="input",
            confidence="exact",
            fen_original=fen_original,
            fen=board.fen(),
            side_to_move=_COLOR[board.turn],
            fullmove_number=board.fullmove_number,
        ),
        candidates=candidates,
        best_line_id=best.id,
        deltas=deltas,
        limitations=list(LIMITATIONS),
    )
