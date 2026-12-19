"""Phát hiện lỗi với Stockfish thật (pytest -m integration). Chỉ kiểm các trường hợp rõ ràng, không phụ thuộc chi tiết PV."""
from __future__ import annotations

import chess
import pytest

from movetrace.app import analyze
from movetrace.engine import EngineConfig, resolve_stockfish_path
from movetrace.errors import EngineNotFoundError
from movetrace.game.mistakes import DETECTED, detect_mistakes
from movetrace.game.review import review_move

pytestmark = pytest.mark.integration

try:
    resolve_stockfish_path()
except EngineNotFoundError:
    pytest.skip("không có Stockfish", allow_module_level=True)

CFG = EngineConfig(depth=14, timeout=60)


def _detect(sans, move_san):
    b = chess.Board()
    for s in sans:
        b.push_san(s)
    fb, player = b.fen(), b.turn
    mv = b.parse_san(move_san)
    b.push(mv)
    before = analyze(fb, CFG)
    after = None if b.is_game_over() else analyze(b.fen(), CFG)
    r = review_move(player, fb, mv.uci(), before, after)
    return {f.kind: f for f in detect_mistakes(r, before, after)}


def detected(found):
    return {k for k, f in found.items() if f.status == DETECTED}


def test_real_engine_missed_mate_and_hung_queen():
    f = _detect(["e4", "e5", "Bc4", "Nc6", "Qh5", "Nf6"], "d3")
    assert {"missed_mate", "hanging_piece"} <= detected(f)
    assert f["hanging_piece"].squares == ("h5",)


def test_real_engine_forced_mate_against():
    f = _detect(["f3", "e5"], "g4")
    assert f["king_danger"].status == DETECTED and f["king_danger"].level == "forced_mate_against"


def test_real_engine_missed_queen_capture():
    f = _detect(["e4", "e5", "Nf3", "Qg5"], "d4")
    assert "missed_capture" in detected(f) and f["missed_capture"].squares == ("g5",)


def test_real_engine_hung_queen_black():
    f = _detect(["e4", "e5", "Nf3"], "Qg5")
    assert f["hanging_piece"].status == DETECTED and f["hanging_piece"].level == "moved_into_attack"


def test_real_engine_sound_opening_move_has_no_mistakes():
    f = _detect(["e4", "e5"], "Nc3")
    assert detected(f) == set()
