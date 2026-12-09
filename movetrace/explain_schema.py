"""Schema của Explanation pipeline (Phase 5): Candidate -> Evidence -> Claim -> Explanation.

Nguyên tắc (Technical Design v3):
- Dữ kiện CHỈ nằm trong Evidence (payload = bản ghi nguồn nguyên văn). Claim chỉ là tham chiếu.
- Mọi Evidence/Claim gắn `candidate_id` và temporal context (step_ref, move_uci, position_before/after).
- Chỉ ba category: fact, engine_evaluation, limitation. Không interpretation / nhân quả / motif.
Không đổi EvidencePackage (0.2-proposed) và FeatureReport (0.1-proposed).
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field, JsonValue, model_validator

from .feature_schema import FeatureReport, MoveTraceOutput
from .schema import Color, EvidencePackage, _Model

EXPLAIN_OUTPUT_VERSION = "0.2-proposed"

Category = Literal["fact", "engine_evaluation", "limitation"]
EvidenceSource = Literal["engine", "rules", "contract"]
Scope = Literal["move", "position_before", "transition", "scope"]

CATEGORY_BY_SOURCE: dict[str, str] = {"engine": "engine_evaluation", "rules": "fact", "contract": "limitation"}
CONTRACT_LIMITATIONS = ("ordering_not_importance", "descriptive_only", "no_reason_for_engine_choice", "first_move_only")


class PositionRef(_Model):
    position_ref: str  # "<step_ref>.before" | "<step_ref>.after"
    fen: str


class CandidateEntry(_Model):
    """Ngữ cảnh gốc của một candidate: nước đầu (step) và hai position trước/sau."""

    candidate_id: str
    rank: int = Field(ge=1)
    step_ref: str
    move_uci: str
    san: str
    mover: Color
    position_before: PositionRef
    position_after: PositionRef


class Temporal(_Model):
    """Định danh thời gian: phải bằng của candidate."""

    step_ref: str
    move_uci: str
    position_before_ref: str
    position_after_ref: str


class EvidenceTemporal(Temporal):
    applies_to: Scope


class ClaimTemporal(Temporal):
    describes: Scope


class EvidenceItem(_Model):
    evidence_id: str = Field(min_length=1)
    candidate_id: str
    evidence_type: str
    category: Category
    source: EvidenceSource
    confidence: Literal["exact", "engine"]
    source_ref: str
    temporal: EvidenceTemporal
    payload: dict[str, JsonValue]  # bản ghi nguồn nguyên văn

    @model_validator(mode="after")
    def _category_matches_source(self) -> "EvidenceItem":
        if CATEGORY_BY_SOURCE[self.source] != self.category:
            raise ValueError(f"evidence {self.evidence_id}: category '{self.category}' không khớp source '{self.source}'")
        return self


class Claim(_Model):
    """Tham chiếu tới Evidence. KHÔNG chứa dữ kiện."""

    claim_id: str = Field(min_length=1)
    candidate_id: str
    claim_type: str
    temporal: ClaimTemporal
    evidence_refs: list[str] = Field(min_length=1)  # phần tử đầu = evidence chính


class ClaimValidation(_Model):
    claim_id: str
    status: Literal["valid", "rejected"]
    reasons: list[str] = Field(default_factory=list)


class Segment(_Model):
    segment_id: str
    kind: Category
    text: str
    claim_ids: list[str] = Field(min_length=1)


class Explanation(_Model):
    candidate_id: str
    language: Literal["vi"] = "vi"
    segments: list[Segment]


class ExplainBundle(_Model):
    candidates: list[CandidateEntry] = Field(min_length=1)
    evidence: list[EvidenceItem]
    claims: list[Claim]
    validations: list[ClaimValidation] = Field(default_factory=list)
    explanations: list[Explanation] = Field(default_factory=list)


class ExplainOutput(_Model):
    """Output `--explain --json`: Evidence Package + FeatureReport (không đổi) + explain_bundle."""

    output_version: Literal["0.2-proposed"] = EXPLAIN_OUTPUT_VERSION
    evidence_package: EvidencePackage
    feature_report: FeatureReport
    explain_bundle: ExplainBundle

    @model_validator(mode="after")
    def _validate_all(self) -> "ExplainOutput":
        from .claim_validator import BundleValidationError, validate_bundle
        from .explain_sources import sources_for_best_line

        MoveTraceOutput(evidence_package=self.evidence_package, feature_report=self.feature_report)  # liên kết FEN/nước
        try:
            results = validate_bundle(
                self.explain_bundle, self.evidence_package, sources_for_best_line(self.evidence_package, self.feature_report)
            )
        except BundleValidationError as exc:
            raise ValueError(f"explain_bundle không hợp lệ: {exc}") from exc
        if [r.model_dump() for r in results] != [v.model_dump() for v in self.explain_bundle.validations]:
            raise ValueError("explain_bundle.validations không khớp kết quả validate_bundle")
        return self

    def to_json(self, indent: int | None = 2) -> str:
        return self.model_dump_json(indent=indent)

    @classmethod
    def from_json(cls, data: str) -> "ExplainOutput":
        return cls.model_validate_json(data)
