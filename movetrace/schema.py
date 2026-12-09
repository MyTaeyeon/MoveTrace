"""Evidence Schema (Pydantic v2) - xem docs/technical-design.md §8.

Nguyên tắc: chỉ chứa dữ kiện đã tính được, mỗi bản ghi có id/source/confidence,
không chứa kết luận. Delta/tactics/claims chưa có ở Phase 2 (sẽ thêm trường mới, tương thích ngược).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION = "0.1-proposed"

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


class EvidencePackage(_Model):
    schema_version: str = SCHEMA_VERSION
    meta: Meta
    input: InputInfo
    candidates: list[Candidate] = Field(min_length=1)
    best_line_id: str
    limitations: list[str] = Field(default_factory=list)

    def all_evidence(self) -> list[Evidence]:
        items: list[Evidence] = [self.input]
        for cand in self.candidates:
            items.append(cand)
            items.extend(cand.steps)
        return items

    @model_validator(mode="after")
    def _check_ids_and_best_line(self) -> "EvidencePackage":
        ids = [e.id for e in self.all_evidence()]
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        if dupes:
            raise ValueError(f"evidence id bị trùng: {dupes}")
        if self.best_line_id not in {c.id for c in self.candidates}:
            raise ValueError("best_line_id không trỏ tới candidate nào")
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
