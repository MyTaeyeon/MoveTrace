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
