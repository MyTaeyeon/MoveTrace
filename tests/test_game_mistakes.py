"""Phát hiện lỗi của người chơi (movetrace.game.mistakes) — engine giả, không cần Stockfish/Qt.

Mỗi thế cờ: ``table[fen4] = (pv, điểm theo góc nhìn bên đi)`` cho ScriptedEngine; PV được Evidence Builder kiểm hợp lệ.
"""
from __future__ import annotations

import dataclasses

import chess
import pytest

from movetrace.game import mistakes as M
from movetrace.game.mistakes import (DETECTED, KINDS, NOT_APPLICABLE, NOT_DETECTED, UNDETERMINED, MistakeThresholds,
                                     detect_mistakes, material_along_pv, piece_exposure)
from movetrace.game.report import mistakes_text, review_text, summary_text
from movetrace.game.review import review_move
from movetrace.game.session import GameSession

from .game_fakes import ScriptedPipeline, fen4, play, recognition

W, B = chess.WHITE, chess.BLACK


def run(seq, move_san, before_entry, after_entry=None, thresholds=MistakeThresholds(), fen=chess.STARTING_FEN):
    """Trả (review đã gắn mistakes, dict kind->finding)."""
    board = play(*seq, fen=fen)
    fb = board.fen()
    mv = board.parse_san(move_san)
    player = board.turn
    board.push(mv)
    table = {fen4(fb): before_entry}
    if after_entry is not None:
        table[fen4(board.fen())] = after_entry
    pipe = ScriptedPipeline(table)
    before = pipe.analyze(fb)
    after = None if board.is_game_over() else pipe.analyze(board.fen())
    r = review_move(player, fb, mv.uci(), before, after)
    found = detect_mistakes(r, before, after, thresholds)
    assert tuple(f.kind for f in found) == KINDS
    return dataclasses.replace(r, mistakes=found), {f.kind: f for f in found}


def detected(found):
    return {k for k, f in found.items() if f.status == DETECTED}


def all_facts_have_source(found):
    for f in found.values():
        for fact in f.facts:
            assert fact.source in ("engine", "rules")


# ------------------------------------------------------------------------------- khối dùng chung (luật cờ)
def test_piece_exposure_counts_attackers_and_defenders():
    b = play("e4", "e5", "Nf3", "Nc6", "Nxe5")
    e = piece_exposure(b, chess.E5)
    assert e["piece"] == "knight" and e["attackers"] == ["c6"] and e["defenders"] == [] and e["threatened"]
    b2 = play("e4", "d5")
    e2 = piece_exposure(b2, chess.D5)  # tốt d5 bị tốt e4 tấn công, được hậu d8 bảo vệ, kẻ tấn công không rẻ hơn
    assert e2["attackers"] == ["e4"] and e2["defenders"] == ["d8"] and not e2["threatened"]


def test_material_along_pv_settles_after_quiet_plies_and_reports_horizon():
    b = play("e4", "e5", "Nf3", "Nc6", "Nxe5")
    pipe = ScriptedPipeline({fen4(b.fen()): (["c6e5", "d2d4", "e5c6", "d4d5"], 250)})
    pkg = pipe.analyze(b.fen())
    tr = material_along_pv(b.fen(), pkg.best_line.steps, W, 2, 4)
    assert (tr.start, tr.settle_ply, tr.settle, tr.delta) == (1, 1, -2, -3)
    assert tr.captures[0]["captured_piece"] == "knight" and tr.captures[0]["captured_square"] == "e5"
    pipe2 = ScriptedPipeline({fen4(b.fen()): (["c6e5", "d2d4"], 250)})  # PV dừng trước khi đủ 2 nửa nước yên tĩnh
    tr2 = material_along_pv(b.fen(), pipe2.analyze(b.fen()).best_line.steps, W, 2, 4)
    assert tr2.settle is None and tr2.delta is None


# ------------------------------------------------------------------------------- treo quân
HANG_SEQ = ["e4", "e5", "Nf3", "Nc6"]


def test_hanging_piece_moved_into_attack():
    r, f = run(HANG_SEQ, "Nxe5", (["f1b5"], 30), (["c6e5", "d2d4", "e5c6", "d4d5"], 250))
    h = f["hanging_piece"]
    assert h.status == DETECTED and h.level == "moved_into_attack" and h.squares == ("e5",)
    assert h.fact("rules.exposure_after").data["defenders"] == []
    assert h.fact("rules.material_along_after_pv").data["delta"] == -3
    assert f["undefended_piece"].status == NOT_APPLICABLE  # cùng quân: gộp vào treo quân, không báo hai lần
    assert f["material_loss"].status == NOT_APPLICABLE
    assert detected(f) == {"hanging_piece"}
    all_facts_have_source(f)
    text = "\n".join(review_text(r))
    assert "⚠ Treo quân: Mã e5 bị Mã c6 tấn công, 0 quân bảo vệ (bạn vừa đi quân này tới ô bị tấn công)" in text
    assert "Nxe5 d4 Nc6" in text and "mất 3 điểm vật chất" in text and "chênh lệch 280 cp" in text


def test_hanging_piece_exposed_by_move():
    # Đen: Mã e5 được tốt d6 bảo vệ, bị Tượng b2 tấn công; Đen đẩy d6-d5 -> mất bảo vệ
    fen = "4k3/8/3p4/4n3/8/8/1B6/4K3 b - - 0 1"
    r, f = run([], "d5", (["e8e7"], 0), (["b2e5", "e8d7", "e1d2", "d7c6"], 300), fen=fen)
    h = f["hanging_piece"]
    assert h.status == DETECTED and h.level == "exposed_by_move" and h.squares == ("e5",)
    assert h.fact("rules.exposure_before").data["threatened"] is False
    assert "trước nước của bạn quân này không bị đe dọa theo luật cờ" in "\n".join(review_text(r))


def test_hanging_piece_not_rescued_black_player():
    # Đen: Hậu g5 đã bị Mã f3 tấn công từ trước; Đen đi a6 (không cứu)
    r, f = run(["e4", "e5", "Nf3", "Qg5", "d3"], "a6", (["g5f6"], -30), (["f3g5", "g8f6", "d3d4", "f8e7"], 850))
    h = f["hanging_piece"]
    assert h.status == DETECTED and h.level == "not_rescued" and h.squares == ("g5",)
    assert r.eval_after.value == -850  # góc nhìn người chơi (Đen)
    assert "quân này đã bị đe dọa từ trước nước của bạn" in "\n".join(review_text(r))


def test_sacrifice_engine_approves_is_not_a_mistake():
    # cùng nước Nxe5 nhưng engine đánh giá vẫn tốt (chênh lệch < 50 cp) -> không phải lỗi
    r, f = run(HANG_SEQ, "Nxe5", (["f1b5"], 30), (["c6e5", "d2d4", "e5c6", "d4d5"], -10))
    assert detected(f) == set()
    assert f["hanging_piece"].status == NOT_DETECTED and "Không có giá" in f["hanging_piece"].notes[0]
    assert f["undefended_piece"].status == NOT_DETECTED  # engine có bắt nhưng không có giá
    assert "Không phát hiện lỗi nào trong các loại đã kiểm." in "\n".join(review_text(r))


def test_equal_trade_is_not_hanging():
    # Trắng dxe5; PV của đối thủ đổi quân ngang giá (Nxe5 Nxe5 dxe5 Qxd8+ Kxd8): không mất >= 2 điểm
    r, f = run(["e4", "e5", "Nf3", "d6", "d4", "Nc6"], "dxe5",
               (["f1b5"], 30), (["c6e5", "f3e5", "d6e5", "d1d8", "e8d8", "b1c3", "c8e6"], 100))
    assert f["hanging_piece"].status == NOT_DETECTED
    assert "không mất" in f["hanging_piece"].notes[0]


def test_horizon_is_undetermined():
    r, f = run(HANG_SEQ, "Nxe5", (["f1b5"], 30), (["c6e5", "d2d4"], 250))
    assert f["hanging_piece"].status == UNDETERMINED and f["material_loss"].status == UNDETERMINED
    assert "? Chưa xác định — Treo quân" in "\n".join(review_text(r))


FORK_FEN = "4k3/8/8/8/3n4/P7/8/R3K3 w - - 0 1"  # Mã d4 (Đen) có Nc2+ bắt đôi Vua e1 + Xe a1


def test_material_loss_when_first_move_is_not_a_capture():
    # Trắng đi a4??; PV đối thủ: Nc2+ (chiếu, không bắt) Kd2 Nxa1 ... -> mất xe, nhưng nước đầu không bắt quân:
    # gọi là "mất vật chất", KHÔNG gọi là treo quân, KHÔNG gán tên đòn (fork) — thuộc Tactical Detector.
    r, f = run([], "a4", (["e1d2"], 200), (["d4c2", "e1d2", "c2a1", "d2c3", "e8e7"], 200), fen=FORK_FEN)
    assert f["material_loss"].status == DETECTED and f["hanging_piece"].status == NOT_DETECTED
    m = f["material_loss"].fact("rules.material_along_after_pv").data
    assert (m["settle_ply"], m["delta"]) == (3, -5)
    text = "\n".join(review_text(r))
    assert "⚠ Mất vật chất: biến của engine Nc2+ Kd2 Nxa1 Kc3 Ke7 — bạn mất 5 điểm vật chất sau 3 nửa nước" in text
    assert "fork" not in text.lower() and "bắt đôi" not in text.lower()


def test_short_quiet_pv_is_undetermined_not_guessed():
    r, f = run([], "a4", (["e1d2"], 200), (["d4c2"], 200), fen=FORK_FEN)
    assert f["material_loss"].status == UNDETERMINED and f["hanging_piece"].status == UNDETERMINED


def test_capture_outside_window_is_not_counted():
    r, f = run([], "a4", (["e1d2"], 200), (["d4c2", "e1d2", "c2a1", "d2c3", "e8e7"], 200), fen=FORK_FEN,
               thresholds=MistakeThresholds(capture_window_plies=2))
    assert f["material_loss"].status == NOT_DETECTED


# ------------------------------------------------------------------------------- bỏ lỡ bắt quân
QG5 = ["e4", "e5", "Nf3", "Qg5"]


def test_missed_capture_detected():
    r, f = run(QG5, "d4", (["f3g5", "b8c6", "d2d3", "d7d6"], 900), (["g5f6", "b1c3", "b8c6", "c1e3"], -50))
    m = f["missed_capture"]
    assert m.status == DETECTED and m.squares == ("g5",) and m.level is None
    assert m.fact("rules.material_along_before_pv").data["delta"] == 9
    assert m.fact("rules.exposure_before").data["attackers"] == ["f3"]
    assert detected(f) == {"missed_capture"}
    text = "\n".join(review_text(r))
    assert "⚠ Bỏ lỡ bắt quân: engine đề xuất Nxg5 bắt Hậu g5" in text and "+9 điểm vật chất" in text


def test_missed_capture_player_took_something_else():
    # Hậu đen g5 và tốt e5 đều bị bắt được; người chơi bắt tốt e5
    r, f = run(QG5, "Nxe5", (["f3g5", "b8c6", "d2d3", "d7d6"], 900), (["g5e5", "d2d4", "e5e4", "f1e2"], 100))
    m = f["missed_capture"]
    assert m.status == DETECTED and m.level == "other_capture"
    assert "Bạn đã bắt Tốt e5 thay vào đó." in "\n".join(review_text(r))


def test_best_not_capture_means_no_missed_capture():
    r, f = run(["e4", "e5"], "a3", (["g1f3"], 40), (["b8c6"], 30))
    assert f["missed_capture"].status == NOT_DETECTED and "MultiPV chưa bật" in f["missed_capture"].notes[0]


def test_capture_worth_little_is_not_missed_capture():
    # nước tốt nhất bắt tốt nhưng chỉ được 1 điểm -> dưới ngưỡng vật chất 2
    r, f = run(["e4", "d5"], "Nf3", (["e4d5", "d8d5", "b1c3", "d5a5"], 60), (["d5e4", "f3g5", "g8f6", "b1c3"], 30))
    assert f["missed_capture"].status == NOT_DETECTED


# ------------------------------------------------------------------------------- bỏ lỡ chiếu hết
MATE_SEQ = ["e4", "e5", "Bc4", "Nc6", "Qh5", "Nf6"]


def test_missed_mate_detected_with_rules_check():
    r, f = run(MATE_SEQ, "d3", (["h5f7"], ("mate", 1)), (["f6h5", "g1f3", "f8c5", "b1c3"], 800))
    m = f["missed_mate"]
    assert m.status == DETECTED and m.notes == ()  # PV kết thúc bằng chiếu hết (python-chess xác nhận)
    assert m.fact("engine.before").data["pv_ends_in_checkmate"] is True
    assert {"missed_mate", "hanging_piece"} <= detected(f)  # một nước có thể nhiều lỗi
    text = "\n".join(review_text(r))
    assert text.index("Bỏ lỡ chiếu hết") < text.index("Treo quân")
    assert "engine thấy Qxf7# dẫn tới chiếu hết sau 1 nước" in text


def test_still_mating_slower_is_not_missed_mate():
    r, f = run(MATE_SEQ, "d3", (["h5f7"], ("mate", 1)), (["a7a6", "h5f7"], ("mate", -1)))
    assert f["missed_mate"].status == NOT_DETECTED and "Vẫn chiếu hết được" in f["missed_mate"].notes[0]
    assert detected(f) == set()


def test_long_mate_is_undetermined():
    r, f = run(MATE_SEQ, "d3", (["h5f7"], ("mate", 7)), (["f6h5", "g1f3", "f8c5", "b1c3"], 800))
    assert f["missed_mate"].status == UNDETERMINED and "[giới hạn Mặc định Dev" in f["missed_mate"].notes[0]
    r2, f2 = run(MATE_SEQ, "d3", (["h5f7"], ("mate", 7)), (["f6h5", "g1f3", "f8c5", "b1c3"], 800),
                 thresholds=MistakeThresholds(max_mate_moves=7))
    assert f2["missed_mate"].status == DETECTED


def test_no_mate_available_is_not_applicable():
    r, f = run(["e4", "e5"], "a3", (["g1f3"], 40), (["b8c6"], 30))
    assert f["missed_mate"].status == NOT_APPLICABLE


def test_stalemating_instead_of_mating_is_missed_mate():
    fen = "7k/5Q2/6K1/8/8/8/8/8 w - - 0 1"  # Qg7# chiếu hết; chọn một nước gây hòa pat
    b = chess.Board(fen)
    stalemate = next(m for m in b.legal_moves if (b.push(m), b.is_stalemate(), b.pop())[1])
    r, f = run([], b.san(stalemate), (["f7g7"], ("mate", 1)), fen=fen)
    assert r.terminal == "stalemate"
    assert f["missed_mate"].status == DETECTED and f["missed_mate"].fact("rules.terminal").data["terminal"] == "stalemate"
    assert "hòa pat" in "\n".join(review_text(r))
    assert f["hanging_piece"].status == NOT_APPLICABLE


# ------------------------------------------------------------------------------- vua nguy hiểm
def test_forced_mate_against_detected():
    r, f = run(["f3", "e5"], "g4", (["b1c3"], -70), (["d8h4"], ("mate", 1)))
    k = f["king_danger"]
    assert k.status == DETECTED and k.level == "forced_mate_against" and k.squares == ("e1",) and k.notes == ()
    assert f["hanging_piece"].status == NOT_APPLICABLE
    assert "Để vua nguy hiểm: sau nước của bạn, engine thấy chiếu hết sau 1 nước (đối thủ chiếu hết)" in "\n".join(review_text(r))


def test_already_lost_position_is_not_new_king_danger():
    r, f = run(["e4", "e5"], "a3", (["g1f3"], ("mate", -3)), (["b8c6"], ("mate", 2)))
    assert f["king_danger"].status == NOT_DETECTED
    assert detected(f) == set()
    assert f["hanging_piece"].status == NOT_APPLICABLE and "chiếu hết bắt buộc ngay ở thế trước" in f["hanging_piece"].notes[0]


KA_FEN = "r1bqk2r/pppp1ppp/2n2n2/2b1p3/2B1P3/3P1N2/PPP2PPP/RNBQ1RK1 w kq - 0 6"


def test_king_attack_level_detected():
    # h3 làm mất 1 tốt che vua; PV của engine (giả) có nước chiếu Bxf2+
    r, f = run([], "h3", (["c1g5"], 0), (["c5f2", "f1f2", "f6g4", "h3g4"], 200), fen=KA_FEN)
    k = f["king_danger"]
    assert k.status == DETECTED and k.level == "king_attack" and k.squares == ("g1",)
    worse = k.fact("rules.king_safety").data["worsened"]
    assert {"indicator": "shield_pawns", "before": ["f2", "g2", "h2"], "after": ["f2", "g2"]} in worse
    assert k.fact("engine.after.checks").data["checks"] == [{"ply": 1, "san": "Bxf2+"}]
    assert "quy ước, chờ PO định nghĩa" in "\n".join(review_text(r))
    # tắt mức có điều kiện -> không phát hiện
    _, f2 = run([], "h3", (["c1g5"], 0), (["c5f2", "f1f2", "f6g4", "h3g4"], 200), fen=KA_FEN,
                thresholds=MistakeThresholds(king_attack=False))
    assert f2["king_danger"].status == NOT_DETECTED


def test_check_in_pv_without_worse_king_safety_is_not_king_danger():
    r, f = run([], "a3", (["c1g5"], 0), (["c5f2", "f1f2", "f6g4", "f2f1"], 200), fen=KA_FEN)
    assert f["king_danger"].status == NOT_DETECTED and "không làm chỉ số an toàn vua" in f["king_danger"].notes[0]


def test_check_in_pv_with_small_loss_is_not_king_danger():
    r, f = run([], "h3", (["c1g5"], 0), (["c5f2", "f1f2", "f6g4", "h3g4"], 20), fen=KA_FEN)
    assert f["king_danger"].status == NOT_DETECTED


# ------------------------------------------------------------------------------- quân không được bảo vệ
def test_undefended_piece_left_undefended():
    r, f = run(["e4", "d5"], "Nf3", (["e4d5"], 0), (["d5e4", "f3g5", "g8f6", "b1c3"], 80))
    u = f["undefended_piece"]
    assert u.status == DETECTED and u.level == "left_undefended" and u.squares == ("e4",)
    assert f["hanging_piece"].status == NOT_DETECTED  # chỉ mất 1 điểm: không phải treo quân
    assert "⚠ Bỏ quân không được bảo vệ: Tốt e4 bị Tốt d5 tấn công, không quân nào bảo vệ" in "\n".join(review_text(r))


def test_undefended_piece_created_by_move():
    # Trắng rút Mã c3 (đang bảo vệ e4) -> tốt e4 mất bảo vệ
    seq = ["e4", "d5", "Nc3", "Nf6"]
    r, f = run(seq, "Nb1", (["e4e5"], 0), (["d5e4", "d2d3", "e4d3", "f1d3"], 80))
    u = f["undefended_piece"]
    assert u.status == DETECTED and u.level == "created_by_move"


def test_undefended_but_engine_does_not_take_is_fact_only():
    r, f = run(["e4", "d5"], "Nf3", (["e4d5"], 0), (["g8f6", "e4d5", "f6d5", "d2d4"], 80))
    u = f["undefended_piece"]
    assert u.status == NOT_DETECTED and u.squares == ("e4",)
    text = "\n".join(review_text(r))
    assert "Dữ kiện (không kết luận là lỗi): Tốt e4 bị Tốt d5 tấn công, không được bảo vệ" in text


# ------------------------------------------------------------------------------- không lỗi / không áp dụng
def test_good_move_no_mistakes():
    r, f = run(["e4", "e5"], "Nc3", (["g1f3"], 40), (["g8f6", "g1f3", "b8c6", "f1b5"], -20))
    assert detected(f) == set()
    lines = mistakes_text(r)
    assert lines[1] == "Không phát hiện lỗi nào trong các loại đã kiểm."
    assert not any(line.startswith("⚠") for line in lines)


def test_best_move_played_skips_section():
    r, f = run(["e4", "e5"], "Nf3", (["g1f3"], 40), (["b8c6"], -30))
    assert all(x.status == NOT_DETECTED for x in f.values())
    assert mistakes_text(r) == []


def test_player_mates_other_than_best():
    fen = "7k/5Q2/6K1/8/8/8/8/8 w - - 0 1"
    r, f = run([], "Qg7#", (["f7f8"], ("mate", 1)), fen=fen)
    assert r.terminal == "checkmate" and detected(f) == set()


def test_mismatched_packages_rejected():
    b = play("e4", "e5")
    pipe = ScriptedPipeline()
    before = pipe.analyze(b.fen())
    other = pipe.analyze(chess.STARTING_FEN)
    r = review_move(W, b.fen(), "g1f3", before, pipe.analyze(play("e4", "e5", "Nf3").fen()))
    with pytest.raises(ValueError):
        detect_mistakes(r, other, None)


def test_threshold_validation():
    with pytest.raises(ValueError):
        MistakeThresholds(loss_cp=0)
    with pytest.raises(ValueError):
        MistakeThresholds(material_points=0)


def test_loss_threshold_configurable():
    entry_b, entry_a = (["e4d5"], 0), (["d5e4", "f3g5", "g8f6", "b1c3"], 80)
    _, f = run(["e4", "d5"], "Nf3", entry_b, entry_a, thresholds=MistakeThresholds(loss_cp=100))
    assert f["undefended_piece"].status == NOT_DETECTED


# ------------------------------------------------------------------------------- tích hợp GameSession
def _session(table, **kw):
    pipe = ScriptedPipeline(table)
    queue = []
    s = GameSession(lambda img: queue.pop(0), pipe.analyze, None, **kw)
    s.start(W)
    return s, queue


def test_session_attaches_mistakes_and_summary_shows_them():
    seq = HANG_SEQ
    before = play(*seq)
    after = play(*seq, "Nxe5")
    s, q = _session({fen4(before.fen()): (["f1b5"], 30),
                     fen4(after.fen()): (["c6e5", "d2d4", "e5c6", "d4d5"], 250)})
    q.append(recognition(before.board_fen()))
    s.process_capture(b"")
    q.append(recognition(play(*seq, "Nxe5", "Nxe5").board_fen()))
    rep = s.process_capture(b"")
    assert rep.review is not None and rep.review.mistakes_error is None
    assert {f.kind for f in rep.review.mistakes if f.status == DETECTED} == {"hanging_piece"}
    assert "⚠ Treo quân: Mã e5" in summary_text(rep)


def test_session_can_disable_mistakes():
    seq = HANG_SEQ
    s, q = _session({}, mistakes=None)
    q.append(recognition(play(*seq).board_fen()))
    s.process_capture(b"")
    q.append(recognition(play(*seq, "Nxe5", "Nxe5").board_fen()))
    rep = s.process_capture(b"")
    assert rep.review.mistakes == () and "Kiểm tra lỗi" not in summary_text(rep)


def test_detection_failure_keeps_review(monkeypatch):
    import movetrace.game.session as sess

    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(sess, "detect_mistakes", boom)
    s, q = _session({})
    q.append(recognition(play("e4", "e5").board_fen()))
    s.process_capture(b"")
    q.append(recognition(play("e4", "e5", "a3", "a6").board_fen()))
    rep = s.process_capture(b"")
    assert rep.review is not None and rep.review.mistakes == ()
    assert rep.review.mistakes_error and "Kiểm tra lỗi: Không kiểm được lỗi" in summary_text(rep)


def test_module_does_not_import_engine_or_qt():
    import sys
    src = open(M.__file__, encoding="utf-8").read()
    assert "PySide6" not in src and "chess.engine" not in src and "StockfishAdapter" not in src
    assert "movetrace.game.mistakes" in sys.modules
