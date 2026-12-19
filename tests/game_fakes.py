"""Engine/nhận diện giả cho test theo dõi ván (không cần Stockfish, model hay Qt)."""
from __future__ import annotations

import chess
import chess.engine

from movetrace import app
from movetrace.engine import EngineConfig, StockfishAdapter

from tests.conftest import FakeEngine


class ScriptedEngine(FakeEngine):
    """Trả kết quả theo thế cờ: ``table[fen4] = (pv_uci_list, cp hoặc ('mate', n))`` (góc nhìn bên đi);
    thế cờ không có trong bảng -> nước hợp lệ đầu tiên (theo thứ tự UCI), cp = 0."""

    def __init__(self, table, calls):
        super().__init__()
        self.table, self.calls = table, calls

    def analyse(self, board, limit, multipv=None):
        key = " ".join(board.fen().split()[:4])
        self.calls.append(key)
        pv, score = self.table.get(key, (None, 0))
        if pv is None:
            pv = [sorted(m.uci() for m in board.legal_moves)[0]]
        s = chess.engine.Mate(score[1]) if isinstance(score, tuple) else chess.engine.Cp(score)
        return [{"depth": 12, "seldepth": 14, "multipv": 1, "score": chess.engine.PovScore(s, board.turn),
                 "pv": [chess.Move.from_uci(u) for u in pv]}]


class ScriptedPipeline:
    def __init__(self, table=None):
        self.table = table or {}
        self.calls: list[str] = []
        self.cfg = EngineConfig(depth=12)

    def adapter(self):
        return StockfishAdapter(self.cfg, popen=lambda path, **kw: ScriptedEngine(self.table, self.calls))

    def analyze(self, fen):
        return app.analyze(fen, self.cfg, adapter=self.adapter())

    def explain(self, fen):
        return app.explain(fen, self.cfg, adapter=self.adapter())


def fen4(fen: str) -> str:
    return " ".join(fen.split()[:4])


def drawn(placement: str, player: chess.Color) -> str:
    """Vị trí quân như trên ảnh khi quân của ``player`` ở phía dưới."""
    if player == chess.WHITE:
        return placement
    b = chess.Board(None)
    b.set_board_fen(placement)
    return b.transform(chess.flip_vertical).transform(chess.flip_horizontal).board_fen()


def recognition(placement: str, player: chess.Color = chess.WHITE, warnings=(), status="ok", orientation=None,
                orientation_certain=True) -> dict:
    return {"status": status, "fen_as_drawn": drawn(placement, player), "warnings": [{"code": "x", "message": w} for w in warnings],
            "orientation": orientation or ("white_bottom" if player == chess.WHITE else "black_bottom"),
            "orientation_certain": orientation_certain}


def play(*sans: str, fen: str = chess.STARTING_FEN) -> chess.Board:
    b = chess.Board(fen)
    for s in sans:
        b.push_san(s)
    return b
