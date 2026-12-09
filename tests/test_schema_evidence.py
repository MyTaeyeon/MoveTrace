import chess
import chess.engine
import pytest
from pydantic import ValidationError

from movetrace.app import analyze, format_text
from movetrace.engine import EngineConfig, StockfishAdapter
from movetrace.errors import EngineCommunicationError, GameOverError, InvalidFenError
from movetrace.evidence import build_evidence, reconstruct_pv
from movetrace.schema import EvidencePackage

from .conftest import FakeEngine, MATE_IN_1_FEN, START_FEN, info


def make_package(fen, infos, cfg=None):
    calls = []

    def popen(path, **kw):
        calls.append(path)
        return FakeEngine(infos)

    return analyze(fen, cfg or EngineConfig(depth=10), adapter=StockfishAdapter(cfg or EngineConfig(depth=10), popen=popen)), calls


def mate_pkg():
    score = chess.engine.PovScore(chess.engine.Mate(1), chess.WHITE)
    return make_package(MATE_IN_1_FEN, [info(MATE_IN_1_FEN, ["h5f7"], score=score, depth=10)])[0]


def test_pv_reconstruction_applies_legal_moves():
    board = chess.Board()
    pv = [chess.Move.from_uci(u) for u in ["e2e4", "e7e5", "g1f3"]]
    steps = reconstruct_pv(board, pv, "L1")
    assert [s.id for s in steps] == ["L1.S1", "L1.S2", "L1.S3"]
    assert [s.move.san for s in steps] == ["e4", "e5", "Nf3"]
    expected = chess.Board()
    for m in pv:
        expected.push(m)
    assert steps[-1].fen_after == expected.fen()
    assert [s.mover for s in steps] == ["white", "black", "white"]


def test_pv_with_illegal_move_rejected():
    with pytest.raises(EngineCommunicationError):
        reconstruct_pv(chess.Board(), [chess.Move.from_uci("e2e5")], "L1")


def test_mate_package_facts():
    pkg = mate_pkg()
    step = pkg.best_line.steps[0]
    assert pkg.best_move.san == "Qxf7#"
    assert step.captured == "pawn" and step.gives_check and step.is_checkmate
    assert pkg.best_line.eval.type == "mate" and pkg.best_line.eval.value == 1
    assert pkg.best_line.depth == 10
    assert pkg.best_move.uci in {m.uci() for m in chess.Board(MATE_IN_1_FEN).legal_moves}
    assert pkg.input.fen_original == MATE_IN_1_FEN and pkg.input.side_to_move == "white"
    assert pkg.meta.engine.depth_limit == 10 and pkg.meta.engine.threads == 1


def test_cp_eval_pov_conversion():
    # Đen đến lượt, +35 theo góc nhìn bên đi => -35 theo góc nhìn Trắng
    fen = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
    pkg, _ = make_package(fen, [info(fen, ["e7e5"])])
    ev = pkg.best_line.eval
    assert (ev.type, ev.value, ev.white_value) == ("cp", 35, -35)


def test_evidence_ids_unique_and_have_provenance():
    pkg = mate_pkg()
    ids = [e.id for e in pkg.all_evidence()]
    assert len(ids) == len(set(ids)) == 3  # INPUT, L1, L1.S1
    for e in pkg.all_evidence():
        assert e.source in {"input", "engine", "rules", "heuristic"}
        assert e.confidence in {"exact", "engine", "heuristic"}
    assert pkg.schema_version


def test_duplicate_ids_rejected():
    data = mate_pkg().model_dump()
    data["candidates"][0]["steps"][0]["id"] = "L1"
    with pytest.raises(ValidationError, match="trùng"):
        EvidencePackage.model_validate(data)


def test_invalid_source_rejected():
    data = mate_pkg().model_dump()
    data["candidates"][0]["source"] = "llm"
    with pytest.raises(ValidationError):
        EvidencePackage.model_validate(data)


def test_best_line_must_exist():
    data = mate_pkg().model_dump()
    data["best_line_id"] = "L9"
    with pytest.raises(ValidationError):
        EvidencePackage.model_validate(data)


def test_json_roundtrip():
    pkg = mate_pkg()
    again = EvidencePackage.from_json(pkg.to_json())
    assert again == pkg
    assert EvidencePackage.model_validate_json(pkg.to_json()).best_move.uci == "h5f7"


def test_text_output_contains_move_and_eval():
    text = format_text(mate_pkg())
    assert "Qxf7#" in text and "chiếu hết" in text and "Độ sâu: 10" in text


def test_engine_not_called_on_invalid_or_finished_position():
    def popen(path, **kw):
        raise AssertionError("engine không được gọi")

    adapter = StockfishAdapter(popen=popen)
    with pytest.raises(InvalidFenError):
        analyze("rác", adapter=adapter)
    with pytest.raises(GameOverError):
        analyze("rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3", adapter=adapter)
    with pytest.raises(GameOverError):
        analyze("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1", adapter=adapter)
