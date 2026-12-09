"""Schema của Position Feature Analyzer (Phase 4): Feature Snapshot, Feature Delta, FeatureReport.

Mọi giá trị là SỐ LIỆU tính bằng luật cờ (python-chess) theo định nghĩa trong `features.FEATURE_DEFINITIONS`;
không có điểm tổng hợp, không có nhận định tốt/xấu. Số nguyên / tập ô / mapping, không dùng float.

`FeatureReport` tự kiểm: khi được dựng/đọc lại, snapshot và delta được TÁI TÍNH từ `before.fen` + `move_uci`
và phải khớp từng trường (cùng cách Phase 3 bảo vệ `deltas`). Không đổi `EvidencePackage` (giữ nguyên 0.2-proposed).
"""

from __future__ import annotations

from typing import Annotated, Literal, Union

from pydantic import Field, JsonValue, model_validator

from .schema import Color, Evidence, EvidencePackage, PieceName, _Model

REPORT_VERSION = "0.1-proposed"
DEFINITIONS_VERSION = "features-defs-0.1"

Availability = Literal["available", "unavailable"]
MobilityBasis = Literal["side_to_move", "hypothetical_turn_flipped"]


class PositionStatus(_Model):
    is_check: bool  # bên đang đến lượt bị chiếu
    is_checkmate: bool
    is_stalemate: bool


class MaterialCounts(_Model):
    pawn: int = Field(ge=0)
    knight: int = Field(ge=0)
    bishop: int = Field(ge=0)
    rook: int = Field(ge=0)
    queen: int = Field(ge=0)


class MaterialFeatures(_Model):
    counts: MaterialCounts  # không có vua
    value: int  # tổng theo bảng giá trị cố định P1 N3 B3 R5 Q9 (vua không tính)


class MobilityFeatures(_Model):
    status: Availability
    unavailable_reason: str | None = None
    basis: MobilityBasis
    legal_moves: int | None = Field(default=None, ge=0)


class AttackMap(_Model):
    squares: list[str]  # ô bị ít nhất một quân của bên này tấn công (xếp theo a1..h8)
    count: int
    attacker_counts: dict[str, int]  # ô -> số quân của bên này tấn công ô đó


class DefenseMap(_Model):
    defended_squares: list[str]  # ô có quân CÙNG MÀU bị ít nhất một quân khác cùng màu tấn công
    count: int
    defender_counts: dict[str, int]  # ô -> số quân cùng màu bảo vệ quân đứng ở đó


class PieceActivityEntry(_Model):
    color: Color
    piece: PieceName
    on_standard_initial_square: bool  # đang đứng trên ô xuất phát chuẩn của loại quân này (KHÔNG hàm ý chưa phát triển)
    attacked_squares: list[str]
    attacked_count: int


class PawnStructure(_Model):
    passed_pawns: list[str]
    isolated_pawns: list[str]
    doubled_pawns: list[str]
    connected_pawns: list[str]  # hợp của phalanx, supported, defending
    phalanx_pawns: list[str]
    supported_pawns: list[str]
    defending_pawns: list[str]


class KingSafety(_Model):
    """Chỉ các chỉ số thành phần; KHÔNG có điểm an toàn vua và không có kết luận."""

    status: Availability
    unavailable_reason: str | None = None
    king_square: str | None = None
    in_check: bool | None = None
    zone_squares: list[str] | None = None
    zone_attackers: list[str] | None = None  # ô của quân đối phương có ô tấn công nằm trong zone
    zone_attacked_squares: list[str] | None = None  # ô zone bị đối phương tấn công
    escape_basis: MobilityBasis | None = None
    legal_escape_squares: list[str] | None = None


class SideFeatures(_Model):
    color: Color
    material: MaterialFeatures
    mobility: MobilityFeatures
    attack_map: AttackMap
    defense_map: DefenseMap
    piece_activity: dict[str, PieceActivityEntry]  # khoá = ô của quân
    pawn_structure: PawnStructure
    king_safety: KingSafety


class FeatureSnapshot(Evidence):
    source: Literal["rules"] = "rules"
    confidence: Literal["exact"] = "exact"
    role: Literal["before", "after"]
    definitions_version: str
    fen: str
    side_to_move: Color
    position_status: PositionStatus
    white: SideFeatures
    black: SideFeatures


# --- Feature delta -------------------------------------------------------------------------------
class _DeltaBase(Evidence):
    source: Literal["rules"] = "rules"
    confidence: Literal["exact"] = "exact"
    feature: str  # tên feature ổn định, vd "material.value"
    color: Color
    definitions_version: str
    before_ref: str  # id feature trong snapshot trước, vd "FS.before.white.material.value"
    after_ref: str
    basis_before: str | None = None  # cơ sở tính (mobility/escape): side_to_move | hypothetical_turn_flipped
    basis_after: str | None = None


class ScalarFeatureDelta(_DeltaBase):
    kind: Literal["scalar"] = "scalar"
    before: int | bool | str | None
    after: int | bool | str | None
    change: int | None = None  # after - before, chỉ khi cả hai là số nguyên (không phải bool)


class SetFeatureDelta(_DeltaBase):
    kind: Literal["set"] = "set"
    before: list[str] | None
    after: list[str] | None
    added: list[str] | None = None  # chỉ khi cả hai phía tính được
    removed: list[str] | None = None
    count_before: int | None = None
    count_after: int | None = None


class MappingChange(_Model):
    key: str  # ô
    before: JsonValue  # None = không có ở snapshot trước
    after: JsonValue  # None = không có ở snapshot sau
    change: int | None = None  # chỉ khi cả hai là số nguyên


class MappingFeatureDelta(_DeltaBase):
    kind: Literal["mapping"] = "mapping"
    before: dict[str, JsonValue]
    after: dict[str, JsonValue]
    changes: list[MappingChange] = Field(min_length=1)
    count_before: int
    count_after: int


FeatureDelta = Annotated[
    Union[ScalarFeatureDelta, SetFeatureDelta, MappingFeatureDelta], Field(discriminator="kind")
]


class FeatureReport(_Model):
    report_version: Literal["0.1-proposed"] = REPORT_VERSION
    definitions_version: str = DEFINITIONS_VERSION
    step_ref: str  # id Step (nước đầu của best line) mà report mô tả
    move_uci: str
    before: FeatureSnapshot
    after: FeatureSnapshot
    deltas: list[FeatureDelta]
    limitations: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_against_recomputation(self) -> "FeatureReport":
        from .features import FeatureAnalysisError, compute_report_parts  # tránh import vòng

        try:
            e_before, e_after, e_deltas = compute_report_parts(self.before.fen, self.move_uci)
        except FeatureAnalysisError as exc:
            raise ValueError(f"không tái tính được feature từ before.fen + move_uci: {exc}") from exc
        if self.definitions_version != DEFINITIONS_VERSION:
            raise ValueError("definitions_version không được hỗ trợ")
        for name, exp in (("before", e_before), ("after", e_after)):
            if getattr(self, name).model_dump() != exp.model_dump():
                raise ValueError(f"snapshot '{name}' không khớp tái tính từ before.fen + move_uci")
        ids = [d.id for d in self.deltas]
        if len(ids) != len(set(ids)):
            raise ValueError("feature delta id bị trùng")
        got = [d.model_dump() for d in self.deltas]
        want = [d.model_dump() for d in e_deltas]
        if got != want:
            gi, wi = {d["id"] for d in got}, {d["id"] for d in want}
            raise ValueError(
                f"feature delta không khớp tính từ hai snapshot: thiếu {sorted(wi - gi)}, thừa {sorted(gi - wi)}"
                if gi != wi
                else "feature delta không khớp tính từ hai snapshot: sai nội dung"
            )
        return self


class MoveTraceOutput(_Model):
    """Output mode `--features --json`: Evidence Package (không đổi) + FeatureReport, liên kết bắt buộc."""

    output_version: Literal["0.1-proposed"] = "0.1-proposed"
    evidence_package: EvidencePackage
    feature_report: FeatureReport

    @model_validator(mode="after")
    def _linked(self) -> "MoveTraceOutput":
        pkg, rep = self.evidence_package, self.feature_report
        first = pkg.best_line.steps[0]
        if rep.before.fen != pkg.input.fen:
            raise ValueError("feature_report.before.fen khác evidence_package.input.fen")
        if rep.step_ref != first.id or rep.move_uci != pkg.best_move.uci:
            raise ValueError("feature_report không trỏ tới nước đầu của best line")
        if rep.after.fen != first.fen_after:
            raise ValueError("feature_report.after.fen khác fen_after của step đầu best line")
        return self

    def to_json(self, indent: int | None = 2) -> str:
        return self.model_dump_json(indent=indent)

    @classmethod
    def from_json(cls, data: str) -> "MoveTraceOutput":
        return cls.model_validate_json(data)
