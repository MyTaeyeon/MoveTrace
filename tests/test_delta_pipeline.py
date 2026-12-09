"""Tích hợp Delta vào luồng app (engine giả) + tương thích schema Phase 2."""

import json

import chess
import chess.engine
import pytest
from pydantic import ValidationError

from movetrace.app import analyze
from movetrace.engine import EngineConfig, StockfishAdapter
from movetrace.errors import EngineCommunicationError
from movetrace.schema import EvidencePackage

from .conftest import FakeEngine, MATE_IN_1_FEN, START_FEN, info


def run(fen, infos, cfg=None):
    cfg = cfg or EngineConfig(depth=10)
    return analyze(fen, cfg, adapter=StockfishAdapter(cfg, popen=lambda path, **kw: FakeEngine(infos)))


def test_delta_only_for_first_move_of_pv1():
    pv = ["e2e4", "e7e5", "g1f3", "b8c6"]
    pkg = run(START_FEN, [info(START_FEN, pv, depth=10)])
    assert len(pkg.best_line.steps) == 4  # PV vẫn được tái dựng đầy đủ (Phase 2)
    assert pkg.deltas and {d.step_ref for d in pkg.deltas} == {"L1.S1"}
    pm = [d for d in pkg.deltas if d.event_type == "piece_move"]
    assert len(pm) == 1 and pm[0].uci == "e2e4" == pkg.best_move.uci


def test_no_delta_for_other_pvs():
    infos = [info(START_FEN, ["e2e4", "e7e5"], multipv=1), info(START_FEN, ["d2d4", "d7d5"], multipv=2),
             info(START_FEN, ["g1f3"], multipv=3)]
    pkg = run(START_FEN, infos, EngineConfig(multipv=3))
    assert len(pkg.candidates) == 3
    assert all(d.step_ref == "L1.S1" for d in pkg.deltas)


def test_best_move_unchanged_from_phase2_selection():
    # rank 2 đứng trước trong danh sách engine: vẫn chọn PV rank 1
    infos = [info(START_FEN, ["d2d4"], multipv=2), info(START_FEN, ["e2e4"], multipv=1)]
    pkg = run(START_FEN, infos, EngineConfig(multipv=2))
    assert pkg.best_move.uci == "e2e4"
    assert [d.uci for d in pkg.deltas if d.event_type == "piece_move"] == ["e2e4"]


def test_json_roundtrip_with_deltas():
    score = chess.engine.PovScore(chess.engine.Mate(1), chess.WHITE)
    pkg = run(MATE_IN_1_FEN, [info(MATE_IN_1_FEN, ["h5f7"], score=score)])
    types = [d.event_type for d in pkg.deltas]
    assert types == ["piece_move", "capture", "material_change", "state_change", "state_change"]
    again = EvidencePackage.from_json(pkg.to_json())
    assert again == pkg and [type(d) for d in again.deltas] == [type(d) for d in pkg.deltas]
    ids = [r.id for r in pkg.all_records()]
    assert len(ids) == len(set(ids))
    # Phase 2: all_evidence() giữ nguyên (INPUT, L1, L1.S1)
    assert [e.id for e in pkg.all_evidence()] == ["INPUT", "L1", "L1.S1"]


def test_phase2_json_still_loads():
    pkg = run(START_FEN, [info(START_FEN, ["e2e4"])])
    data = json.loads(pkg.to_json())
    data.pop("deltas")
    data["schema_version"] = "0.1-proposed"
    old = EvidencePackage.model_validate(data)
    assert old.deltas == [] and old.best_move.uci == "e2e4"


def test_unknown_step_ref_rejected():
    data = json.loads(run(START_FEN, [info(START_FEN, ["e2e4"])]).to_json())
    data["deltas"][0]["step_ref"] = "L9.S1"
    with pytest.raises(ValidationError, match="step_ref"):
        EvidencePackage.model_validate(data)


def test_duplicate_delta_id_rejected():
    data = json.loads(run(START_FEN, [info(START_FEN, ["e2e4"])]).to_json())
    data["deltas"].append(dict(data["deltas"][0]))
    with pytest.raises(ValidationError, match="trùng"):
        EvidencePackage.model_validate(data)


def test_bad_derived_from_rejected():
    data = json.loads(run(MATE_IN_1_FEN, [info(MATE_IN_1_FEN, ["h5f7"])]).to_json())
    mat = next(d for d in data["deltas"] if d["event_type"] == "material_change")
    mat["derived_from"] = ["L1.S1.nope"]
    with pytest.raises(ValidationError, match="derived_from"):
        EvidencePackage.model_validate(data)


def test_delta_event_must_be_rules_exact():
    data = json.loads(run(START_FEN, [info(START_FEN, ["e2e4"])]).to_json())
    data["deltas"][0]["source"] = "engine"
    with pytest.raises(ValidationError):
        EvidencePackage.model_validate(data)


def test_illegal_pv_move_fails_without_fake_delta():
    with pytest.raises(EngineCommunicationError):
        run(START_FEN, [info(START_FEN, ["e2e5"])])
