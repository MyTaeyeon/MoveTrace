"""Cần Stockfish thật. Chạy: pytest -m integration  (đặt MOVETRACE_STOCKFISH nếu không nằm trong PATH)."""

import subprocess

import chess
import pytest

from movetrace.app import analyze
from movetrace.engine import EngineConfig, resolve_stockfish_path
from movetrace.errors import EngineNotFoundError
from movetrace.schema import EvidencePackage

from .conftest import MATE_IN_1_FEN, START_FEN

pytestmark = pytest.mark.integration

try:
    resolve_stockfish_path()
except EngineNotFoundError:
    pytest.skip("không có Stockfish", allow_module_level=True)

CFG = EngineConfig(depth=10, timeout=60)


def test_start_position_best_move_legal_and_pv_replayable():
    pkg = analyze(START_FEN, CFG)
    board = chess.Board(START_FEN)
    assert chess.Move.from_uci(pkg.best_move.uci) in board.legal_moves
    for step in pkg.best_line.steps:
        board.push_uci(step.move.uci)  # nếu không hợp lệ sẽ ném lỗi
    assert board.fen() == pkg.best_line.steps[-1].fen_after
    assert pkg.best_line.depth >= 10
    assert EvidencePackage.from_json(pkg.to_json()) == pkg


def test_mate_in_one_found():
    pkg = analyze(MATE_IN_1_FEN, CFG)
    assert pkg.best_move.uci == "h5f7"
    assert pkg.best_line.eval.type == "mate" and pkg.best_line.eval.value == 1


def test_multipv_returns_n_lines():
    pkg = analyze(START_FEN, EngineConfig(depth=8, multipv=3))
    assert [c.rank for c in pkg.candidates] == [1, 2, 3]
    assert len({c.first_move.uci for c in pkg.candidates}) == 3


def test_no_leaked_process():
    analyze(START_FEN, EngineConfig(depth=6))
    out = subprocess.run(["pgrep", "-x", "stockfish"], capture_output=True, text=True).stdout
    assert out.strip() == ""


def test_delta_with_real_engine_first_move_only():
    pkg = analyze(START_FEN, EngineConfig(depth=10))
    assert len(pkg.best_line.steps) > 1  # PV nhiều nước, nhưng delta chỉ cho nước đầu
    assert {d.step_ref for d in pkg.deltas} == {"L1.S1"}
    board = chess.Board(START_FEN)
    first = chess.Move.from_uci(pkg.best_move.uci)
    after = board.copy(); after.push(first)
    mv = next(d for d in pkg.deltas if d.event_type in ("piece_move", "castling", "promotion"))
    assert mv.uci == first.uci()
    assert EvidencePackage.from_json(pkg.to_json()) == pkg


def test_delta_mate_in_one_real_engine():
    pkg = analyze(MATE_IN_1_FEN, EngineConfig(depth=10))
    by = {d.event_type: d for d in pkg.deltas}
    assert by["piece_move"].piece == "queen" and by["capture"].captured_piece == "pawn"
    assert by["material_change"].derived_from == [by["capture"].id]


def test_features_do_not_change_best_move_or_evidence_real_engine():
    from movetrace.app import analyze_with_features
    from movetrace.feature_schema import MoveTraceOutput

    for fen in (START_FEN, MATE_IN_1_FEN, "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "8/P7/8/8/8/8/k6K/8 w - - 0 1"):
        plain = analyze(fen, EngineConfig(depth=10))
        out = analyze_with_features(fen, EngineConfig(depth=10))
        assert out.evidence_package == plain  # best move, PV, evaluation, delta Phase 3 giữ nguyên
        assert out.feature_report.move_uci == plain.best_move.uci
        assert MoveTraceOutput.from_json(out.to_json()) == out


def test_explain_real_engine_consistent_with_phase4_and_baseline_best_move():
    from movetrace.app import analyze_with_features, explain
    from movetrace.explain_schema import ExplainOutput
    from movetrace.narrator import check_narration

    for fen in (START_FEN, MATE_IN_1_FEN, "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "8/P7/8/8/8/8/k6K/8 w - - 0 1",
                "rnbqkbnr/ppp1pppp/8/3pP3/8/8/PPPP1PPP/RNBQKBNR w KQkq d6 0 3"):
        base = analyze_with_features(fen, EngineConfig(depth=10))
        out = explain(fen, EngineConfig(depth=10))
        assert out.evidence_package == base.evidence_package and out.feature_report == base.feature_report
        b = out.explain_bundle
        assert b.candidates[0].move_uci == base.evidence_package.best_move.uci
        assert check_narration(b, b.explanations) == [] and all(v.status == "valid" for v in b.validations)
        assert ExplainOutput.from_json(out.to_json()) == out
