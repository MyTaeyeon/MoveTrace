"""Evidence Schema (Pydantic v2) - xem docs/technical-design.md §8.

Nguyên tắc: chỉ chứa dữ kiện đã tính được, mỗi bản ghi có id/source/confidence,
không chứa kết luận.

Trạng thái hiện tại (Phase 3): có `deltas` (delta của nước đầu tiên trong best line PV #1).
Tactics và claims của LLM chưa có.

Validation `deltas` (khi không rỗng): step_ref phải là nước đầu của best line; khớp step; rồi toàn bộ
danh sách được so với delta tái dựng từ `input.fen` + nước đó bằng `analyze_move_delta` (thiếu/thừa/sai
trường đều bị từ chối) và `fen_after` của step phải khớp. `deltas` rỗng = chưa tính, vẫn hợp lệ.
Giới hạn: không kiểm `input.fen` so với `fen_original`; không kiểm các trường Evaluation/Candidate.

Phiên bản schema được hỗ trợ: "0.1-proposed" (Phase 2, không có deltas) và "0.2-proposed"
(Phase 3). Tương thích MỘT CHIỀU: schema mới đọc được package cũ; consumer dùng schema cũ
(`extra="forbid"`, không có `deltas`) sẽ từ chối package 0.2.
"""

from __future__ import annotations

from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SCHEMA_VERSION = "0.2-proposed"  # version dùng cho package mới
SUPPORTED_SCHEMA_VERSIONS = ("0.1-proposed", "0.2-proposed")

Source = Literal["input", "engine", "rules", "heuristic"]
Confidence = Literal["exact", "engine", "heuristic"]
Color = Literal["white", "black"]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Evidence(_Model):
    """Bản ghi bằng chứng cơ sở: id duy nhất trong package + nguồn gốc + độ tin cậy."""

    id: str = Field(min_length=1)
    source: Source
    confidence: Confidence


class MoveInfo(_Model):
    uci: str
    san: str
    piece: str
    from_square: str
    to_square: str
    promotion: str | None = None


class Evaluation(_Model):
    """Đánh giá của engine. `value` theo góc nhìn bên đang đến lượt (side_to_move).

    type="cp": centipawn. type="mate": số nước đến chiếu hết, dương = bên đến lượt chiếu hết,
    âm = bên đến lượt bị chiếu hết. Mate không bao giờ được quy đổi sang cp.
    """

    type: Literal["cp", "mate"]
    value: int
    pov: Literal["side_to_move"] = "side_to_move"
    white_value: int  # cùng ý nghĩa nhưng theo góc nhìn Trắng (tránh nhầm dấu)


class Step(Evidence):
    """Một nước trong PV, đã áp dụng lên board (dữ kiện từ luật cờ)."""

    ply: int = Field(ge=1)
    mover: Color
    move: MoveInfo
    captured: str | None = None  # loại quân bị bắt (kể cả en passant)
    gives_check: bool
    is_checkmate: bool
    fen_after: str


# --- Delta events (Phase 3) -------------------------------------------------------------
# Mọi delta event: source="rules", confidence="exact" (suy ra từ so sánh board trước/sau bằng python-chess).
# Mỗi nước đi có đúng MỘT event "chuyển động" (piece_move | promotion | castling), tối đa MỘT event
# "bắt quân" (capture | en_passant), tối đa MỘT material_change, và mỗi trường trạng thái đổi một state_change.
# Không có kết luận chiến thuật hay đánh giá tốt/xấu.

PieceName = Literal["pawn", "knight", "bishop", "rook", "queen", "king"]
SquareName = str


class DeltaBase(Evidence):
    source: Literal["rules"] = "rules"
    confidence: Literal["exact"] = "exact"
    step_ref: str  # id của Step (nước đi) mà event này mô tả


class PieceMoveEvent(DeltaBase):
    event_type: Literal["piece_move"] = "piece_move"
    color: Color
    piece: PieceName
    from_square: SquareName
    to_square: SquareName
    uci: str
    san: str


class PromotionEvent(DeltaBase):
    event_type: Literal["promotion"] = "promotion"
    color: Color
    from_square: SquareName
    to_square: SquareName
    promoted_to: PieceName
    uci: str
    san: str


class CastlingEvent(DeltaBase):
    """Một event duy nhất cho cả vua và xe."""

    event_type: Literal["castling"] = "castling"
    color: Color
    side: Literal["kingside", "queenside"]
    king_from: SquareName
    king_to: SquareName
    rook_from: SquareName
    rook_to: SquareName
    uci: str
    san: str


class CaptureEvent(DeltaBase):
    """Bắt quân thông thường (quân bị bắt nằm trên ô đến). En passant dùng EnPassantEvent."""

    event_type: Literal["capture"] = "capture"
    capturing_color: Color
    capturing_piece: PieceName  # loại quân trước khi di chuyển (tốt khi bắt-phong cấp)
    from_square: SquareName
    square: SquareName
    captured_color: Color
    captured_piece: PieceName


class EnPassantEvent(DeltaBase):
    """Bắt tốt qua đường. `captured_square` KHÁC ô đến của nước đi."""

    event_type: Literal["en_passant"] = "en_passant"
    capturing_color: Color
    from_square: SquareName
    to_square: SquareName
    captured_color: Color
    captured_square: SquareName
    captured_piece: Literal["pawn"] = "pawn"


class MaterialCountChange(_Model):
    color: Color
    piece: PieceName
    before: int
    after: int


class MaterialChangeEvent(DeltaBase):
    """Số quân thay đổi (chỉ liệt kê loại quân có đổi). Là dữ liệu TỔNG HỢP của capture/en_passant/promotion
    (xem `derived_from`), không phải một sự kiện độc lập thứ hai."""

    event_type: Literal["material_change"] = "material_change"
    changes: list[MaterialCountChange] = Field(min_length=1)
    total_before: dict[Color, int]
    total_after: dict[Color, int]
    derived_from: list[str] = Field(min_length=1)


class StateChangeEvent(DeltaBase):
    """Một trường trạng thái position đã đổi (trường không đổi thì không có event)."""

    event_type: Literal["state_change"] = "state_change"
    field: Literal["side_to_move", "castling_rights", "en_passant_square", "halfmove_clock", "fullmove_number"]
    before: str | int | None
    after: str | int | None


DeltaEvent = Annotated[
    Union[
        PieceMoveEvent,
        PromotionEvent,
        CastlingEvent,
        CaptureEvent,
        EnPassantEvent,
        MaterialChangeEvent,
        StateChangeEvent,
    ],
    Field(discriminator="event_type"),
]


class Candidate(Evidence):
    """Một dòng phân tích của engine (PV #rank)."""

    rank: int = Field(ge=1)
    depth: int = Field(ge=0)
    seldepth: int | None = None
    eval: Evaluation
    first_move: MoveInfo
    steps: list[Step] = Field(min_length=1)

    @model_validator(mode="after")
    def _first_move_matches_pv(self) -> "Candidate":
        if self.steps[0].move.uci != self.first_move.uci:
            raise ValueError("first_move phải trùng nước đầu tiên của PV")
        return self


class EngineMeta(_Model):
    name: str  # từ UCI "id name", vd "Stockfish 16"
    depth_limit: int
    multipv: int
    threads: int
    hash_mb: int


class InputInfo(Evidence):
    fen_original: str
    fen: str  # đã chuẩn hóa bởi python-chess
    side_to_move: Color
    fullmove_number: int


class Meta(_Model):
    movetrace_version: str
    chess_library_version: str
    engine: EngineMeta


def _check_delta_matches_step(d: "DeltaBase", step: Step) -> None:
    """Delta phải khớp nước đi của step được tham chiếu (UCI/SAN, màu, ô, loại quân)."""
    m = step.move

    def need(ok: bool, what: str) -> None:
        if not ok:
            raise ValueError(f"delta {d.id}: {what} không khớp step {step.id} ({m.uci})")

    if isinstance(d, (PieceMoveEvent, PromotionEvent, CastlingEvent)):
        need(d.uci == m.uci, f"uci '{d.uci}'")
        need(d.san == m.san, f"san '{d.san}'")
        need(d.color == step.mover, f"color '{d.color}'")
    if isinstance(d, PieceMoveEvent):
        need(d.piece == m.piece and (d.from_square, d.to_square) == (m.from_square, m.to_square), "piece/ô đi-đến")
    elif isinstance(d, PromotionEvent):
        need(d.promoted_to == m.promotion and (d.from_square, d.to_square) == (m.from_square, m.to_square), "promotion/ô đi-đến")
    elif isinstance(d, CastlingEvent):
        need(d.king_from == m.from_square and d.king_to == m.to_square, "ô của vua")
    elif isinstance(d, CaptureEvent):
        need((d.from_square, d.square) == (m.from_square, m.to_square) and d.capturing_color == step.mover, "ô/màu quân bắt")
        need(d.captured_piece == step.captured, f"quân bị bắt '{d.captured_piece}'")
    elif isinstance(d, EnPassantEvent):
        need((d.from_square, d.to_square) == (m.from_square, m.to_square) and d.capturing_color == step.mover, "ô/màu quân bắt")
        need(step.captured == "pawn", "quân bị bắt")


def _check_deltas_match_reconstruction(fen: str, step: Step, deltas: list) -> None:
    """Tái dựng delta kỳ vọng từ FEN gốc + nước đầu của best line bằng chính `analyze_move_delta`
    (không có bộ luật cờ thứ hai) rồi so TOÀN BỘ với `deltas`: thiếu / thừa / sai nội dung đều bị từ chối.

    Chỉ chạy khi package có `deltas` (danh sách rỗng = chưa tính delta, vẫn hợp lệ).
    Import cục bộ để tránh vòng lặp import (delta.py import schema.py).
    """
    import chess

    from .delta import DeltaAnalysisError, analyze_move_delta

    try:
        board = chess.Board(fen)
    except ValueError as exc:
        raise ValueError(f"input.fen không parse được, không thể đối chiếu delta: {exc}") from exc
    try:
        move = chess.Move.from_uci(step.move.uci)
        expected_events = analyze_move_delta(board, move, step.id)
    except (ValueError, DeltaAnalysisError) as exc:
        raise ValueError(f"nước {step.move.uci} không hợp lệ trên input.fen; không thể đối chiếu delta: {exc}") from exc
    after = board.copy(stack=False)
    after.push(move)
    if after.fen() != step.fen_after:
        raise ValueError(f"step {step.id}: fen_after không khớp position tái dựng từ input.fen và nước {step.move.uci}")

    expected = {e.id: e.model_dump() for e in expected_events}
    actual = {d.id: d.model_dump() for d in deltas}  # id đã được kiểm duy nhất
    missing, extra = sorted(expected.keys() - actual.keys()), sorted(actual.keys() - expected.keys())
    if missing:
        raise ValueError(f"thiếu delta event so với tái dựng từ FEN gốc và nước đầu tiên: {missing}")
    if extra:
        raise ValueError(f"thừa delta event không có trong tái dựng từ FEN gốc và nước đầu tiên: {extra}")
    for eid, exp in expected.items():
        act = actual[eid]
        diffs = [f"{k}: có {act.get(k)!r}, kỳ vọng {exp.get(k)!r}" for k in exp if act.get(k) != exp[k]]
        if diffs:
            raise ValueError(f"delta {eid} không khớp tái dựng: " + "; ".join(diffs))


class EvidencePackage(_Model):
    schema_version: Literal["0.1-proposed", "0.2-proposed"] = SCHEMA_VERSION
    meta: Meta
    input: InputInfo
    candidates: list[Candidate] = Field(min_length=1)
    best_line_id: str
    deltas: list[DeltaEvent] = Field(default_factory=list)  # Phase 3: chỉ nước đầu của PV #1
    limitations: list[str] = Field(default_factory=list)

    @field_validator("schema_version", mode="before")
    @classmethod
    def _supported_version(cls, v: object) -> object:
        if not isinstance(v, str) or v not in SUPPORTED_SCHEMA_VERSIONS:
            raise ValueError(f"schema_version không được hỗ trợ: {v!r}; chỉ hỗ trợ {list(SUPPORTED_SCHEMA_VERSIONS)}")
        return v  # không tự nâng version khi đọc package cũ

    def all_evidence(self) -> list[Evidence]:
        """Input + candidates + steps (giữ nguyên hành vi Phase 2)."""
        items: list[Evidence] = [self.input]
        for cand in self.candidates:
            items.append(cand)
            items.extend(cand.steps)
        return items

    def all_records(self) -> list[Evidence]:
        """Mọi bản ghi có id, gồm cả delta events."""
        return [*self.all_evidence(), *self.deltas]

    @model_validator(mode="after")
    def _check_ids_and_best_line(self) -> "EvidencePackage":
        ids = [e.id for e in self.all_records()]
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        if dupes:
            raise ValueError(f"evidence id bị trùng: {dupes}")
        if self.best_line_id not in {c.id for c in self.candidates}:
            raise ValueError("best_line_id không trỏ tới candidate nào")
        if self.deltas and self.schema_version == "0.1-proposed":
            raise ValueError("schema_version 0.1-proposed không có `deltas`; dùng 0.2-proposed")
        steps_by_id = {st.id: st for c in self.candidates for st in c.steps}
        first_step = self.best_line.steps[0]  # delta chỉ được mô tả nước đầu tiên của best line (PV #1)
        id_set = set(ids)
        for d in self.deltas:
            if d.step_ref not in steps_by_id:
                raise ValueError(f"delta {d.id}: step_ref '{d.step_ref}' không tồn tại")
            if d.step_ref != first_step.id:
                raise ValueError(
                    f"delta {d.id}: step_ref '{d.step_ref}' không phải nước đầu tiên của best line "
                    f"'{self.best_line_id}' (chỉ được phép '{first_step.id}')"
                )
            _check_delta_matches_step(d, first_step)
            if isinstance(d, MaterialChangeEvent):
                missing = [r for r in d.derived_from if r not in id_set]
                if missing:
                    raise ValueError(f"delta {d.id}: derived_from trỏ tới id không tồn tại: {missing}")
        if self.deltas:
            _check_deltas_match_reconstruction(self.input.fen, first_step, self.deltas)
        return self

    @property
    def best_line(self) -> Candidate:
        return next(c for c in self.candidates if c.id == self.best_line_id)

    @property
    def best_move(self) -> MoveInfo:
        """Nước tốt nhất = nước đầu của PV được chọn (một nguồn duy nhất)."""
        return self.best_line.first_move

    def to_json(self, indent: int | None = 2) -> str:
        return self.model_dump_json(indent=indent)

    @classmethod
    def from_json(cls, data: str) -> "EvidencePackage":
        return cls.model_validate_json(data)
