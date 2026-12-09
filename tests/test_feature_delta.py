"""Phase 4: Feature Delta, FeatureReport (tự kiểm), tích hợp pipeline (engine giả) và tương thích Phase 3."""

import json

import chess
import chess.engine
import pytest
from pydantic import ValidationError

from movetrace import cli
from movetrace.app import analyze, analyze_with_features, format_text
from movetrace.engine import EngineConfig, StockfishAdapter
from movetrace.feature_schema import FeatureReport, MoveTraceOutput
from movetrace.features import FEATURE_DEFINITIONS, FeatureAnalysisError, build_feature_report, compute_deltas, compute_snapshot
from movetrace.schema import EvidencePackage

from .conftest import FakeEngine, MATE_IN_1_FEN, START_FEN, info


def rep(fen, uci):
    return build_feature_report(fen, uci, "L1.S1")


def by_id(r):
    return {d.id: d for d in r.deltas}


# --- Delta tính từ hai snapshot -------------------------------------------------------------------
def test_delta_computed_from_two_snapshots_only():
    r = rep(START_FEN, "e2e4")
    assert r.deltas == compute_deltas(r.before, r.after)
    d = by_id(r)["FD.white.mobility.legal_moves"]
    assert (d.before, d.after, d.change) == (20, 30, 10)
    assert (d.before_ref, d.after_ref) == ("FS.before.white.mobility.legal_moves", "FS.after.white.mobility.legal_moves")
    assert (d.basis_before, d.basis_after) == ("side_to_move", "hypothetical_turn_flipped")
    assert d.source == "rules" and d.confidence == "exact"


def test_unchanged_features_have_no_delta():
    ids = by_id(rep(START_FEN, "e2e4"))
    assert not any(i.startswith("FD.white.material") or i.startswith("FD.black.material") for i in ids)
    assert "FD.black.mobility.legal_moves" not in ids  # 20 giả định -> 20 thật: giá trị không đổi
    assert "FD.black.attack_map.attacker_counts" not in ids
    assert "FD.white.king_safety.king_square" not in ids and "FD.white.pawn_structure.isolated_pawns" not in ids


def test_delta_ids_unique_stable_and_ordered_by_definition_registry():
    r = rep(START_FEN, "e2e4")
    ids = [d.id for d in r.deltas]
    assert len(ids) == len(set(ids))
    assert all(d.feature in FEATURE_DEFINITIONS and d.kind == FEATURE_DEFINITIONS[d.feature][0] for d in r.deltas)
    order = list(FEATURE_DEFINITIONS)
    assert [order.index(d.feature) for d in r.deltas] == sorted(order.index(d.feature) for d in r.deltas)
    assert ids == [d.id for d in rep(START_FEN, "e2e4").deltas]


def test_mapping_delta_lists_added_removed_and_changed_keys_with_before_after():
    d = by_id(rep(START_FEN, "e2e4"))["FD.white.piece_activity.pieces"]
    keys = {c.key: c for c in d.changes}
    assert keys["e2"].after is None and keys["e2"].before["piece"] == "pawn"  # rời ô
    assert keys["e4"].before is None and keys["e4"].after["piece"] == "pawn"  # đến ô
    assert d.count_before == d.count_after == 16
    a = by_id(rep(START_FEN, "e2e4"))["FD.white.attack_map.attacker_counts"]
    assert a.changes and all(c.before != c.after for c in a.changes)
    assert any(c.before is None for c in a.changes)  # ô mới bị tấn công (d5, f5 do tốt e4)
    assert all(c.change == c.after - c.before for c in a.changes if c.before is not None and c.after is not None)


def test_set_delta_added_removed_counts():
    d = by_id(rep("4k3/8/8/8/2PP4/4P3/P7/4K3 w - - 0 1", "e3e4"))["FD.white.pawn_structure.supported_pawns"]
    assert d.before == ["d4"] and d.after == [] and d.removed == ["d4"] and d.added == []
    assert (d.count_before, d.count_after) == (1, 0)


# --- Nước đặc biệt -------------------------------------------------------------------------------
def test_capture_updates_victim_material_only():
    r = rep(MATE_IN_1_FEN, "h5f7")  # Qxf7#
    ids = by_id(r)
    assert ids["FD.black.material.count.pawn"].change == -1 and ids["FD.black.material.value"].change == -1
    assert not any(i.startswith("FD.white.material") for i in ids)
    k = ids["FD.black.king_safety.in_check"]
    assert (k.before, k.after) == (False, True) and r.after.position_status.is_checkmate
    assert r.after.black.mobility.legal_moves == 0 and r.after.black.mobility.basis == "side_to_move"


def test_promotion_changes_counts_and_pawn_structure():
    r = rep("8/P7/8/8/8/8/k6K/8 w - - 0 1", "a7a8q")
    ids = by_id(r)
    assert (ids["FD.white.material.count.pawn"].before, ids["FD.white.material.count.pawn"].after) == (1, 0)
    assert (ids["FD.white.material.count.queen"].before, ids["FD.white.material.count.queen"].after) == (0, 1)
    assert ids["FD.white.material.value"].change == 8
    assert ids["FD.white.pawn_structure.passed_pawns"].removed == ["a7"]  # không còn là tốt


def test_capture_promotion_both_sides_change():
    r = rep("1r5k/P7/8/8/8/8/8/K7 w - - 0 1", "a7b8q")
    ids = by_id(r)
    assert ids["FD.black.material.count.rook"].change == -1 and ids["FD.white.material.count.queen"].change == 1
    assert ids["FD.white.material.value"].change == 8 and ids["FD.black.material.value"].change == -5


def test_castling_moves_king_and_rook_in_piece_activity():
    r = rep("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "e1g1")
    keys = {c.key: c for c in by_id(r)["FD.white.piece_activity.pieces"].changes}
    assert {"e1", "h1", "g1", "f1"} <= set(keys)
    assert keys["g1"].after["piece"] == "king" and keys["f1"].after["piece"] == "rook"
    assert keys["h1"].after is None and keys["e1"].after is None
    ks = by_id(r)["FD.white.king_safety.king_square"]
    assert (ks.before, ks.after, ks.change) == ("e1", "g1", None)  # chuỗi: không có change số


def test_en_passant_removes_captured_pawn_and_puts_pawn_on_d6():
    r = rep("rnbqkbnr/ppp1pppp/8/3pP3/8/8/PPPP1PPP/RNBQKBNR w KQkq d6 0 3", "e5d6")
    ids = by_id(r)
    assert ids["FD.black.material.count.pawn"].change == -1
    keys = {c.key for c in ids["FD.white.piece_activity.pieces"].changes}
    assert "d6" in keys and "e5" in keys
    assert "d5" in {c.key for c in ids["FD.black.piece_activity.pieces"].changes}  # ô tốt bị bắt


def test_stalemate_after_move_is_distinguishable_from_mate():
    r = rep("7k/8/6K1/8/8/8/8/5Q2 w - - 0 1", "f1f7")
    assert r.after.position_status.is_stalemate and not r.after.position_status.is_check
    d = by_id(r)["FD.black.mobility.legal_moves"]
    assert d.after == 0 and d.basis_after == "side_to_move"
    assert "FD.black.king_safety.in_check" not in by_id(r)  # không đổi: không có delta giả


def test_endgame_king_and_pawn_report_is_valid():
    r = rep("4k3/8/8/8/8/8/4P3/4K3 w - - 0 1", "e2e4")
    assert FeatureReport.model_validate_json(r.model_dump_json()) == r


def test_unavailable_king_shows_in_delta_as_none_not_zero():
    b = chess.Board("4k3/8/8/8/8/8/8/4K3 w - - 0 1")
    before = compute_snapshot(b, "before")
    nb = b.copy(); nb.remove_piece_at(chess.E8)
    after = compute_snapshot(nb, "after")
    ids = {d.id: d for d in compute_deltas(before, after)}
    ks = ids["FD.black.king_safety.king_square"]
    assert (ks.before, ks.after, ks.change) == ("e8", None, None)
    sd = ids["FD.black.king_safety.legal_escape_squares"]
    assert sd.after is None and sd.added is None and sd.removed is None and sd.count_after is None
    assert (ids["FD.black.mobility.legal_moves"].after, ids["FD.black.mobility.legal_moves"].change) == (None, None)


# --- FeatureReport tự kiểm ------------------------------------------------------------------------
def test_report_json_roundtrip():
    r = rep(MATE_IN_1_FEN, "h5f7")
    assert FeatureReport.model_validate_json(r.model_dump_json()) == r
    assert r.step_ref == "L1.S1" and r.move_uci == "h5f7" and r.definitions_version == "features-defs-0.1"


def test_report_rejects_illegal_move_and_bad_fen():
    with pytest.raises(FeatureAnalysisError):
        rep(START_FEN, "e2e5")
    with pytest.raises(FeatureAnalysisError):
        rep("not a fen", "e2e4")


@pytest.mark.parametrize("mutate", ["snapshot_value", "drop_delta", "extra_delta", "delta_value", "move", "version"])
def test_report_rejects_tampering(mutate):
    d = json.loads(rep(MATE_IN_1_FEN, "h5f7").model_dump_json())
    if mutate == "snapshot_value":
        d["after"]["white"]["material"]["value"] += 1
    elif mutate == "drop_delta":
        d["deltas"].pop(0)
    elif mutate == "extra_delta":
        d["deltas"].append({**d["deltas"][0], "id": "FD.white.fake"})
    elif mutate == "delta_value":
        x = next(x for x in d["deltas"] if x["kind"] == "scalar")
        x["after"] = 99
    elif mutate == "move":
        d["move_uci"] = "h5f3"
    elif mutate == "version":
        d["definitions_version"] = "features-defs-9"
    with pytest.raises(ValidationError):
        FeatureReport.model_validate(d)


# --- Pipeline (engine giả) ---------------------------------------------------------------------
def run(fen, infos, cfg=None, features=True):
    cfg = cfg or EngineConfig(depth=10)
    ad = StockfishAdapter(cfg, popen=lambda path, **kw: FakeEngine(infos))
    return (analyze_with_features if features else analyze)(fen, cfg, adapter=ad)


def test_pipeline_features_do_not_change_evidence_package():
    infos = [info(START_FEN, ["e2e4", "e7e5", "g1f3"], depth=10)]
    plain = run(START_FEN, infos, features=False)
    out = run(START_FEN, infos)
    assert out.evidence_package == plain and out.evidence_package.to_json() == plain.to_json()
    assert out.evidence_package.best_move.uci == "e2e4" and out.feature_report.move_uci == "e2e4"
    assert out.evidence_package.schema_version == "0.2-proposed" and plain.deltas  # Phase 3 vẫn nguyên
    assert out.feature_report.before.fen == plain.input.fen and out.feature_report.step_ref == "L1.S1"


def test_pipeline_uses_first_move_of_pv1_only():
    infos = [info(START_FEN, ["d2d4", "d7d5"], multipv=2), info(START_FEN, ["e2e4", "e7e5"], multipv=1)]
    out = run(START_FEN, infos, EngineConfig(multipv=2))
    assert out.feature_report.move_uci == "e2e4"
    assert out.feature_report.after.fen == out.evidence_package.best_line.steps[0].fen_after


def test_output_json_roundtrip_and_link_validation():
    out = run(MATE_IN_1_FEN, [info(MATE_IN_1_FEN, ["h5f7"], score=chess.engine.PovScore(chess.engine.Mate(1), chess.WHITE))])
    assert MoveTraceOutput.from_json(out.to_json()) == out
    d = json.loads(out.to_json())
    d["feature_report"] = json.loads(rep(START_FEN, "e2e4").model_dump_json())  # báo cáo của position khác
    with pytest.raises(ValidationError):
        MoveTraceOutput.model_validate(d)


def test_phase3_package_validators_still_reject_tampered_deltas():
    out = run(MATE_IN_1_FEN, [info(MATE_IN_1_FEN, ["h5f7"])])
    d = json.loads(out.evidence_package.to_json())
    d["deltas"].pop()
    with pytest.raises(ValidationError):
        EvidencePackage.model_validate(d)


# --- CLI ---------------------------------------------------------------------------------------
@pytest.fixture
def fake_analyze(monkeypatch):
    infos = [info(START_FEN, ["e2e4", "e7e5"], depth=10)]
    cfg_holder = {}

    def fake(fen, config=None, adapter=None):
        cfg = config or EngineConfig(depth=10)
        return analyze(fen, cfg, adapter=StockfishAdapter(cfg, popen=lambda path, **kw: FakeEngine(infos)))

    monkeypatch.setattr(cli, "analyze", fake)
    monkeypatch.setattr(cli, "analyze_with_features", lambda fen, config=None: __import__("movetrace.app", fromlist=["x"]).analyze_with_features(
        fen, config, adapter=StockfishAdapter(config, popen=lambda path, **kw: FakeEngine(infos))))
    return fake


def test_cli_default_text_and_json_unchanged(fake_analyze, capsys):
    assert cli.main([START_FEN]) == 0
    text = capsys.readouterr().out.strip()
    assert text == format_text(fake_analyze(START_FEN)) and "Feature" not in text
    assert cli.main([START_FEN, "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["schema_version"] == "0.2-proposed" and "feature_report" not in data and "deltas" in data


def test_cli_features_flag_adds_report(fake_analyze, capsys):
    assert cli.main([START_FEN, "--features"]) == 0
    out = capsys.readouterr().out
    assert out.startswith(format_text(fake_analyze(START_FEN))) and "Feature delta" in out and "KHÔNG phải đánh giá" in out
    assert cli.main([START_FEN, "--features", "--json"]) == 0
    out = MoveTraceOutput.from_json(capsys.readouterr().out)
    assert out.evidence_package.best_move.uci == "e2e4" and out.feature_report.deltas


# --- Fuzz xác định (seed cố định): mọi nước hợp lệ ở nhiều position đều cho report hợp lệ ---------
def test_fuzz_random_games_reports_valid_and_consistent():
    import random

    rnd = random.Random(4)
    checked = 0
    for _ in range(25):
        b = chess.Board()
        for _ply in range(rnd.randint(0, 70)):
            moves = list(b.legal_moves)
            if not moves:
                break
            fen = b.fen()
            m = rnd.choice(moves)
            r = build_feature_report(fen, m.uci(), "L1.S1")
            assert FeatureReport.model_validate_json(r.model_dump_json()) == r
            for side, color in ((r.before.white, chess.WHITE), (r.before.black, chess.BLACK)):
                for sq in chess.SQUARES:
                    assert side.attack_map.attacker_counts.get(chess.square_name(sq), 0) == len(b.attackers(color, sq))
            if b.turn == chess.WHITE:
                assert r.before.white.mobility.legal_moves == b.legal_moves.count()
            b.push(m)
            checked += 1
    assert checked > 300
