import pytest

from movetrace.errors import GameOverError, InvalidFenError, InvalidPositionError
from movetrace.validator import validate_fen

from .conftest import MATE_IN_1_FEN, START_FEN


@pytest.mark.parametrize("fen", [
    START_FEN,
    MATE_IN_1_FEN,
    "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1",  # tàn cuộc
    "rnbqkbnr/ppp1pppp/8/3pP3/8/8/PPPP1PPP/RNBQKBNR w KQkq d6 0 3",  # en passant
])
def test_valid_fen_accepted(fen):
    board = validate_fen(fen)
    assert any(board.legal_moves)


@pytest.mark.parametrize("fen", ["", "   ", "xyz", "8/8/8/8/8/8/8 w - - 0 1", "x" * 200,
                                 "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR x KQkq - 0 1"])
def test_malformed_fen_rejected(fen):
    with pytest.raises(InvalidFenError):
        validate_fen(fen)


@pytest.mark.parametrize("fen", [
    "8/8/8/8/8/8/8/4K3 w - - 0 1",  # thiếu vua đen
    "4k3/8/8/8/8/8/8/8 w - - 0 1",  # thiếu vua trắng
    "4k3/8/8/8/8/8/8/3KK3 w - - 0 1",  # 2 vua trắng
    "P3k3/8/8/8/8/8/8/4K3 w - - 0 1",  # tốt ở hàng 8
    "4k3/8/8/8/8/8/8/4K2R w Q - 0 1",  # quyền nhập thành sai
])
def test_invalid_position_rejected(fen):
    with pytest.raises(InvalidPositionError):
        validate_fen(fen)


def test_opposite_check_rejected():
    # Trắng đến lượt nhưng vua đen đang bị chiếu bởi xe trắng
    with pytest.raises(InvalidPositionError):
        validate_fen("4k3/8/8/8/8/8/8/K3R3 w - - 0 1")


def test_checkmate_detected():
    with pytest.raises(GameOverError) as ei:
        validate_fen("rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3")
    assert ei.value.reason == "checkmate"


def test_stalemate_detected():
    with pytest.raises(GameOverError) as ei:
        validate_fen("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
    assert ei.value.reason == "stalemate"
