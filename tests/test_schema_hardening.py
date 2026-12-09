"""Hardening Phase 3: QA-3-001 (delta <-> step) và QA-3-002 (schema_version)."""

import copy
import json

import chess
import pytest
from pydantic import ValidationError

from movetrace.app import analyze
from movetrace.delta import analyze_move_delta
from movetrace.engine import EngineConfig, StockfishAdapter
from movetrace.schema import SCHEMA_VERSION, SUPPORTED_SCHEMA_VERSIONS, EvidencePackage

from .conftest import FakeEngine, MATE_IN_1_FEN, START_FEN, info


def build(fen, infos, multipv=1):
    cfg = EngineConfig(depth=10, multipv=multipv)
    return analyze(fen, cfg, adapter=StockfishAdapter(cfg, popen=lambda path, **kw: FakeEngine(infos)))


@pytest.fixture
def base():
    """Package 2 candidate: L1 = e4 e5, L2 = d4 d5; delta của L1.S1."""
    infos = [info(START_FEN, ["e2e4", "e7e5"], multipv=1), info(START_FEN, ["d2d4", "d7d5"], multipv=2)]
    return json.loads(build(START_FEN, infos, multipv=2).to_json())


@pytest.fixture
def mate():
    return json.loads(build(MATE_IN_1_FEN, [info(MATE_IN_1_FEN, ["h5f7"])]).to_json())


def dump(events):
    return [json.loads(e.model_dump_json()) for e in events]


def load(data):
    return EvidencePackage.model_validate(data)


# ---------------- QA-3-001 ----------------

def test_valid_package_passes(base):
    pkg = load(base)
    assert pkg.deltas and {d.step_ref for d in pkg.deltas} == {"L1.S1"}


def test_package_without_deltas_valid(base):
    base["deltas"] = []
    assert load(base).deltas == []


def test_delta_on_second_step_of_best_line_rejected(base):
    after_e4 = chess.Board(START_FEN)
    after_e4.push_uci("e2e4")
    base["deltas"] = dump(analyze_move_delta(after_e4, chess.Move.from_uci("e7e5"), "L1.S2"))
    with pytest.raises(ValidationError, match="không phải nước đầu tiên"):
        load(base)


def test_delta_on_pv2_rejected(base):
    base["deltas"] = dump(analyze_move_delta(chess.Board(START_FEN), chess.Move.from_uci("d2d4"), "L2.S1"))
    with pytest.raises(ValidationError, match="không phải nước đầu tiên"):
        load(base)


def test_delta_with_unknown_step_rejected(base):
    for d in base["deltas"]:
        d["step_ref"] = "L9.S1"
    with pytest.raises(ValidationError, match="không tồn tại"):
        load(base)


def test_delta_uci_differs_from_step_rejected(base):
    # step_ref đúng (L1.S1) nhưng UCI của delta là nước của PV #2
    base["deltas"] = dump(analyze_move_delta(chess.Board(START_FEN), chess.Move.from_uci("d2d4"), "L1.S1"))
    with pytest.raises(ValidationError, match="uci 'd2d4'"):
        load(base)


def test_piece_move_uci_edited_rejected(base):
    pm = next(d for d in base["deltas"] if d["event_type"] == "piece_move")
    pm["uci"] = "e2e3"
    with pytest.raises(ValidationError, match="uci"):
        load(base)


@pytest.mark.parametrize("etype,field,value,msg", [
    ("piece_move", "san", "e3", "san"),
    ("piece_move", "color", "black", "color"),
    ("piece_move", "piece", "knight", "piece"),
    ("capture", "from_square", "a1", "ô/màu"),
    ("capture", "square", "e7", "ô/màu"),
    ("capture", "capturing_color", "black", "ô/màu"),
    ("capture", "captured_piece", "rook", "quân bị bắt"),
])
def test_delta_fields_must_match_step(mate, etype, field, value, msg):
    d = next(d for d in mate["deltas"] if d["event_type"] == etype)
    assert d[field] != value
    d[field] = value
    with pytest.raises(ValidationError, match=msg):
        load(mate)


def test_best_line_with_rank_other_than_1(base):
    """best_line_id = L2: delta phải thuộc L2.S1, không hardcode L1.S1."""
    base["best_line_id"] = "L2"
    with pytest.raises(ValidationError, match="không phải nước đầu tiên"):
        load(base)  # delta vẫn ở L1.S1 -> sai
    base["deltas"] = dump(analyze_move_delta(chess.Board(START_FEN), chess.Move.from_uci("d2d4"), "L2.S1"))
    pkg = load(base)
    assert pkg.best_move.uci == "d2d4" and {d.step_ref for d in pkg.deltas} == {"L2.S1"}


def test_all_delta_types_still_valid_for_special_moves():
    """Siết validator không làm hỏng castling/promotion/en passant/capture-promotion."""
    cases = [
        ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "e1g1"),
        ("r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1", "e8c8"),
        ("8/P6k/8/8/8/8/8/K7 w - - 0 1", "a7a8n"),
        ("1r5k/P7/8/8/8/8/8/K7 w - - 0 1", "a7b8q"),
        ("rnbqkbnr/ppp1p1pp/8/3pPp2/8/8/PPPP1PPP/RNBQKBNR w KQkq f6 0 3", "e5f6"),
    ]
    for fen, uci in cases:
        pkg = build(fen, [info(fen, [uci])])
        assert pkg.deltas, (fen, uci)
        assert EvidencePackage.from_json(pkg.to_json()) == pkg


def test_phase2_package_without_deltas_field_loads(base):
    base.pop("deltas")
    base["schema_version"] = "0.1-proposed"
    old = load(base)
    assert old.deltas == []


def test_v01_with_deltas_rejected(base):
    base["schema_version"] = "0.1-proposed"
    with pytest.raises(ValidationError, match="0.1-proposed không có `deltas`"):
        load(base)


# ---------------- QA-3-002 ----------------

@pytest.mark.parametrize("version", ["0.1-proposed", "0.2-proposed"])
def test_supported_versions_pass(base, version):
    if version == "0.1-proposed":
        base["deltas"] = []
    base["schema_version"] = version
    assert load(base).schema_version == version


@pytest.mark.parametrize("version", [
    "9.9", "0.1", "0.2", "0.1-proposed-unknown", "0.2-proposed ", " 0.2-proposed", "0.2-PROPOSED",
    "", None, 0.2, 2, True, ["0.2-proposed"], {"v": "0.2-proposed"},
])
def test_unsupported_versions_rejected(base, version):
    base["schema_version"] = version
    with pytest.raises(ValidationError, match="schema_version không được hỗ trợ"):
        load(base)


def test_error_message_lists_supported_versions(base):
    base["schema_version"] = "9.9"
    with pytest.raises(ValidationError) as ei:
        load(base)
    msg = str(ei.value)
    assert "'9.9'" in msg and "0.1-proposed" in msg and "0.2-proposed" in msg


def test_unsupported_version_rejected_via_json():
    pkg = build(START_FEN, [info(START_FEN, ["e2e4"])])
    bad = pkg.to_json().replace('"0.2-proposed"', '"9.9"')
    with pytest.raises(ValidationError, match="schema_version"):
        EvidencePackage.from_json(bad)


def test_new_package_defaults_to_v02_and_keeps_deltas():
    pkg = build(MATE_IN_1_FEN, [info(MATE_IN_1_FEN, ["h5f7"])])
    assert pkg.schema_version == SCHEMA_VERSION == "0.2-proposed"
    assert SUPPORTED_SCHEMA_VERSIONS == ("0.1-proposed", "0.2-proposed")
    again = EvidencePackage.from_json(pkg.to_json())
    assert again == pkg and len(again.deltas) == len(pkg.deltas) > 0


def test_old_version_not_upgraded_on_roundtrip(base):
    base.pop("deltas")
    base["schema_version"] = "0.1-proposed"
    old = load(base)
    assert old.schema_version == "0.1-proposed"
    out = json.loads(old.to_json())
    assert out["schema_version"] == "0.1-proposed"
    assert EvidencePackage.from_json(old.to_json()) == old


def test_validation_does_not_mutate_or_drop_delta_data(base):
    snapshot = copy.deepcopy(base)
    pkg = load(base)
    assert base == snapshot  # input không bị sửa
    assert json.loads(pkg.to_json())["deltas"] == snapshot["deltas"]
