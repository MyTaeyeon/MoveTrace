"""Suy ra nước đi giữa hai lần chụp + trạng thái ván (movetrace.game.inference/tracker). Không cần Qt/Stockfish."""
from __future__ import annotations

import time

import chess
import pytest

from movetrace.game.inference import InferenceLimits, infer
from movetrace.game.tracker import GameTracker, InvalidPlacement, assumed_base

from .game_fakes import play

W, B = chess.WHITE, chess.BLACK


def obs(tr, *sans, fen=chess.STARTING_FEN):
    return tr.observe(play(*sans, fen=fen).board_fen())


def sans(records):
    return [r.san for r in records]


# ---------------------------------------------------------------- chuỗi bình thường
def test_normal_sequence_two_plies_each_click():
    tr = GameTracker(W)
    o = obs(tr)
    assert o.kind == "unchanged" and o.added == () and o.player_move is None
    o = obs(tr, "e4", "e5")
    assert o.kind == "moves" and sans(o.added) == ["e4", "e5"]
    assert [r.by_player for r in o.added] == [True, False]
    assert o.player_move.san == "e4" and o.player_move.fen_before == chess.STARTING_FEN
    o = obs(tr, "e4", "e5", "Nf3", "Nc6")
    assert sans(o.added) == ["Nf3", "Nc6"]
    assert o.fen == play("e4", "e5", "Nf3", "Nc6").fen()  # mọi trường FEN đều suy từ lịch sử
    assert o.assumed_fields == () and o.chain_intact
    assert tr.move_list() == ["e4", "e5", "Nf3", "Nc6"]


def test_fen_fields_come_from_history():
    tr = GameTracker(W)
    obs(tr, "e4", "c5")
    o = obs(tr, "e4", "c5", "Nf3", "d6")
    b = chess.Board(o.fen)
    assert b.turn == W and b.halfmove_clock == 0 and b.fullmove_number == 3 and b.castling_rights == chess.BB_CORNERS
    o = obs(tr, "e4", "c5", "Nf3", "d6", "Bb5+", "Nd7")
    assert chess.Board(o.fen).halfmove_clock == 2


def test_black_player_first_click_sees_bot_move_only():
    tr = GameTracker(B)
    o = obs(tr, "d4")
    assert sans(o.added) == ["d4"] and o.added[0].by_player is False and o.player_move is None
    o = obs(tr, "d4", "Nf6", "c4")
    assert sans(o.added) == ["Nf6", "c4"] and o.player_move.san == "Nf6"


def test_one_ply_player_moved_bot_not_yet():
    tr = GameTracker(W)
    o = obs(tr, "e4")
    assert sans(o.added) == ["e4"] and o.player_move.san == "e4"
    assert chess.Board(o.fen).turn == B


# ---------------------------------------------------------------- không đổi / takeback
def test_unchanged_after_moves():
    tr = GameTracker(W)
    obs(tr, "e4", "e5")
    o = obs(tr, "e4", "e5")
    assert o.kind == "unchanged" and o.added == () and o.undone == ()


def test_takeback_of_pawn_moves_is_unambiguous():
    tr = GameTracker(W)
    obs(tr, "e4", "e5")
    obs(tr, "e4", "e5", "d4", "d5")
    o = obs(tr, "e4", "e5")
    assert o.kind == "takeback" and sans(o.undone) == ["d5", "d4"] and o.notes == ()
    assert o.fen == play("e4", "e5").fen() and tr.move_list() == ["e4", "e5"]


def test_takeback_tie_with_reversible_moves_prefers_takeback_with_note():
    tr = GameTracker(W)
    obs(tr, "e4", "e5")
    obs(tr, "e4", "e5", "Nf3", "Nc6")
    o = obs(tr, "e4", "e5")
    assert o.kind == "takeback" and sans(o.undone) == ["Nc6", "Nf3"]
    assert o.notes and "bộ đếm" in o.notes[0]
    assert o.fen == play("e4", "e5").fen()


def test_takeback_tie_with_castling_difference_stays_ambiguous():
    start = "r3k2r/pppppppp/8/8/8/8/PPPPPPPP/R3K2R w KQkq - 0 1"
    tr = GameTracker(W, start_fen=start)
    obs(tr, "Kf1", "Kf8", fen=start)
    o = obs(tr, fen=start)  # lùi 2 nước (còn quyền nhập thành) hay Ke1 Ke8 (mất quyền)?
    assert o.kind == "ambiguous" and not o.chain_intact
    assert set(o.candidates) == {("Ke1", "Ke8"), ("lùi Kf8", "lùi Kf1")}
    assert "side_to_move" in o.assumed_fields and o.player_move is None
    # quyền đã mất TRƯỚC phạm vi takeback mới là dữ kiện; ở đây takeback có thể khôi phục -> quyền vẫn giả định
    assert chess.Board(o.fen).castling_rights == chess.BB_A1 | chess.BB_H1 | chess.BB_A8 | chess.BB_H8
    assert "castling" in o.assumed_fields


def test_takeback_then_new_moves():
    tr = GameTracker(W)
    obs(tr, "e4", "e5")
    obs(tr, "e4", "e5", "d4", "exd4")
    o = obs(tr, "e4", "e5", "Nf3", "Nc6")
    assert o.kind == "takeback_moves" and sans(o.undone) == ["exd4", "d4"] and sans(o.added) == ["Nf3", "Nc6"]
    assert o.player_move.san == "Nf3" and o.chain_intact
    assert o.fen == play("e4", "e5", "Nf3", "Nc6").fen()


# ---------------------------------------------------------------- đứt mạch
def test_chain_break_when_clicks_skipped():
    tr = GameTracker(W)
    obs(tr, "e4", "e5")
    o = obs(tr, "e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5")  # 4 nửa nước > giới hạn 2
    assert o.kind == "chain_break" and o.added == () and o.player_move is None and not o.chain_intact
    b = chess.Board(o.fen)
    assert b.board_fen() == play("e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5").board_fen()
    assert b.turn == W and b.castling_rights == chess.BB_CORNERS and b.ep_square is None
    assert o.assumed_fields == ("side_to_move", "castling", "halfmove_clock", "fullmove_number")
    assert len(tr.segments) == 2 and tr.segment.reason == "chain_break"
    # đoạn mới tiếp tục được: lượt sau bình thường, nước được ghi
    o = obs(tr, "e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5", "O-O", "Nf6")
    assert o.kind == "moves" and sans(o.added) == ["O-O", "Nf6"] and o.player_move.san == "O-O"
    # sau nước đầu tiên của đoạn: ô bắt tốt qua đường suy ra được; trắng đã nhập thành -> quyền trắng mất (dữ kiện)
    assert o.assumed_fields == ("side_to_move", "castling", "halfmove_clock", "fullmove_number")
    assert chess.Board(o.fen).castling_rights == chess.BB_A8 | chess.BB_H8
    o = obs(tr, "e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5", "O-O", "Nf6", "d4", "exd4")
    assert "halfmove_clock" not in o.assumed_fields and "en_passant" not in o.assumed_fields


def test_chain_break_castling_facts_from_before_takeback_range():
    tr = GameTracker(W, limits=InferenceLimits(max_takeback_plies=1))
    seq = ["e4", "e5", "Ke2", "Ke7", "Ke1", "Ke8", "d3", "d6"]
    for i in range(2, len(seq) + 1, 2):
        assert obs(tr, *seq[:i]).kind == "moves"
    o = obs(tr, *seq, "a4", "a5", "b4", "b5")  # đứt mạch; vua đã đi từ trước phạm vi takeback -> mất quyền là dữ kiện
    assert o.kind == "chain_break"
    assert chess.Board(o.fen).castling_rights == 0 and "castling" not in o.assumed_fields


def test_promotion_count_allows_real_promotions():
    from movetrace.game.tracker import promotion_count_problem
    assert promotion_count_problem(chess.Board("4k3/8/8/8/8/8/1PPPPPPP/QQ2K3 w - - 0 1")) is None  # 7 tốt + 2 hậu
    assert promotion_count_problem(chess.Board("4k3/8/8/8/8/8/PPPPPPPP/QQ2K3 w - - 0 1"))


def test_chain_break_flags_en_passant_only_when_geometrically_possible():
    b, assumed = assumed_base(play("e4", "a6", "e5", "d5").board_fen(), W, None)
    assert "en_passant" in assumed and b.ep_square is None
    b, assumed = assumed_base(play("e4", "e5").board_fen(), W, None)
    assert "en_passant" not in assumed


def test_invalid_placement_does_not_change_state():
    tr = GameTracker(W)
    obs(tr, "e4", "e5")
    before = tr.fen
    with pytest.raises(InvalidPlacement):
        tr.observe("8/8/8/8/8/8/8/8")  # không vua
    with pytest.raises(InvalidPlacement):  # Đen bị chiếu trong khi giả định đến lượt Trắng
        tr.observe("4k2R/8/8/8/8/8/8/4K3")
    with pytest.raises(InvalidPlacement, match="phong cấp"):  # 3 xe + đủ 8 tốt: Stockfish 19 từ chối
        tr.observe("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBRKBNR")
    with pytest.raises(ValueError):
        tr.observe("not/a/placement")
    assert tr.fen == before and len(tr.segments) == 1 and tr.observations == 1


# ---------------------------------------------------------------- nước đặc biệt trong khoảng giữa
def test_castling_between_clicks():
    seq = ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5"]
    tr = GameTracker(W)
    for i in range(2, len(seq) + 1, 2):
        obs(tr, *seq[:i])
    o = obs(tr, *seq, "O-O", "Nf6")
    assert sans(o.added) == ["O-O", "Nf6"] and o.player_move.uci == "e1g1"
    assert chess.Board(o.fen).castling_rights == chess.BB_A8 | chess.BB_H8


def test_black_castles_queenside_between_clicks():
    start = "r3kbnr/pppqpppp/2n5/3p1b2/3P1B2/2N5/PPPQPPPP/R3KBNR w KQkq - 6 5"
    tr = GameTracker(B, start_fen=start)
    o = obs(tr, "e3", "O-O-O", fen=start)
    assert sans(o.added) == ["e3", "O-O-O"] and o.player_move.san == "O-O-O"
    assert chess.Board(o.fen).castling_rights == chess.BB_A1 | chess.BB_H1


def test_en_passant_between_clicks():
    seq = ["e4", "a6", "e5", "d5"]
    tr = GameTracker(W)
    obs(tr, *seq[:2])
    o = obs(tr, *seq)
    assert chess.Board(o.fen).ep_square == chess.D6  # suy ra từ nước d7-d5, không phải giả định
    o = obs(tr, *seq, "exd6", "a5")
    assert sans(o.added) == ["exd6", "a5"] and o.player_move.uci == "e5d6"
    assert chess.Board(o.player_move.fen_before).is_en_passant(chess.Move.from_uci("e5d6"))


def test_promotion_between_clicks_including_underpromotion():
    start = "8/1P4k1/8/8/8/8/6K1/8 w - - 0 50"
    for piece in ("b8=Q", "b8=N"):
        tr = GameTracker(W, start_fen=start)
        o = obs(tr, piece, "Kf6", fen=start)
        assert sans(o.added)[0] == piece and o.player_move.uci.startswith("b7b8")


def test_capture_promotion_and_check_between_clicks():
    start = "2r3k1/1P6/8/8/8/8/8/4K3 w - - 0 40"
    tr = GameTracker(W, start_fen=start)
    o = obs(tr, "bxc8=Q+", "Kg7", fen=start)
    assert sans(o.added) == ["bxc8=Q+", "Kg7"]


def test_bot_mates_between_clicks_still_inferred():
    tr = GameTracker(W)
    o = obs(tr, "f3", "e5")
    o = obs(tr, "f3", "e5", "g4", "Qh4#")
    assert sans(o.added) == ["g4", "Qh4#"] and chess.Board(o.fen).is_checkmate()


# ---------------------------------------------------------------- inference trực tiếp
def test_infer_limits_and_validation():
    with pytest.raises(ValueError):
        InferenceLimits(max_forward_plies=5)
    b = play("e4", "e5")
    r = infer(b, play("e4", "e5", "Nf3").board_fen(), InferenceLimits(max_forward_plies=0))
    assert r.kind == "no_match" and r.candidates == ()
    r = infer(b, play("e4", "e5", "Nf3").board_fen())
    assert r.kind == "moves" and r.chosen.moves == (chess.Move.from_uci("g1f3"),)
    assert b.fen() == play("e4", "e5").fen()  # không sửa board đầu vào


def test_infer_prefers_fewest_plies():
    b = play("e4", "e5")
    r = infer(b, play("e4", "e5").board_fen())
    assert r.kind == "unchanged" and r.chosen.cost == 0


def test_infer_is_fast_enough():
    b = play("e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5", "c3", "Nf6")
    t = time.perf_counter()
    r = infer(b, play("e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5", "c3", "Nf6", "d4", "exd4", "a3", "a6").board_fen())
    assert r.kind == "no_match"  # 4 nửa nước: phải duyệt hết không gian tìm kiếm
    assert time.perf_counter() - t < 10.0
