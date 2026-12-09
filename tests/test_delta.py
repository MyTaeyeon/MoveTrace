"""Unit test Delta Analyzer: thuần python-chess, không cần Stockfish."""

from collections import Counter

import chess
import pytest

from movetrace.delta import DeltaAnalysisError, analyze_move_delta

from .conftest import MATE_IN_1_FEN, START_FEN

CASTLE_FEN = "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1"
EP_FEN = "rnbqkbnr/ppp1p1pp/8/3pPp2/8/8/PPPP1PPP/RNBQKBNR w KQkq f6 0 3"
AFTER_E4_D5 = "rnbqkbnr/ppp1pppp/8/3p4/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2"
PROMO_FEN = "8/P6k/8/8/8/8/8/K7 w - - 0 1"
PROMO_CAP_FEN = "1r5k/P7/8/8/8/8/8/K7 w - - 0 1"

SID = "L1.S1"


def run(fen, uci):
    board = chess.Board(fen)
    events = analyze_move_delta(board, chess.Move.from_uci(uci), SID)
    return board, {e.id.removeprefix(SID + "."): e for e in events}, events


def states(by_id):
    return {k.removeprefix("state."): (v.before, v.after) for k, v in by_id.items() if k.startswith("state.")}


# ---------- Basic ----------

def test_quiet_pawn_move():
    _, by, ev = run(START_FEN, "e2e4")
    assert set(by) == {"piece_move", "state.side_to_move"}
    m = by["piece_move"]
    assert (m.color, m.piece, m.from_square, m.to_square, m.uci, m.san) == ("white", "pawn", "e2", "e4", "e2e4", "e4")
    assert states(by) == {"side_to_move": ("white", "black")}  # ep không hợp lệ, halfmove 0->0: không có event
    assert not any(e.event_type in ("capture", "material_change") for e in ev)


def test_non_pawn_move_changes_halfmove():
    _, by, _ = run(START_FEN, "g1f3")
    assert by["piece_move"].piece == "knight"
    assert states(by) == {"side_to_move": ("white", "black"), "halfmove_clock": (0, 1)}


def test_normal_capture_and_material():
    _, by, ev = run(AFTER_E4_D5, "e4d5")
    cap = by["capture"]
    assert (cap.capturing_color, cap.capturing_piece, cap.from_square, cap.square) == ("white", "pawn", "e4", "d5")
    assert (cap.captured_color, cap.captured_piece) == ("black", "pawn")
    mat = by["material"]
    assert [(c.color, c.piece, c.before, c.after) for c in mat.changes] == [("black", "pawn", 8, 7)]
    assert mat.total_before == {"white": 16, "black": 16} and mat.total_after == {"white": 16, "black": 15}
    assert mat.derived_from == [cap.id]
    assert sum(e.event_type == "capture" for e in ev) == 1


def test_piece_capture_resets_halfmove():
    _, by, _ = run(MATE_IN_1_FEN, "h5f7")
    assert by["piece_move"].piece == "queen" and by["capture"].captured_piece == "pawn"
    assert states(by) == {"side_to_move": ("white", "black"), "halfmove_clock": (4, 0)}


def test_black_move_increments_fullmove():
    _, by, _ = run("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1", "g8f6")
    assert states(by) == {"side_to_move": ("black", "white"), "halfmove_clock": (0, 1), "fullmove_number": (1, 2)}


# ---------- Special moves ----------

@pytest.mark.parametrize("uci,promo,san", [("a7a8q", "queen", "a8=Q"), ("a7a8n", "knight", "a8=N")])
def test_promotion(uci, promo, san):
    _, by, ev = run(PROMO_FEN, uci)
    p = by["promotion"]
    assert (p.color, p.from_square, p.to_square, p.promoted_to, p.san) == ("white", "a7", "a8", promo, san)
    assert "piece_move" not in by and "capture" not in by  # không bị ghi như nước đi thường
    mat = by["material"]
    assert {(c.piece, c.before, c.after) for c in mat.changes} == {("pawn", 1, 0), (promo, 0, 1)}
    assert mat.total_before == mat.total_after == {"white": 2, "black": 1}  # không tăng tổng số quân
    assert mat.derived_from == [p.id]
    assert "halfmove_clock" not in states(by)  # 0 -> 0 (nước tốt)


def test_promotion_with_capture_has_both_events_once():
    _, by, ev = run(PROMO_CAP_FEN, "a7b8q")
    assert by["promotion"].to_square == "b8"
    cap = by["capture"]
    assert (cap.capturing_piece, cap.captured_piece, cap.square) == ("pawn", "rook", "b8")
    mat = by["material"]
    assert set(mat.derived_from) == {by["promotion"].id, cap.id}
    assert mat.total_before == {"white": 2, "black": 2} and mat.total_after == {"white": 2, "black": 1}
    assert Counter(e.event_type for e in ev)["capture"] == 1


@pytest.mark.parametrize("fen,uci,side,kf,kt,rf,rt,rights", [
    (CASTLE_FEN, "e1g1", "kingside", "e1", "g1", "h1", "f1", ("KQkq", "kq")),
    (CASTLE_FEN, "e1c1", "queenside", "e1", "c1", "a1", "d1", ("KQkq", "kq")),
    ("r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1", "e8g8", "kingside", "e8", "g8", "h8", "f8", ("KQkq", "KQ")),
    ("r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1", "e8c8", "queenside", "e8", "c8", "a8", "d8", ("KQkq", "KQ")),
])
def test_castling(fen, uci, side, kf, kt, rf, rt, rights):
    _, by, ev = run(fen, uci)
    c = by["castling"]
    assert (c.side, c.king_from, c.king_to, c.rook_from, c.rook_to) == (side, kf, kt, rf, rt)
    assert sum(e.event_type == "castling" for e in ev) == 1
    assert "piece_move" not in by and "material" not in by and "capture" not in by
    assert states(by)["castling_rights"] == rights


def test_en_passant():
    board, by, ev = run(EP_FEN, "e5f6")
    ep = by["en_passant"]
    assert (ep.capturing_color, ep.from_square, ep.to_square) == ("white", "e5", "f6")
    assert (ep.captured_color, ep.captured_square, ep.captured_piece) == ("black", "f5", "pawn")
    assert ep.captured_square != ep.to_square
    assert "capture" not in by and sum(e.event_type in ("capture", "en_passant") for e in ev) == 1
    assert by["piece_move"].piece == "pawn"
    assert [(c.color, c.piece, c.before, c.after) for c in by["material"].changes] == [("black", "pawn", 8, 7)]
    assert by["material"].derived_from == [ep.id]
    assert states(by)["en_passant_square"] == ("f6", None)  # ô ep bị xóa


# ---------- State ----------

def test_en_passant_square_set():
    _, by, _ = run("4k3/3p4/8/4P3/8/8/8/4K3 b - - 0 1", "d7d5")
    assert states(by)["en_passant_square"] == (None, "d6")
    assert states(by)["fullmove_number"] == (1, 2)


def test_castling_rights_lost_by_rook_move():
    _, by, _ = run(CASTLE_FEN, "a1a2")
    assert states(by)["castling_rights"] == ("KQkq", "Kkq")


def test_unchanged_fields_have_no_events():
    _, by, _ = run(START_FEN, "e2e4")
    assert not any(k in by for k in ("state.castling_rights", "state.fullmove_number", "state.halfmove_clock", "state.en_passant_square"))


# ---------- Integrity ----------

CASES = [
    (START_FEN, "e2e4"), (START_FEN, "g1f3"), (AFTER_E4_D5, "e4d5"), (MATE_IN_1_FEN, "h5f7"),
    (PROMO_FEN, "a7a8q"), (PROMO_FEN, "a7a8n"), (PROMO_CAP_FEN, "a7b8q"),
    (CASTLE_FEN, "e1g1"), (CASTLE_FEN, "e1c1"), (EP_FEN, "e5f6"), (CASTLE_FEN, "a1a2"),
]


@pytest.mark.parametrize("fen,uci", CASES)
def test_events_match_actual_before_after_positions(fen, uci):
    board, by, events = run(fen, uci)
    after = board.copy(); after.push_uci(uci)
    # id duy nhất, step_ref đúng, source/confidence đúng quy ước
    assert len({e.id for e in events}) == len(events)
    assert all(e.step_ref == SID and e.source == "rules" and e.confidence == "exact" for e in events)
    # đúng một event chuyển động, tối đa một event bắt quân/material
    kinds = Counter(e.event_type for e in events)
    assert kinds["piece_move"] + kinds["promotion"] + kinds["castling"] == 1
    assert kinds["capture"] + kinds["en_passant"] <= 1 and kinds["material_change"] <= 1
    # đối chiếu độc lập bằng piece_map: tổng số quân
    pm_b, pm_a = board.piece_map(), after.piece_map()
    expect_removed = kinds["capture"] + kinds["en_passant"]
    assert len(pm_b) - len(pm_a) == expect_removed
    if "material" in by:
        m = by["material"]
        assert m.total_after["white"] + m.total_after["black"] == len(pm_a)
        for ch in m.changes:
            col = chess.WHITE if ch.color == "white" else chess.BLACK
            pt = chess.PIECE_NAMES.index(ch.piece)
            assert sum(1 for p in pm_b.values() if p.color == col and p.piece_type == pt) == ch.before
            assert sum(1 for p in pm_a.values() if p.color == col and p.piece_type == pt) == ch.after
    else:
        assert Counter((p.color, p.piece_type) for p in pm_b.values()) == Counter((p.color, p.piece_type) for p in pm_a.values())
    # trạng thái: event state khớp FEN trước/sau
    fb, fa = board.fen().split(), after.fen().split()
    for field, idx in (("castling_rights", 2), ("en_passant_square", 3)):
        if field in states(by):
            b, a = states(by)[field]
            assert (b or "-") == fb[idx] and (a or "-") == fa[idx]
        else:
            assert fb[idx] == fa[idx]
    assert (int(fb[4]) != int(fa[4])) == ("halfmove_clock" in states(by))
    assert (int(fb[5]) != int(fa[5])) == ("fullmove_number" in states(by))
    assert "side_to_move" in states(by) and states(by)["side_to_move"] == (("white", "black") if board.turn else ("black", "white"))


def test_board_not_mutated():
    board = chess.Board(EP_FEN)
    before = board.fen()
    analyze_move_delta(board, chess.Move.from_uci("e5f6"), SID)
    assert board.fen() == before


def test_illegal_move_rejected():
    with pytest.raises(DeltaAnalysisError):
        analyze_move_delta(chess.Board(), chess.Move.from_uci("e2e5"), SID)
    with pytest.raises(DeltaAnalysisError):
        analyze_move_delta(chess.Board(), chess.Move.from_uci("e7e5"), SID)  # sai lượt
