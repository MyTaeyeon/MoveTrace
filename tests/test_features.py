"""Phase 4: Position Feature Analyzer - unit test từng feature trên position thiết kế riêng (không cần Stockfish)."""

import chess
import pytest

from movetrace.features import PIECE_VALUES, compute_snapshot

from .conftest import START_FEN


def snap(fen, role="before"):
    return compute_snapshot(chess.Board(fen), role)


# --- Material ----------------------------------------------------------------------------------
def test_material_start_position_both_sides():
    s = snap(START_FEN)
    for side in (s.white, s.black):
        assert side.material.counts.model_dump() == {"pawn": 8, "knight": 2, "bishop": 2, "rook": 2, "queen": 1}
        assert side.material.value == 8 + 6 + 6 + 10 + 9 == 39


def test_material_value_table_fixed_and_king_excluded():
    assert PIECE_VALUES == {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
    s = snap("4k3/8/8/8/8/8/8/4K3 w - - 0 1")  # chỉ có vua
    assert s.white.material.value == 0 and s.black.material.value == 0
    assert "king" not in s.white.material.counts.model_dump()


def test_material_sides_are_separate_and_promoted_piece_counts_by_current_type():
    s = snap("8/8/8/8/8/8/k7/QQ2K3 w - - 0 1")  # Trắng 2 hậu (không có lịch sử: không biết hậu nào do phong cấp)
    assert s.white.material.counts.queen == 2 and s.white.material.value == 18
    assert s.black.material.value == 0


# --- Mobility ----------------------------------------------------------------------------------
def test_mobility_start_position():
    s = snap(START_FEN)
    assert s.white.mobility.legal_moves == 20 and s.white.mobility.basis == "side_to_move"
    assert s.black.mobility.legal_moves == 20 and s.black.mobility.basis == "hypothetical_turn_flipped"


def test_mobility_is_legal_not_pseudo_legal_with_pin():
    # Be2 bị Re8 ghim vào Ke1: pseudo-legal có nước của tượng, legal thì không
    fen = "4r1k1/8/8/8/8/8/4B3/4K3 w - - 0 1"
    b = chess.Board(fen)
    s = compute_snapshot(b, "before")
    assert s.white.mobility.legal_moves == len(list(b.legal_moves))
    assert s.white.mobility.legal_moves < len(list(b.pseudo_legal_moves))
    assert all(m.from_square != chess.E2 for m in b.legal_moves)


def test_mobility_in_check_only_evasions():
    s = snap("4k3/8/8/8/8/8/4r3/4K3 w - - 0 1")  # Re2 chiếu: Kxe2, Kd1, Kf1
    assert s.position_status.is_check and not s.position_status.is_checkmate
    assert s.white.mobility.legal_moves == 3


def test_mobility_checkmate_and_stalemate_zero_for_mover():
    mate = snap("rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3")
    assert mate.position_status.is_checkmate and mate.white.mobility.legal_moves == 0
    assert mate.white.king_safety.in_check is True
    stale = snap("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
    assert stale.position_status.is_stalemate and not stale.position_status.is_check
    assert stale.black.mobility.legal_moves == 0 and stale.black.mobility.basis == "side_to_move"
    assert stale.black.king_safety.in_check is False  # stalemate khác chiếu hết


def test_mobility_other_side_hypothetical_ignores_en_passant_of_mover():
    # Trắng có en passant exd6; ô ep không được tính cho Đen (hypothetical). Đen có 8 nước tốt... kiểm tra không lỗi/ổn định
    s = snap("rnbqkbnr/ppp1pppp/8/3pP3/8/8/PPPP1PPP/RNBQKBNR w KQkq d6 0 3")
    b = chess.Board("rnbqkbnr/ppp1pppp/8/3pP3/8/8/PPPP1PPP/RNBQKBNR w KQkq d6 0 3")
    assert s.white.mobility.legal_moves == len(list(b.legal_moves))  # gồm exd6
    assert any(b.is_en_passant(m) for m in b.legal_moves)
    flipped = b.copy(); flipped.turn = chess.BLACK; flipped.ep_square = None
    assert s.black.mobility.legal_moves == len(list(flipped.legal_moves))


# --- Attack map --------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "fen",
    [START_FEN, "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4",
     "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "4r1k1/8/8/8/8/3P4/4B3/4K3 w - - 0 1",
     "rnbqkbnr/ppp1pppp/8/3pP3/8/8/PPPP1PPP/RNBQKBNR w KQkq d6 0 3"],
)
def test_attack_map_matches_python_chess_attackers_semantics(fen):
    b = chess.Board(fen)
    s = compute_snapshot(b, "before")
    for color, side in ((chess.WHITE, s.white), (chess.BLACK, s.black)):
        for sq in chess.SQUARES:
            n = len(b.attackers(color, sq))
            assert side.attack_map.attacker_counts.get(chess.square_name(sq), 0) == n
        assert side.attack_map.count == len(side.attack_map.squares) == len(side.attack_map.attacker_counts)


def test_attack_map_start_position_counts():
    s = snap(START_FEN)
    assert s.white.attack_map.count == 22  # hàng 2 và 3 đầy đủ + b1 c1 d1 e1 f1 g1
    assert "a1" not in s.white.attack_map.squares and "h1" not in s.white.attack_map.squares
    assert s.white.attack_map.squares == sorted(s.white.attack_map.squares, key=chess.parse_square)


def test_attack_map_multiple_attackers_counted_per_piece():
    s = snap("4k3/8/8/8/8/5N2/1B6/4K3 w - - 0 1")  # e5 bị Nf3 và Bb2 cùng tấn công
    assert s.white.attack_map.attacker_counts["e5"] == 2


def test_attack_map_no_xray_and_pawn_attacks_diagonally_only():
    s = snap("4k3/8/8/8/8/8/R7/R3K3 w - - 0 1")  # Ra1 bị Ra2 chắn: a3 chỉ 1 quân tấn công
    assert s.white.attack_map.attacker_counts["a3"] == 1
    p = snap("4k3/8/8/8/8/8/4P3/4K3 w - - 0 1")
    assert "e3" not in p.white.attack_map.squares and {"d3", "f3"} <= set(p.white.attack_map.squares)


def test_attack_map_includes_own_and_enemy_occupied_squares_and_ignores_pins():
    s = snap("4r1k1/8/8/8/8/3P4/4B3/4K3 w - - 0 1")
    assert "e2" in s.white.attack_map.squares  # e2 có tượng trắng (vua tấn công): ô có quân cùng màu vẫn là ô bị tấn công (xem Defense map)
    assert "d3" in s.white.attack_map.squares  # Be2 bị ghim vẫn "tấn công" d3 (pseudo-attack)
    assert "e2" in s.black.attack_map.squares and "e1" not in s.black.attack_map.squares  # Re8 tấn công ô có quân đối phương (e2) nhưng bị chặn, không x-ray tới e1


# --- Defense map -------------------------------------------------------------------------------
def test_defense_map_start_position():
    s = snap(START_FEN)
    dm = s.white.defense_map.defender_counts
    assert dm["d2"] == 4 and dm["e2"] == 4  # Q+B+K+N / Q+B+K+N
    assert "a1" not in dm and "h1" not in dm  # xe góc không được quân nào bảo vệ
    assert not any(sq[1] in "345678" for sq in dm)  # chỉ hàng 1-2 có quân trắng
    assert s.white.defense_map.count == len(dm) == len(s.white.defense_map.defended_squares)


def test_defense_map_only_friendly_occupied_squares_differs_from_attack_map():
    s = snap(START_FEN)
    d, a = set(s.white.defense_map.defended_squares), set(s.white.attack_map.squares)
    assert d < a  # tập con thực sự: ô trống (hàng 3) bị tấn công nhưng không phải defense
    assert "e3" in a and "e3" not in d


def test_defense_map_pinned_defender_still_counted_and_enemy_piece_not_counted():
    s = snap("4r1k1/8/8/8/8/3P4/4B3/4K3 w - - 0 1")
    assert s.white.defense_map.defender_counts["d3"] == 1  # Be2 bị ghim nhưng vẫn tính (định nghĩa pseudo)
    assert s.white.defense_map.defender_counts["e2"] == 1  # vua bảo vệ tượng
    assert "e8" not in s.white.defense_map.defender_counts and "e2" not in s.black.defense_map.defender_counts


def test_defense_map_king_counts_as_defended_piece():
    dm = snap("4k3/8/8/8/8/8/4R3/4K3 w - - 0 1").white.defense_map.defender_counts
    assert dm == {"e1": 1, "e2": 1}  # xe bảo vệ vua (e1) và vua bảo vệ xe (e2)


# --- Piece activity ----------------------------------------------------------------------------
def test_piece_activity_data_start_position():
    s = snap(START_FEN)
    pa = s.white.piece_activity
    assert len(pa) == 16 and len(s.black.piece_activity) == 16
    nb1 = pa["b1"]
    assert (nb1.piece, nb1.color, nb1.on_standard_initial_square) == ("knight", "white", True)
    assert nb1.attacked_squares == ["d2", "a3", "c3"] or set(nb1.attacked_squares) == {"a3", "c3", "d2"}
    assert nb1.attacked_count == 3
    assert pa["e1"].piece == "king" and pa["a2"].piece == "pawn" and pa["d1"].piece == "queen"


def test_piece_activity_initial_square_is_geometry_not_history():
    s = snap("4k3/8/8/8/8/8/8/RN2K2R w - - 0 1")
    assert s.white.piece_activity["a1"].on_standard_initial_square is True
    assert s.white.piece_activity["h1"].on_standard_initial_square is True
    t = snap("4k3/8/8/8/8/5N2/8/3RK3 w - - 0 1")
    assert t.white.piece_activity["f3"].on_standard_initial_square is False
    assert t.white.piece_activity["d1"].on_standard_initial_square is False  # xe không phải ô xuất phát của xe
    u = snap("4k3/8/8/8/8/8/8/1N2K3 b - - 0 1")  # mã đã về b1: không phân biệt được với mã chưa đi
    assert u.white.piece_activity["b1"].on_standard_initial_square is True
    v = snap("4k3/8/8/8/8/8/8/3qK3 w - - 0 1")  # hậu ĐEN trên d1 không phải ô xuất phát của hậu đen
    assert v.black.piece_activity["d1"].on_standard_initial_square is False


def test_piece_activity_attacked_squares_match_board():
    b = chess.Board("r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4")
    s = compute_snapshot(b, "before")
    for side in (s.white, s.black):
        for sq, e in side.piece_activity.items():
            want = {chess.square_name(t) for t in b.attacks(chess.parse_square(sq))}
            assert set(e.attacked_squares) == want and e.attacked_count == len(want)


# --- Pawn structure ----------------------------------------------------------------------------
def test_passed_pawns_both_sides():
    s = snap("4k3/p7/8/8/8/8/1P3P2/4K3 w - - 0 1")
    assert s.white.pawn_structure.passed_pawns == ["f2"]  # b2 bị a7 (cột kề, phía trước) chặn
    assert s.black.pawn_structure.passed_pawns == []
    t = snap("4k3/8/8/1P6/p7/8/8/4K3 w - - 0 1")  # đã đi qua nhau
    assert t.white.pawn_structure.passed_pawns == ["b5"] and t.black.pawn_structure.passed_pawns == ["a4"]
    u = snap("4k3/P7/8/8/8/8/8/4K3 w - - 0 1")  # tốt sát hàng phong cấp
    assert u.white.pawn_structure.passed_pawns == ["a7"]


def test_isolated_pawns_both_sides_and_edge_files():
    s = snap("4k3/7p/8/8/8/3P4/P1P5/4K3 w - - 0 1")
    assert s.white.pawn_structure.isolated_pawns == ["a2"]  # c2-d3 kề nhau; a2 không có tốt ở cột b
    assert s.black.pawn_structure.isolated_pawns == ["h7"]  # biên h chỉ có cột g kề


def test_doubled_pawns_including_tripled_both_sides():
    s = snap("4k3/4p3/4p3/8/1P6/1P6/1P3P2/4K3 w - - 0 1")
    assert s.white.pawn_structure.doubled_pawns == ["b2", "b3", "b4"]
    assert s.black.pawn_structure.doubled_pawns == ["e6", "e7"]


def test_connected_pawns_phalanx_supported_defending_both_sides():
    w = snap("4k3/8/8/8/2PP4/4P3/P7/4K3 w - - 0 1").white.pawn_structure
    assert w.phalanx_pawns == ["c4", "d4"] and w.supported_pawns == ["d4"] and w.defending_pawns == ["e3"]
    assert w.connected_pawns == ["e3", "c4", "d4"] and "a2" not in w.connected_pawns
    b = snap("4k3/8/2p5/3p4/8/8/8/4K3 w - - 0 1").black.pawn_structure  # hướng tiến ngược lại
    assert b.supported_pawns == ["d5"] and b.defending_pawns == ["c6"] and b.phalanx_pawns == []
    assert b.connected_pawns == ["d5", "c6"] or set(b.connected_pawns) == {"c6", "d5"}


def test_pawn_structure_edges_and_no_pawns():
    w = snap("4k3/8/8/8/8/8/PP4PP/4K3 w - - 0 1").white.pawn_structure
    assert w.phalanx_pawns == ["a2", "b2", "g2", "h2"] and w.isolated_pawns == []
    e = snap("4k3/8/8/8/8/8/8/4K3 w - - 0 1").white.pawn_structure
    assert e.model_dump() == {k: [] for k in e.model_dump()}


# --- King safety -------------------------------------------------------------------------------
def test_king_safety_start_position_components():
    s = snap(START_FEN)
    k = s.white.king_safety
    assert (k.status, k.king_square, k.in_check) == ("available", "e1", False)
    assert k.zone_squares == ["d1", "e1", "f1", "d2", "e2", "f2"]
    assert k.zone_attackers == [] and k.zone_attacked_squares == []
    assert k.legal_escape_squares == [] and k.escape_basis == "side_to_move"


def test_king_safety_in_check_components():
    k = snap("4k3/8/8/8/8/8/4r3/4K3 w - - 0 1").white.king_safety
    assert k.in_check is True and k.zone_attackers == ["e2"]
    assert k.legal_escape_squares == ["d1", "f1", "e2"]  # gồm bắt quân, theo thứ tự ô a1..h8 sắp xếp


def test_king_safety_corner_zone_and_castling_not_an_escape():
    k = snap("7k/8/8/8/8/8/8/4K3 b - - 0 1").black.king_safety
    assert k.zone_squares == ["g7", "h7", "g8", "h8"]  # cắt ở biên bàn cờ
    c = snap("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1").white.king_safety
    assert "g1" not in c.legal_escape_squares and "c1" not in c.legal_escape_squares  # nhập thành không phải ô thoát


def test_king_safety_checkmate_and_stalemate_escape_zero_but_distinguishable():
    mate = snap("rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3")
    stale = snap("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
    assert mate.white.king_safety.legal_escape_squares == [] and stale.black.king_safety.legal_escape_squares == []
    assert mate.white.king_safety.in_check and not stale.black.king_safety.in_check
    assert mate.position_status.is_checkmate and stale.position_status.is_stalemate


def test_king_safety_other_side_is_hypothetical():
    k = snap("4k3/8/8/8/8/8/4r3/4K3 w - - 0 1").black.king_safety
    assert k.escape_basis == "hypothetical_turn_flipped" and k.in_check is False


# --- Unavailable ------------------------------------------------------------------------------
def test_missing_king_is_unavailable_not_default_numbers():
    b = chess.Board("8/8/8/8/8/8/8/4K3 w - - 0 1")  # không có vua đen (validator của app từ chối, analyzer không đoán)
    s = compute_snapshot(b, "before")
    assert s.black.king_safety.status == "unavailable" and s.black.king_safety.king_square is None
    assert s.black.king_safety.legal_escape_squares is None and s.black.king_safety.in_check is None
    assert s.black.mobility.status == "unavailable" and s.black.mobility.legal_moves is None
    assert s.white.king_safety.status == "available"


# --- Determinism / snapshot ---------------------------------------------------------------------
def test_snapshot_deterministic_and_json_roundtrip():
    fen = "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4"
    a, b = snap(fen), snap(fen)
    assert a == b and a.model_dump_json() == b.model_dump_json()
    from movetrace.feature_schema import FeatureSnapshot

    assert FeatureSnapshot.model_validate_json(a.model_dump_json()) == a
    assert (a.id, a.role, a.source, a.confidence, a.fen) == ("FS.before", "before", "rules", "exact", chess.Board(fen).fen())
    assert snap(fen, "after").id == "FS.after"


def test_snapshot_does_not_mutate_board():
    b = chess.Board("rnbqkbnr/ppp1pppp/8/3pP3/8/8/PPPP1PPP/RNBQKBNR w KQkq d6 0 3")
    before = (b.fen(), b.turn, b.ep_square)
    compute_snapshot(b, "before")
    assert (b.fen(), b.turn, b.ep_square) == before
