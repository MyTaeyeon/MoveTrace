import chess
import chess.engine
import pytest

MATE_IN_1_FEN = "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4"
START_FEN = chess.STARTING_FEN


class FakeEngine:
    """Engine giả theo giao diện SimpleEngine; ghi lại việc đóng tiến trình."""

    def __init__(self, infos=None, analyse_exc=None, hang_event=None):
        self.infos = infos
        self.analyse_exc = analyse_exc
        self.hang_event = hang_event
        self.id = {"name": "FakeFish 1"}
        self.options = {"Threads": object(), "Hash": object()}
        self.configured = None
        self.quit_called = False
        self.close_called = False

    def configure(self, opts):
        self.configured = opts

    def analyse(self, board, limit, multipv=None):
        if self.hang_event is not None:
            self.hang_event.wait(5)  # bị đánh thức khi close() được gọi
            raise chess.engine.EngineTerminatedError("killed")
        if self.analyse_exc:
            raise self.analyse_exc
        return self.infos

    def quit(self):
        self.quit_called = True

    def close(self):
        self.close_called = True
        if self.hang_event is not None:
            self.hang_event.set()


def info(board_fen, uci_pv, score=None, depth=10, multipv=1):
    board = chess.Board(board_fen)
    return {
        "depth": depth,
        "seldepth": depth + 2,
        "multipv": multipv,
        "score": score or chess.engine.PovScore(chess.engine.Cp(35), board.turn),
        "pv": [chess.Move.from_uci(u) for u in uci_pv],
    }


@pytest.fixture
def fake_popen():
    """Trả (popen, engines) - popen tạo FakeEngine mới mỗi lần gọi."""

    def make(engine_factory):
        engines = []

        def popen(path, **kwargs):
            e = engine_factory()
            engines.append(e)
            return e

        return popen, engines

    return make
