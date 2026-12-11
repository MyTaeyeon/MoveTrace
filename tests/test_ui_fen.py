"""Test bộ dựng FEN (movetrace.ui.fen_builder): hàm thuần, không cần Pillow/Stockfish/model."""
import copy
import random

import chess
import pytest

from movetrace.ui import fen_builder as fb

START_PL = {**{f"{f}1": "w" + p for f, p in zip("abcdefgh", "RNBQKBNR")}, **{f"{f}2": "wP" for f in "abcdefgh"},
            **{f"{f}7": "bP" for f in "abcdefgh"}, **{f"{f}8": "b" + p for f, p in zip("abcdefgh", "RNBQKBNR")}}


def cells(pl: dict, ori="white_bottom") -> str:
    out = []
    for i in range(64):
        r, c = divmod(i, 8)
        f, rank = (c, 8 - r) if ori == "white_bottom" else (7 - c, r + 1)
        v = pl.get(f"{'abcdefgh'[f]}{rank}")
        out.append("." if v is None else (v[1] if v[0] == "w" else v[1].lower()))
    return "".join(out)


CONFIRMED = {k: "user_confirmed" for k in fb.DEFAULTS}


def req(pl=START_PL, ori="white_bottom", **kw):
    d = dict(cells=cells(pl, ori), orientation=ori, side="w", castling="KQkq", en_passant="-", halfmove="0", fullmove="1",
             sources=dict(CONFIRMED), board_reviewed=True)
    d.update(kw)
    return d


def codes(r):
    return [p["code"] for p in r["problems"]]


def test_start_position_default_metadata():
    r = fb.evaluate(req())
    assert r["ok"] and r["fen"] == chess.STARTING_FEN
    assert r["checks"] == {"cells_complete": True, "no_uncertain": True, "orientation_known": True, "metadata_valid": True,
                           "syntax_valid": True, "consistent": True, "playable": True,
                           "board_reviewed": True, "metadata_confirmed": True}


def _random_pl(rng):
    b = chess.Board()
    for _ in range(rng.randint(0, 80)):
        m = list(b.legal_moves)
        if not m:
            break
        b.push(rng.choice(m))
    return b


@pytest.mark.parametrize("ori", ["white_bottom", "black_bottom"])
def test_fen_matches_python_chess_on_random_positions(ori):
    rng = random.Random(11)
    n_ok = 0
    for _ in range(150):
        b = _random_pl(rng)
        pl = {chess.square_name(s): ("w" if p.color else "b") + p.symbol().upper() for s, p in b.piece_map().items()}
        side = "w" if b.turn else "b"
        castling = b.castling_xfen()
        r = fb.evaluate(req(pl, ori, side=side, castling=castling, halfmove=str(b.halfmove_clock), fullmove=str(b.fullmove_number)))
        if b.is_game_over() or not any(b.legal_moves):
            continue
        assert r["ok"], r["problems"]
        n_ok += 1
        ref = chess.Board(None)
        for sq, v in pl.items():
            ref.set_piece_at(chess.parse_square(sq), chess.Piece.from_symbol(v[1] if v[0] == "w" else v[1].lower()))
        assert r["fen"].split()[0] == ref.board_fen()
        assert r["fen"] == f"{ref.board_fen()} {side} {castling} - {b.halfmove_clock} {b.fullmove_number}"
    assert n_ok > 100


def test_uncertain_is_never_treated_as_empty():
    c = list(cells(START_PL))
    c[20] = "?"
    r = fb.evaluate(req(cells="".join(c)))
    assert not r["ok"] and r["fen"] is None and "uncertain_cells" in codes(r)
    assert r["problems"][0]["squares"] == [fb.image_index_to_square(20, "white_bottom")]
    # cùng bàn cờ nhưng ô đó là '.' thì mới tạo được (khác hẳn): hai trạng thái không được đồng nhất
    c[20] = "."
    assert fb.evaluate(req(cells="".join(c)))["ok"]


@pytest.mark.parametrize("ori", [None, "", "unknown", "sideways", 5])
def test_orientation_required(ori):
    r = fb.evaluate(req(orientation=ori))
    assert not r["ok"] and r["fen"] is None and "orientation_unknown" in codes(r)
    assert r["checks"]["orientation_known"] is False


def test_orientation_changes_fen_and_is_not_guessed():
    rng = random.Random(3)
    b = _random_pl(rng)
    pl = {chess.square_name(s): ("w" if p.color else "b") + p.symbol().upper() for s, p in b.piece_map().items()}
    c = cells(pl, "white_bottom")
    a = fb.evaluate(req(cells=c, orientation="white_bottom", castling="-"))
    z = fb.evaluate(req(cells=c, orientation="black_bottom", castling="-"))
    assert a["fen"] != z["fen"] or pl == {}  # cùng ô ảnh, hướng khác => placement khác


@pytest.mark.parametrize("kw,code", [
    (dict(side="x"), "bad_side"), (dict(side=None), "bad_side"), (dict(side="W"), "bad_side"),
    (dict(castling="KK"), "bad_castling"), (dict(castling="KQkqx"), "bad_castling"), (dict(castling=""), "bad_castling"),
    (dict(castling=None), "bad_castling"), (dict(castling="-K"), "bad_castling"),
    (dict(en_passant="e4"), "bad_en_passant"), (dict(en_passant="z3"), "bad_en_passant"), (dict(en_passant=""), "bad_en_passant"),
    (dict(en_passant="e33"), "bad_en_passant"),
    (dict(halfmove="-1"), "bad_halfmove"), (dict(halfmove="abc"), "bad_halfmove"), (dict(halfmove="1.5"), "bad_halfmove"),
    (dict(halfmove=""), "bad_halfmove"), (dict(halfmove="99999"), "bad_halfmove"), (dict(halfmove=True), "bad_halfmove"),
    (dict(fullmove="0"), "bad_fullmove"), (dict(fullmove=""), "bad_fullmove"), (dict(fullmove="x"), "bad_fullmove"),
    (dict(fullmove=None), "bad_fullmove"),
])
def test_invalid_metadata_rejected_not_fixed(kw, code):
    r = fb.evaluate(req(**kw))
    assert not r["ok"] and r["fen"] is None and code in codes(r)
    assert r["checks"]["metadata_valid"] is False


def test_halfmove_fullmove_accept_ints_and_strings():
    r = fb.evaluate(req(halfmove=12, fullmove="34"))
    assert r["ok"] and r["fen"].endswith(" 12 34")
    r = fb.evaluate(req(halfmove=" 7 ", fullmove=1))
    assert r["ok"] and r["fen"].endswith(" 7 1")


@pytest.mark.parametrize("bad", [None, [], "x", 5, {"cells": 3}, {"cells": "." * 63}, {"cells": "." * 65},
                                 {"cells": "x" * 64}, {"cells": "K" + "." * 62 + "1"}])
def test_bad_payload_is_reported_not_raised(bad):
    r = fb.evaluate(bad)
    assert not r["ok"] and r["fen"] is None and r["problems"]


def test_castling_per_right_diagnostics_and_no_auto_removal():
    pl = {"e1": "wK", "h1": "wR", "e8": "bK", "a8": "bR", "a2": "wP"}   # chỉ K và q khả dĩ
    r = fb.evaluate(req(pl, castling="KQkq"))
    assert not r["ok"] and r["fen"] is None
    assert r["castling"]["K"] == {"set": True, "valid": True, "reason": None, "wing": "cánh vua"}
    assert r["castling"]["Q"]["valid"] is False and "a1" in r["castling"]["Q"]["reason"]
    assert r["castling"]["k"]["valid"] is False and "h8" in r["castling"]["k"]["reason"]
    assert r["castling"]["q"]["valid"] is True
    assert sorted(p["right"] for p in r["problems"] if p["code"] == "bad_castling_right") == ["Q", "k"]
    assert r["suggested_castling"] == "Kq"
    # chưa bị tự sửa: gửi lại đúng 'Kq' do người dùng quyết định thì mới tạo được
    r2 = fb.evaluate(req(pl, castling="Kq"))
    assert r2["ok"] and r2["fen"].split()[2] == "Kq"


def test_castling_reason_mentions_both_king_and_rook():
    pl = {"d1": "wK", "e8": "bK"}
    r = fb.evaluate(req(pl, castling="K"))
    assert "vua trắng không ở e1" in r["castling"]["K"]["reason"].lower() and "h1" in r["castling"]["K"]["reason"]


def test_castling_diagnostics_agree_with_python_chess():
    rng = random.Random(5)
    squares = [chess.square_name(s) for s in chess.SQUARES]
    for _ in range(300):
        pl = {"e1": "wK", "e8": "bK"}
        for sq in ("a1", "h1", "a8", "h8"):
            if rng.random() < 0.6:
                pl[sq] = rng.choice(["wR", "bR", "wN"] )
        if rng.random() < 0.3:
            pl.pop("e1")
            pl["d1"] = "wK"
        for sq in rng.sample(squares, 3):
            if sq not in pl and sq[1] not in "18":
                pl[sq] = "wP" if rng.random() < .5 else "bP"
        r = fb.evaluate(req(pl, castling="KQkq"))
        board = chess.Board(None)
        for sq, v in pl.items():
            board.set_piece_at(chess.parse_square(sq), chess.Piece.from_symbol(v[1] if v[0] == "w" else v[1].lower()))
        board.castling_rights = chess.BB_CORNERS
        clean = board.clean_castling_rights()
        for right, sq in (("K", chess.H1), ("Q", chess.A1), ("k", chess.H8), ("q", chess.A8)):
            assert r["castling"][right]["valid"] == bool(clean & chess.BB_SQUARES[sq]), (pl, right)


def test_castling_order_is_normalised_with_note():
    r = fb.evaluate(req(castling="qKQk"))
    assert r["ok"] and r["fen"].split()[2] == "KQkq" and any("KQkq" in n for n in r["normalizations"])


# ---- en passant ----
EP_PL = {"e1": "wK", "e8": "bK", "e4": "wP", "d4": "bP"}  # trắng vừa đi e2-e4, Đen đi: d4xe3 hợp lệ


def test_en_passant_kept_when_capture_available():
    r = fb.evaluate(req(EP_PL, side="b", castling="-", en_passant="e3"))
    assert r["ok"] and r["fen"].split()[3] == "e3"
    assert r["en_passant"] == {"requested": "e3", "normalized": "e3", "note": None}
    assert r["normalizations"] == []


def test_en_passant_normalised_to_dash_is_reported():
    pl = {"e1": "wK", "e8": "bK", "e4": "wP", "a7": "bP"}   # không có tốt đen bên cạnh để bắt
    r = fb.evaluate(req(pl, side="b", castling="-", en_passant="e3"))
    assert r["ok"] and r["fen"].split()[3] == "-"
    assert r["en_passant"]["requested"] == "e3" and r["en_passant"]["normalized"] == "-"
    assert "e3" in r["en_passant"]["note"] and "'-'" in r["en_passant"]["note"]
    assert r["en_passant"]["note"] in r["normalizations"]


@pytest.mark.parametrize("pl,side,ep", [
    (EP_PL, "w", "e3"),                                   # sai hàng so với bên đi tiếp
    ({"e1": "wK", "e8": "bK", "a2": "wP"}, "b", "e3"),    # không có tốt vừa đi 2 ô
    (EP_PL, "b", "e6"),
])
def test_en_passant_invalid_is_rejected(pl, side, ep):
    r = fb.evaluate(req(pl, side=side, castling="-", en_passant=ep))
    assert not r["ok"] and r["fen"] is None and "position_invalid" in codes(r)
    assert r["checks"]["syntax_valid"] is True and r["checks"]["consistent"] is False


# ---- vị trí ----
@pytest.mark.parametrize("pl,frag", [
    ({"e8": "bK"}, "thiếu vua trắng"), ({"e1": "wK"}, "thiếu vua đen"), ({}, "trống"),
    ({"e1": "wK", "e8": "bK", "a1": "wP"}, "tốt ở hàng 1"), ({"e1": "wK", "e8": "bK", "d4": "wK"}, "nhiều hơn một vua"),
])
def test_inconsistent_positions_rejected(pl, frag):
    r = fb.evaluate(req(pl, castling="-"))
    assert not r["ok"] and r["fen"] is None
    assert any(frag in p["message"] for p in r["problems"]), r["problems"]
    assert r["checks"]["consistent"] is False and r["checks"]["syntax_valid"] is True


def test_side_not_to_move_in_check_rejected():
    pl = {"e1": "wK", "e8": "bK", "e2": "bR"}  # Trắng đang bị chiếu nhưng Đen đi tiếp
    r = fb.evaluate(req(pl, side="b", castling="-"))
    assert not r["ok"] and r["fen"] is None and "position_invalid" in codes(r)


def test_checkmate_not_generated_validator_gate():
    pl = {"h8": "bK", "g6": "wK", "h7": "wQ"}  # Đen bị chiếu hết
    r = fb.evaluate(req(pl, side="b", castling="-"))
    assert not r["ok"] and r["fen"] is None and "game_over" in codes(r)
    assert r["checks"]["consistent"] is True and r["checks"]["playable"] is False


def test_does_not_mutate_input_and_is_deterministic():
    d = req(castling="Kq", sources={"side": "user_entered"})
    snap = copy.deepcopy(d)
    a, b = fb.evaluate(d), fb.evaluate(d)
    assert d == snap and a == b


# ---- nguồn metadata / lịch sử / cổng xác nhận ----
def test_history_never_verified_and_sources_reported():
    r = fb.evaluate(req(sources={"side": "user_entered", "castling": "user_confirmed", "en_passant": "user_confirmed",
                                 "halfmove": "user_entered", "fullmove": "user_confirmed"}))
    assert r["ok"] and r["history"]["verified"] is False and "KHÔNG được xác minh" in r["history"]["note"]
    assert r["assumed_fields"] == []
    assert r["metadata"]["side"] == {"value": "w", "source": "user_entered", "is_default": True}
    bad = fb.evaluate(req(side="x"))
    assert bad["history"]["verified"] is False


def test_sources_normalised_and_unknown_is_unspecified():
    r = fb.evaluate(req(sources={"side": "user_entered", "castling": "user_confirmed", "en_passant": "default_assumption",
                                 "halfmove": "bogus"}))
    assert r["metadata_sources"] == {"side": "user_entered", "castling": "user_confirmed", "en_passant": "default_assumption",
                                     "halfmove": "unspecified", "fullmove": "unspecified"}
    assert r["assumed_fields"] == ["en_passant"]


@pytest.mark.parametrize("sources", [None, {}, {k: "default_assumption" for k in fb.DEFAULTS},
                                     {**CONFIRMED, "fullmove": "default_assumption"}, {**CONFIRMED, "side": "unspecified"}])
def test_no_fen_until_metadata_confirmed(sources):
    d = req()
    d["sources"] = sources
    r = fb.evaluate(d)
    assert not r["ok"] and r["fen"] is None and "metadata_unconfirmed" in codes(r)
    assert r["checks"]["metadata_confirmed"] is False
    # chẩn đoán vẫn chạy đầy đủ: vị trí hợp lệ, chỉ thiếu xác nhận
    assert r["checks"]["consistent"] is True and r["checks"]["playable"] is True


def test_unconfirmed_lists_exact_fields():
    r = fb.evaluate(req(sources={**CONFIRMED, "castling": "default_assumption", "halfmove": "default_assumption"}))
    p = next(p for p in r["problems"] if p["code"] == "metadata_unconfirmed")
    assert p["fields"] == ["castling", "halfmove"] and "giả định" in p["message"]


@pytest.mark.parametrize("reviewed", [None, False, "true", 1])
def test_no_fen_until_board_reviewed(reviewed):
    r = fb.evaluate(req(board_reviewed=reviewed))
    assert not r["ok"] and r["fen"] is None and "board_not_reviewed" in codes(r)
    assert r["checks"]["board_reviewed"] is False


def test_defaults_confirmed_produce_default_metadata_fen():
    r = fb.evaluate(req())
    assert r["ok"] and r["fen"].split()[1:] == ["w", "KQkq", "-", "0", "1"]
    assert all(m["is_default"] and m["source"] == "user_confirmed" for m in r["metadata"].values())


def test_fen_passes_pipeline_validator():
    from movetrace.validator import validate_fen
    r = fb.evaluate(req(EP_PL, side="b", castling="-", en_passant="e3"))
    assert r["ok"] and validate_fen(r["fen"]).fen() == r["fen"]


def test_edited_squares_reported_in_algebraic():
    r = fb.evaluate(req(edited=[0, 63, 63]))
    assert r["edited_squares"] == ["a8", "h1"]
    r = fb.evaluate(req(orientation="black_bottom", edited=[0]))
    assert r["edited_squares"] == ["h1"]
    assert fb.evaluate(req(edited=[99]))["edited_squares"] == []


def test_mapping_matches_chessimg2pos_as_drawn_convention():
    """fen_as_drawn đọc từ hàng trên của ảnh; Đen ở dưới => fen = lật 180°. Cells theo ảnh + hướng phải ra đúng fen."""
    rng = random.Random(21)
    for _ in range(30):
        b = _random_pl(rng)
        rows = [r.replace("/", "") for r in b.board_fen().split("/")]
        exp = ["".join("." * int(c) if c.isdigit() else c for c in r) for r in rows]
        assert fb.placement_from_cells("".join(exp), "white_bottom") == b.board_fen()
        flipped = [r[::-1] for r in reversed(exp)]
        assert fb.placement_from_cells("".join(flipped), "black_bottom") == b.board_fen()
