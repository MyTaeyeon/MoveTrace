import threading

import chess
import chess.engine
import pytest

from movetrace.engine import EngineConfig, StockfishAdapter, resolve_stockfish_path
from movetrace.errors import (
    EngineCommunicationError,
    EngineNotFoundError,
    EngineStartError,
    EngineTimeoutError,
)

from .conftest import FakeEngine, MATE_IN_1_FEN, START_FEN, info


def test_best_move_is_first_pv_move_and_legal(fake_popen):
    board = chess.Board(START_FEN)
    popen, engines = fake_popen(lambda: FakeEngine([info(START_FEN, ["e2e4", "e7e5"], depth=12)]))
    result = StockfishAdapter(EngineConfig(depth=12), popen=popen).analyse(board)
    assert result.best_move == result.lines[0].pv[0] == chess.Move.from_uci("e2e4")
    assert result.best_move in board.legal_moves
    assert result.lines[0].depth == 12
    assert result.engine_name == "FakeFish 1"
    assert engines[0].quit_called
    assert engines[0].configured == {"Threads": 1, "Hash": 64}


def test_multipv_list_sorted_by_rank(fake_popen):
    infos = [info(START_FEN, ["d2d4"], multipv=2), info(START_FEN, ["e2e4"], multipv=1)]
    popen, _ = fake_popen(lambda: FakeEngine(infos))
    result = StockfishAdapter(EngineConfig(multipv=2), popen=popen).analyse(chess.Board())
    assert [l.rank for l in result.lines] == [1, 2]
    assert result.best_move.uci() == "e2e4"


def test_engine_closed_on_error(fake_popen):
    popen, engines = fake_popen(lambda: FakeEngine(analyse_exc=chess.engine.EngineError("boom")))
    with pytest.raises(EngineCommunicationError):
        StockfishAdapter(popen=popen).analyse(chess.Board())
    assert engines[0].quit_called


def test_engine_terminated_is_communication_error(fake_popen):
    popen, _ = fake_popen(lambda: FakeEngine(analyse_exc=chess.engine.EngineTerminatedError("died")))
    with pytest.raises(EngineCommunicationError):
        StockfishAdapter(popen=popen).analyse(chess.Board())


def test_incomplete_engine_output_rejected(fake_popen):
    popen, _ = fake_popen(lambda: FakeEngine([{"depth": 5}]))
    with pytest.raises(EngineCommunicationError):
        StockfishAdapter(popen=popen).analyse(chess.Board())


def test_timeout_kills_engine_and_raises(fake_popen):
    popen, engines = fake_popen(lambda: FakeEngine(hang_event=threading.Event()))
    with pytest.raises(EngineTimeoutError):
        StockfishAdapter(EngineConfig(timeout=0.2), popen=popen).analyse(chess.Board())
    assert engines[0].close_called


def test_start_failures(fake_popen):
    def nf(path, **kw):
        raise FileNotFoundError(path)

    def bad(path, **kw):
        raise chess.engine.EngineTerminatedError("no uci")

    with pytest.raises(EngineNotFoundError):
        StockfishAdapter(popen=nf).analyse(chess.Board())
    with pytest.raises(EngineStartError):
        StockfishAdapter(popen=bad).analyse(chess.Board())


def test_missing_binary_path_reported(monkeypatch):
    monkeypatch.setenv("MOVETRACE_STOCKFISH", "/khong/ton/tai/stockfish")
    with pytest.raises(EngineNotFoundError):
        resolve_stockfish_path()
