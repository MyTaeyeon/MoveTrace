"""validate_bundle (Phase 5): bất biến CHUNG của ExplainBundle, không có quy tắc riêng theo loại Claim.

Hai mức lỗi:
- Cấu trúc bundle (ID trùng, candidate/evidence sai nguồn/thời gian, explanation trỏ claim không hợp lệ):
  ném `BundleValidationError`.
- Từng Claim: trả `ClaimValidation(status="rejected", reasons=...)`; Claim bị từ chối không được vào Explanation.
"""

from __future__ import annotations

import chess

from .errors import MoveTraceError
from .explain_schema import ClaimValidation, ExplainBundle
from .explain_sources import CandidateSources, build_source_index
from .schema import EvidencePackage


class BundleValidationError(MoveTraceError):
    """ExplainBundle sai cấu trúc / không khớp nguồn."""


def _dupes(ids: list[str]) -> list[str]:
    return sorted({i for i in ids if ids.count(i) > 1})


def _need(ok: bool, msg: str) -> None:
    if not ok:
        raise BundleValidationError(msg)


def _identity(t) -> tuple:
    return (t.step_ref, t.move_uci, t.position_before_ref, t.position_after_ref)


def validate_bundle(
    bundle: ExplainBundle, package: EvidencePackage, sources: dict[str, CandidateSources]
) -> list[ClaimValidation]:
    """Kiểm bundle theo nguồn (package + delta/report của từng candidate). Trả kết quả cho từng Claim (theo thứ tự)."""
    try:
        entries, index = build_source_index(package, sources)
    except ValueError as exc:
        raise BundleValidationError(str(exc)) from exc

    # 1-2. ID duy nhất; (candidate, source_ref) duy nhất
    for name, ids in (
        ("candidate_id", [c.candidate_id for c in bundle.candidates]),
        ("evidence_id", [e.evidence_id for e in bundle.evidence]),
        ("claim_id", [c.claim_id for c in bundle.claims]),
        ("segment_id", [s.segment_id for x in bundle.explanations for s in x.segments]),
    ):
        _need(not _dupes(ids), f"{name} bị trùng: {_dupes(ids)}")
    refs = [f"{e.candidate_id}|{e.source_ref}" for e in bundle.evidence]
    _need(not _dupes(refs), f"source_ref bị trùng trong cùng candidate: {_dupes(refs)}")

    # 3. Candidate khớp package; step/move/position nhất quán và nước đi tái hiện đúng position sau
    cand_ids = set()
    for c in bundle.candidates:
        exp = entries.get(c.candidate_id)
        _need(exp is not None, f"candidate '{c.candidate_id}' không có trong nguồn")
        _need(c == exp, f"candidate '{c.candidate_id}' không khớp EvidencePackage (step/move/position)")
        board = chess.Board(c.position_before.fen)
        try:
            board.push(chess.Move.from_uci(c.move_uci))
        except ValueError as exc:
            raise BundleValidationError(f"candidate '{c.candidate_id}': nước {c.move_uci} không hợp lệ trên position_before") from exc
        _need(board.fen() == c.position_after.fen, f"candidate '{c.candidate_id}': position_after không phải kết quả của {c.move_uci}")
        cand_ids.add(c.candidate_id)

    # 4. Evidence = đúng bản ghi nguồn (payload nguyên văn + nhãn) + temporal bằng candidate
    ev_by_id = {}
    for e in bundle.evidence:
        _need(e.candidate_id in cand_ids, f"evidence {e.evidence_id}: candidate_id '{e.candidate_id}' không hợp lệ")
        rec = index.get((e.candidate_id, e.source_ref))
        _need(rec is not None, f"evidence {e.evidence_id}: source_ref '{e.source_ref}' không tồn tại cho candidate {e.candidate_id}")
        ent = entries[e.candidate_id]
        want = dict(
            candidate_id=e.candidate_id,
            evidence_type=rec.evidence_type,
            category=rec.category,
            source=rec.source,
            confidence=rec.confidence,
            source_ref=e.source_ref,
            temporal=dict(
                step_ref=ent.step_ref,
                move_uci=ent.move_uci,
                position_before_ref=ent.position_before.position_ref,
                position_after_ref=ent.position_after.position_ref,
                applies_to=rec.applies_to,
            ),
            payload=rec.payload,
        )
        got = e.model_dump(mode="json", exclude={"evidence_id"})
        bad = sorted(k for k in want if got[k] != want[k])
        _need(not bad, f"evidence {e.evidence_id} không khớp bản ghi nguồn ở: {bad}")
        ev_by_id[e.evidence_id] = e

    # 5. Claim (từng Claim: đánh dấu rejected, không ném lỗi)
    results: list[ClaimValidation] = []
    seen: set[tuple] = set()
    for c in bundle.claims:
        why: list[str] = []
        ent = entries.get(c.candidate_id) if c.candidate_id in cand_ids else None
        if ent is None:
            why.append(f"candidate_id '{c.candidate_id}' không hợp lệ")
        elif _identity(c.temporal) != (
            ent.step_ref, ent.move_uci, ent.position_before.position_ref, ent.position_after.position_ref
        ):
            why.append("temporal (step_ref/move_uci/position) không khớp candidate")
        evs = []
        for r in c.evidence_refs:
            e = ev_by_id.get(r)
            if e is None:
                why.append(f"evidence_ref '{r}' không tồn tại")
            elif e.candidate_id != c.candidate_id:
                why.append(f"evidence '{r}' thuộc candidate '{e.candidate_id}', không phải '{c.candidate_id}'")
            else:
                evs.append(e)
        if evs:
            if any(e.temporal.applies_to != c.temporal.describes for e in evs):
                why.append("describes không khớp applies_to của evidence")
            if len({e.category for e in evs}) > 1:
                why.append("evidence_refs trộn nhiều category")
            if c.claim_type != evs[0].evidence_type:
                why.append(f"claim_type '{c.claim_type}' khác evidence_type '{evs[0].evidence_type}' của evidence chính")
        key = (c.candidate_id, c.claim_type, tuple(c.evidence_refs))
        if key in seen:
            why.append("Claim trùng (cùng candidate, claim_type, evidence_refs)")
        seen.add(key)
        results.append(ClaimValidation(claim_id=c.claim_id, status="rejected" if why else "valid", reasons=why))

    # 6. Explanation: chỉ trỏ Claim tồn tại và valid, đúng candidate, kind = category của evidence
    status = {r.claim_id: r.status for r in results}
    claim_by_id = {c.claim_id: c for c in bundle.claims}
    for x in bundle.explanations:
        _need(x.candidate_id in cand_ids, f"explanation: candidate_id '{x.candidate_id}' không hợp lệ")
        for s in x.segments:
            for cid in s.claim_ids:
                _need(cid in claim_by_id, f"segment {s.segment_id}: claim '{cid}' không tồn tại")
                _need(status[cid] == "valid", f"segment {s.segment_id}: claim '{cid}' bị từ chối")
                cl = claim_by_id[cid]
                _need(cl.candidate_id == x.candidate_id, f"segment {s.segment_id}: claim '{cid}' thuộc candidate khác")
                cats = {ev_by_id[r].category for r in cl.evidence_refs}
                _need(cats == {s.kind}, f"segment {s.segment_id}: kind '{s.kind}' không khớp category {sorted(cats)} của claim '{cid}'")
    return results
