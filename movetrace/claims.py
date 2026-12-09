"""Claim Builder (Phase 5): Evidence từ danh mục nguồn + Claim tham chiếu Evidence.

Builder CHỌN nội dung (trình bày), không kiểm chứng và không thêm dữ kiện: Evidence = bản ghi nguồn nguyên văn,
Claim chỉ chứa tham chiếu. Chỉ tạo Evidence cho những Claim được chọn.
Thứ tự chọn chỉ phục vụ trình bày; KHÔNG phản ánh mức độ quan trọng chiến thuật/chiến lược.
"""

from __future__ import annotations

from .explain_schema import (
    CONTRACT_LIMITATIONS,
    CandidateEntry,
    Claim,
    ClaimTemporal,
    EvidenceItem,
    EvidenceTemporal,
    ExplainBundle,
)
from .explain_sources import CandidateSources, SourceRecord, build_source_index
from .schema import EvidencePackage

SPECIAL_MOVE_EVENTS = ("capture", "en_passant", "promotion", "castling")
# Feature delta được chọn (thứ tự trình bày). piece_activity chỉ cho bên vừa đi (xem _select).
SELECTED_FEATURES = (
    "material.value",
    "king_safety.in_check",
    "mobility.legal_moves",
    "pawn_structure.passed_pawns",
    "pawn_structure.isolated_pawns",
    "pawn_structure.doubled_pawns",
    "pawn_structure.connected_pawns",
    "attack_map.attacker_counts",
    "defense_map.defender_counts",
    "piece_activity.pieces",
    "king_safety.legal_escape_squares",
)


def _select(cid: str, entry: CandidateEntry, recs: dict[str, SourceRecord]) -> list[str]:
    refs = [entry.step_ref]  # move_made
    for etype in (*SPECIAL_MOVE_EVENTS, "material_change"):
        refs += [r for r, rec in recs.items() if rec.evidence_type == etype]
    for feature in SELECTED_FEATURES:
        for color in ("white", "black"):
            if feature == "piece_activity.pieces" and color != entry.mover:
                continue
            ref = f"FD.{color}.{feature}"
            if ref in recs:
                refs.append(ref)
    refs += [f"{cid}.eval", f"{cid}.depth"]
    refs += [f"contract.{k}" for k in CONTRACT_LIMITATIONS]
    return refs


def build_evidence_and_claims(package: EvidencePackage, sources: dict[str, CandidateSources]) -> ExplainBundle:
    """Bundle chưa validate và chưa có explanations (validations/explanations rỗng)."""
    entries, index = build_source_index(package, sources)
    evidence: list[EvidenceItem] = []
    claims: list[Claim] = []
    for cid, entry in entries.items():
        recs = {ref: rec for (c, ref), rec in index.items() if c == cid}
        ident = dict(
            step_ref=entry.step_ref,
            move_uci=entry.move_uci,
            position_before_ref=entry.position_before.position_ref,
            position_after_ref=entry.position_after.position_ref,
        )
        for ref in _select(cid, entry, recs):
            rec = recs.get(ref)
            if rec is None:  # nguồn không có (vd. feature không đổi): không tạo Evidence/Claim
                continue
            ev = EvidenceItem(
                evidence_id=f"E:{cid}:{ref}",
                candidate_id=cid,
                evidence_type=rec.evidence_type,
                category=rec.category,
                source=rec.source,
                confidence=rec.confidence,
                source_ref=ref,
                temporal=EvidenceTemporal(**ident, applies_to=rec.applies_to),
                payload=rec.payload,
            )
            evidence.append(ev)
            claims.append(
                Claim(
                    claim_id=f"C:{cid}:{ref}",
                    candidate_id=cid,
                    claim_type=ev.evidence_type,
                    temporal=ClaimTemporal(**ident, describes=ev.temporal.applies_to),
                    evidence_refs=[ev.evidence_id],
                )
            )
    return ExplainBundle(candidates=list(entries.values()), evidence=evidence, claims=claims)
