"""Danh mục bản ghi nguồn cho Evidence (Phase 5) - MỘT nơi duy nhất biết cấu trúc nguồn.

`build_source_index` dùng chung cho Claim Builder và `validate_bundle`: Evidence hợp lệ chỉ khi bằng
đúng bản ghi nguồn tương ứng (payload nguyên văn). Các nhãn `evidence_type`, `category`, `applies_to` sinh cơ học
từ LOẠI NGUỒN (không phải ngữ nghĩa Claim).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .explain_schema import CATEGORY_BY_SOURCE, CONTRACT_LIMITATIONS, CandidateEntry, PositionRef
from .feature_schema import FeatureReport
from .schema import EvidencePackage

# Loại event Phase 3 theo phạm vi thời gian (nguồn, không phải Claim): chuyển động/bắt quân = nước đi; còn lại = chuyển đổi.
_MOVE_EVENTS = {"piece_move", "promotion", "castling", "capture", "en_passant"}


@dataclass(frozen=True)
class CandidateSources:
    """Dữ liệu nguồn riêng của một candidate: delta Phase 3 và FeatureReport Phase 4 của chính step đầu của nó."""

    deltas: list = field(default_factory=list)
    feature_report: FeatureReport | None = None


@dataclass(frozen=True)
class SourceRecord:
    evidence_type: str
    source: str
    confidence: str
    applies_to: str
    payload: dict

    @property
    def category(self) -> str:
        return CATEGORY_BY_SOURCE[self.source]


def sources_for_best_line(package: EvidencePackage, report: FeatureReport) -> dict[str, CandidateSources]:
    """Phase 5: chỉ candidate PV #1 (best_line_id). Delta Phase 3 trong package thuộc đúng candidate này."""
    return {package.best_line_id: CandidateSources(deltas=list(package.deltas), feature_report=report)}


def candidate_entry(package: EvidencePackage, candidate_id: str) -> CandidateEntry:
    cand = next(c for c in package.candidates if c.id == candidate_id)
    step = cand.steps[0]  # Phase 5: chỉ step đầu
    return CandidateEntry(
        candidate_id=cand.id,
        rank=cand.rank,
        step_ref=step.id,
        move_uci=step.move.uci,
        san=step.move.san,
        mover=step.mover,
        position_before=PositionRef(position_ref=f"{step.id}.before", fen=package.input.fen),
        position_after=PositionRef(position_ref=f"{step.id}.after", fen=step.fen_after),
    )


def _dump(model) -> dict:
    return model.model_dump(mode="json")


def build_source_index(
    package: EvidencePackage, sources: dict[str, CandidateSources]
) -> tuple[dict[str, CandidateEntry], dict[tuple[str, str], SourceRecord]]:
    """(candidate_id -> CandidateEntry, (candidate_id, source_ref) -> SourceRecord).

    Delta/FeatureReport chỉ vào danh mục nếu liên kết đúng step và hai position của candidate;
    nếu không, các bản ghi đó không tồn tại trong danh mục (Evidence tham chiếu chúng sẽ bị từ chối).
    """
    known = {c.id for c in package.candidates}
    entries: dict[str, CandidateEntry] = {}
    index: dict[tuple[str, str], SourceRecord] = {}
    for cid, src in sources.items():
        if cid not in known:
            raise ValueError(f"candidate '{cid}' không có trong EvidencePackage")
        entry = candidate_entry(package, cid)
        entries[cid] = entry
        cand = next(c for c in package.candidates if c.id == cid)
        step = cand.steps[0]

        def put(ref: str, rec: SourceRecord) -> None:
            index[(cid, ref)] = rec

        put(step.id, SourceRecord("move_made", "rules", step.confidence, "move", _dump(step)))
        for d in src.deltas:
            if d.step_ref == step.id:
                scope = "move" if d.event_type in _MOVE_EVENTS else "transition"
                put(d.id, SourceRecord(d.event_type, "rules", d.confidence, scope, _dump(d)))
        rep = src.feature_report
        if (
            rep is not None
            and rep.step_ref == step.id
            and rep.move_uci == step.move.uci
            and rep.before.fen == entry.position_before.fen
            and rep.after.fen == entry.position_after.fen
        ):
            for fd in rep.deltas:
                put(fd.id, SourceRecord(fd.feature, "rules", fd.confidence, "transition", _dump(fd)))
        put(f"{cid}.eval", SourceRecord("engine.eval", "engine", cand.confidence, "position_before", _dump(cand.eval)))
        put(f"{cid}.depth", SourceRecord("engine.depth", "engine", cand.confidence, "position_before", {"depth": cand.depth, "seldepth": cand.seldepth}))
        for key in CONTRACT_LIMITATIONS:
            put(f"contract.{key}", SourceRecord(f"limitation.{key}", "contract", "exact", "scope", {"key": key}))
    return entries, index
