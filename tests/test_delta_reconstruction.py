"""QA-H-001..005: delta trong package được đối chiếu toàn bộ với delta tái dựng từ FEN gốc + nước đầu."""

import copy
import json

import pytest
from pydantic import ValidationError

from movetrace.app import analyze
from movetrace.engine import EngineConfig, StockfishAdapter
from movetrace.schema import EvidencePackage

from .conftest import FakeEngine, MATE_IN_1_FEN, START_FEN, info

EP_FEN = "rnbqkbnr/ppp1p1pp/8/3pPp2/8/8/PPPP1PPP/RNBQKBNR w KQkq f6 0 3"
CASTLE_W = "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1"
CASTLE_B = "r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1"
PROMO = "8/P6k/8/8/8/8/8/K7 w - - 0 1"
PROMO_CAP = "1r5k/P7/8/8/8/8/8/K7 w - - 0 1"
AFTER_E4_D5 = "rnbqkbnr/ppp1pppp/8/3p4/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2"
BLACK_EP = "4k3/3p4/8/4P3/8/8/8/4K3 b - - 0 1"

CASES = {
    "quiet": (START_FEN, "e2e4"),
    "knight": (START_FEN, "g1f3"),
    "capture": (AFTER_E4_D5, "e4d5"),
    "mate_capture": (MATE_IN_1_FEN, "h5f7"),
    "castle_ks": (CASTLE_W, "e1g1"),
    "castle_qs": (CASTLE_W, "e1c1"),
    "castle_black_qs": (CASTLE_B, "e8c8"),
    "promo_q": (PROMO, "a7a8q"),
    "promo_n": (PROMO, "a7a8n"),
    "promo_capture": (PROMO_CAP, "a7b8q"),
    "en_passant": (EP_FEN, "e5f6"),
    "set_ep_square": (BLACK_EP, "d7d5"),
    "rook_move_rights": (CASTLE_W, "a1a2"),
}


def build(fen, uci):
    cfg = EngineConfig(depth=10)
    return analyze(fen, cfg, adapter=StockfishAdapter(cfg, popen=lambda path, **kw: FakeEngine([info(fen, [uci])])))


def data_of(name):
    fen, uci = CASES[name]
    return json.loads(build(fen, uci).to_json())


def load(d):
    return EvidencePackage.model_validate(d)


def ev(d, etype):
    return next(x for x in d["deltas"] if x["event_type"] == etype)


# ---------- package hợp lệ do builder sinh ra ----------

@pytest.mark.parametrize("name", CASES)
def test_builder_packages_validate_and_roundtrip(name):
    fen, uci = CASES[name]
    pkg = build(fen, uci)
    assert pkg.deltas and pkg.schema_version == "0.2-proposed"
    assert EvidencePackage.from_json(pkg.to_json()) == pkg


# ---------- QA-H-001: en passant ----------

def test_en_passant_valid_baseline():
    d = data_of("en_passant")
    ep = ev(d, "en_passant")
    assert (ep["captured_square"], ep["captured_color"]) == ("f5", "black")
    load(d)


def test_en_passant_captured_square_set_to_destination_rejected():
    d = data_of("en_passant")
    ev(d, "en_passant")["captured_square"] = ev(d, "en_passant")["to_square"]  # f6: sai
    with pytest.raises(ValidationError, match="captured_square"):
        load(d)


def test_en_passant_captured_color_flipped_rejected():
    d = data_of("en_passant")
    ev(d, "en_passant")["captured_color"] = "white"
    with pytest.raises(ValidationError, match="captured_color"):
        load(d)


def test_en_passant_other_captured_square_rejected():
    d = data_of("en_passant")
    ev(d, "en_passant")["captured_square"] = "e5"
    with pytest.raises(ValidationError, match="captured_square"):
        load(d)


# ---------- QA-H-002: capture ----------

@pytest.mark.parametrize("field,value", [("capturing_piece", "rook"), ("captured_color", "white"),
                                        ("captured_piece", "queen"), ("capturing_color", "black")])
def test_capture_fields_mutated_rejected(field, value):
    d = data_of("mate_capture")
    assert ev(d, "capture")[field] != value
    ev(d, "capture")[field] = value
    # kiểm tra theo step (ô/màu/quân bị bắt) hoặc kiểm tra tái dựng: tên trường xuất hiện ở một trong hai
    with pytest.raises(ValidationError, match=f"{field}|ô/màu|quân bị bắt"):
        load(d)


def test_capture_promotion_capturing_piece_must_stay_pawn():
    d = data_of("promo_capture")
    assert ev(d, "capture")["capturing_piece"] == "pawn"
    ev(d, "capture")["capturing_piece"] = "queen"
    with pytest.raises(ValidationError, match="capturing_piece"):
        load(d)


# ---------- QA-H-003: castling ----------

@pytest.mark.parametrize("name,field,value", [
    ("castle_ks", "side", "queenside"), ("castle_ks", "rook_from", "a1"), ("castle_ks", "rook_to", "d1"),
    ("castle_qs", "side", "kingside"), ("castle_qs", "rook_from", "h1"), ("castle_qs", "rook_to", "f1"),
    ("castle_black_qs", "rook_from", "a1"), ("castle_black_qs", "king_to", "g8"),
])
def test_castling_fields_mutated_rejected(name, field, value):
    d = data_of(name)
    assert ev(d, "castling")[field] != value
    ev(d, "castling")[field] = value
    with pytest.raises(ValidationError, match=f"{field}|ô của vua"):
        load(d)


# ---------- QA-H-004: event chuyển động thiếu / thừa / nhân đôi ----------

@pytest.mark.parametrize("name,etype", [("quiet", "piece_move"), ("castle_ks", "castling"), ("promo_q", "promotion"),
                                        ("en_passant", "piece_move")])
def test_missing_movement_event_rejected(name, etype):
    d = data_of(name)
    d["deltas"] = [x for x in d["deltas"] if x["event_type"] != etype]
    # hoặc "thiếu delta event", hoặc material_change.derived_from trỏ tới event đã bị xóa
    with pytest.raises(ValidationError, match="thiếu delta event|derived_from"):
        load(d)


def test_duplicated_movement_event_with_new_id_rejected():
    d = data_of("quiet")
    dup = copy.deepcopy(ev(d, "piece_move"))
    dup["id"] = "L1.S1.piece_move.2"
    d["deltas"].append(dup)
    with pytest.raises(ValidationError, match="thừa delta event"):
        load(d)


def test_duplicated_movement_event_with_same_id_rejected():
    d = data_of("quiet")
    d["deltas"].append(copy.deepcopy(ev(d, "piece_move")))
    with pytest.raises(ValidationError, match="trùng"):
        load(d)


def test_extra_movement_event_of_other_type_rejected():
    d = data_of("quiet")
    d["deltas"].append({"id": "L1.S1.castling", "source": "rules", "confidence": "exact", "step_ref": "L1.S1",
                        "event_type": "castling", "color": "white", "side": "kingside", "king_from": "e1",
                        "king_to": "g1", "rook_from": "h1", "rook_to": "f1", "uci": "e2e4", "san": "e4"})
    with pytest.raises(ValidationError):
        load(d)


def test_missing_or_extra_capture_rejected():
    d = data_of("capture")
    d["deltas"] = [x for x in d["deltas"] if x["event_type"] != "capture"]
    with pytest.raises(ValidationError):
        load(d)
    d = data_of("quiet")  # nước yên lặng không được có capture
    d["deltas"].append({"id": "L1.S1.capture", "source": "rules", "confidence": "exact", "step_ref": "L1.S1",
                        "event_type": "capture", "capturing_color": "white", "capturing_piece": "pawn",
                        "from_square": "e2", "square": "e4", "captured_color": "black", "captured_piece": "pawn"})
    with pytest.raises(ValidationError):
        load(d)


# ---------- QA-H-005: material / state ----------

def test_material_changes_mutated_rejected():
    d = data_of("capture")
    ev(d, "material_change")["changes"][0]["after"] = 6
    with pytest.raises(ValidationError, match="material"):
        load(d)
    d = data_of("capture")
    ev(d, "material_change")["total_after"]["black"] = 16
    with pytest.raises(ValidationError, match="total_after"):
        load(d)


def test_promotion_material_total_cannot_grow():
    d = data_of("promo_q")
    ev(d, "material_change")["total_after"]["white"] = 3
    with pytest.raises(ValidationError, match="total_after"):
        load(d)


def test_state_change_mutated_missing_or_extra_rejected():
    d = data_of("mate_capture")
    st = next(x for x in d["deltas"] if x.get("field") == "halfmove_clock")
    st["after"] = 1
    with pytest.raises(ValidationError, match="after"):
        load(d)
    d = data_of("mate_capture")
    d["deltas"] = [x for x in d["deltas"] if x.get("field") != "halfmove_clock"]
    with pytest.raises(ValidationError, match="thiếu"):
        load(d)
    d = data_of("quiet")  # fullmove không đổi -> không được có event
    d["deltas"].append({"id": "L1.S1.state.fullmove_number", "source": "rules", "confidence": "exact",
                        "step_ref": "L1.S1", "event_type": "state_change", "field": "fullmove_number",
                        "before": 1, "after": 2})
    with pytest.raises(ValidationError, match="thừa"):
        load(d)


# ---------- ràng buộc với position/step ----------

def test_tampered_input_fen_rejected():
    d = data_of("quiet")
    d["input"]["fen"] = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR b KQkq - 0 1"  # e2e4 không hợp lệ cho Đen
    with pytest.raises(ValidationError, match="không hợp lệ"):
        load(d)
    d = data_of("quiet")
    d["input"]["fen"] = "xyz"
    with pytest.raises(ValidationError, match="không parse"):
        load(d)


def test_tampered_step_fen_after_rejected():
    d = data_of("quiet")
    d["candidates"][0]["steps"][0]["fen_after"] = START_FEN
    with pytest.raises(ValidationError, match="fen_after"):
        load(d)


# ---------- mọi trường của mọi delta đều được bảo vệ ----------

def _mutations(obj, path=()):
    """Sinh (đường dẫn, giá trị mới) cho từng lá của một event."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _mutations(v, path + (k,))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _mutations(v, path + (i,))
    else:
        if isinstance(obj, bool):
            new = not obj
        elif isinstance(obj, int):
            new = obj + 1
        elif obj is None:
            new = "zz"
        else:
            new = obj + "_X"
        yield path, new


def _set(root, path, value):
    for p in path[:-1]:
        root = root[p]
    root[path[-1]] = value


@pytest.mark.parametrize("name", CASES)
def test_every_field_of_every_delta_is_protected(name):
    base = data_of(name)
    count = 0
    for idx, event in enumerate(base["deltas"]):
        for path, new in _mutations(event):
            d = copy.deepcopy(base)
            _set(d["deltas"][idx], path, new)
            with pytest.raises(ValidationError):
                load(d)
            count += 1
    assert count > 10  # harness thật sự chạy


# ---------- version & tương thích (giữ nguyên D-023, D-025c) ----------

def test_v01_with_deltas_still_rejected():
    d = data_of("quiet")
    d["schema_version"] = "0.1-proposed"
    with pytest.raises(ValidationError, match="0.1-proposed không có `deltas`"):
        load(d)


def test_v01_without_deltas_and_v02_with_or_without_deltas_valid():
    d = data_of("quiet")
    d["deltas"] = []
    d["schema_version"] = "0.1-proposed"
    assert load(d).schema_version == "0.1-proposed"
    d["schema_version"] = "0.2-proposed"
    assert load(d).deltas == []
    assert len(load(data_of("quiet")).deltas) > 0


def test_phase2_json_without_deltas_key_still_loads():
    d = data_of("quiet")
    d.pop("deltas")
    d["schema_version"] = "0.1-proposed"
    old = load(d)
    assert old.deltas == [] and old.schema_version == "0.1-proposed"
    assert json.loads(old.to_json())["schema_version"] == "0.1-proposed"
