"""Phase 5: Candidate -> Evidence -> Claim -> Explanation (engine giả, không cần Stockfish)."""

import copy
import json

import chess
import chess.engine
import pytest
from pydantic import ValidationError

from movetrace import cli
from movetrace.app import analyze, analyze_with_features, explain, format_text
from movetrace.claim_validator import BundleValidationError, validate_bundle
from movetrace.claims import build_evidence_and_claims
from movetrace.delta import analyze_move_delta
from movetrace.engine import EngineConfig, StockfishAdapter
from movetrace.explain_schema import Claim, EvidenceItem, ExplainBundle, ExplainOutput
from movetrace.explain_sources import CandidateSources, sources_for_best_line
from movetrace.feature_schema import MoveTraceOutput
from movetrace.features import build_feature_report
from movetrace.narrator import LIMITATION_TEXT, NarrationError, TemplateNarrator, check_narration, format_explanation
from movetrace.schema import EvidencePackage

from .conftest import FakeEngine, MATE_IN_1_FEN, START_FEN, info

MATE = chess.engine.PovScore(chess.engine.Mate(1), chess.WHITE)


def run(fen, pv, score=None, multipv=1, extra=None):
    cfg = EngineConfig(depth=10, multipv=multipv)
    infos = [info(fen, pv, score=score, depth=10)] + (extra or [])
    return explain(fen, cfg, adapter=StockfishAdapter(cfg, popen=lambda path, **kw: FakeEngine(infos)))


@pytest.fixture(scope="module")
def mate_out():
    return run(MATE_IN_1_FEN, ["h5f7"], score=MATE)


def parts(out):
    pkg = out.evidence_package
    return pkg, sources_for_best_line(pkg, out.feature_report), out.explain_bundle


def mutate(bundle, fn):
    d = bundle.model_dump(mode="json")
    fn(d)
    return ExplainBundle.model_validate(d)


def bare(b):
    """Bundle chưa có validations/explanations (đầu ra của Claim Builder)."""
    return b.model_copy(update={"validations": [], "explanations": []})


def find(d, key, field, value):
    return next(x for x in d[key] if x[field] == value)


def status(bundle, pkg, src, claim_type):
    res = {r.claim_id: r for r in validate_bundle(bundle, pkg, src)}
    cid = next(c.claim_id for c in bundle.claims if c.claim_type == claim_type)
    return res[cid]


@pytest.fixture(scope="module")
def multi():
    """Hai candidate độc lập (L1, L2) chỉ để kiểm schema; không phải MultiPV thật."""
    cfg = EngineConfig(depth=10, multipv=2)
    infos = [info(START_FEN, ["e2e4", "e7e5"], depth=10, multipv=1), info(START_FEN, ["d2d4", "d7d5"], depth=10, multipv=2)]
    out = explain(START_FEN, cfg, adapter=StockfishAdapter(cfg, popen=lambda path, **kw: FakeEngine(infos)))
    pkg = out.evidence_package
    b = chess.Board(START_FEN)
    src = {
        "L1": CandidateSources(deltas=list(pkg.deltas), feature_report=out.feature_report),
        "L2": CandidateSources(
            deltas=analyze_move_delta(b, chess.Move.from_uci("d2d4"), "L2.S1"),
            feature_report=build_feature_report(START_FEN, "d2d4", "L2.S1"),
        ),
    }
    return pkg, src, build_evidence_and_claims(pkg, src)


# --- Candidate / Evidence ------------------------------------------------------------------------
def test_single_candidate_entry_and_temporal_chain(mate_out):
    pkg, src, bundle = parts(mate_out)
    c = bundle.candidates[0]
    assert (c.candidate_id, c.step_ref, c.move_uci, c.san, c.mover) == ("L1", "L1.S1", "h5f7", "Qxf7#", "white")
    assert c.position_before.position_ref == "L1.S1.before" and c.position_before.fen == pkg.input.fen
    assert c.position_after.position_ref == "L1.S1.after" and c.position_after.fen == pkg.best_line.steps[0].fen_after
    for e in bundle.evidence:
        assert e.candidate_id == "L1" and (e.temporal.step_ref, e.temporal.move_uci) == ("L1.S1", "h5f7")
        assert (e.temporal.position_before_ref, e.temporal.position_after_ref) == ("L1.S1.before", "L1.S1.after")


def test_claim_has_no_payload_and_only_references():
    assert set(Claim.model_fields) == {"claim_id", "candidate_id", "claim_type", "temporal", "evidence_refs"}


def test_evidence_payload_is_verbatim_source_record(mate_out):
    pkg, _, bundle = parts(mate_out)
    by = {e.source_ref: e for e in bundle.evidence}
    assert by["L1.S1"].payload == pkg.best_line.steps[0].model_dump(mode="json")
    assert by["L1.S1.capture"].payload == next(d for d in pkg.deltas if d.id == "L1.S1.capture").model_dump(mode="json")
    assert by["L1.eval"].payload == pkg.best_line.eval.model_dump(mode="json")
    fd = next(d for d in mate_out.feature_report.deltas if d.id == "FD.black.mobility.legal_moves")
    assert by["FD.black.mobility.legal_moves"].payload == fd.model_dump(mode="json")


def test_evidence_labels_are_consistent_from_source(mate_out):
    _, _, bundle = parts(mate_out)
    lab = {e.source_ref: (e.evidence_type, e.category, e.source, e.confidence, e.temporal.applies_to) for e in bundle.evidence}
    assert lab["L1.S1"] == ("move_made", "fact", "rules", "exact", "move")
    assert lab["L1.S1.capture"] == ("capture", "fact", "rules", "exact", "move")
    assert lab["L1.S1.material"] == ("material_change", "fact", "rules", "exact", "transition")
    assert lab["FD.black.mobility.legal_moves"] == ("mobility.legal_moves", "fact", "rules", "exact", "transition")
    assert lab["L1.eval"] == ("engine.eval", "engine_evaluation", "engine", "engine", "position_before")
    assert lab["L1.depth"][0] == "engine.depth"
    assert lab["contract.descriptive_only"] == ("limitation.descriptive_only", "limitation", "contract", "exact", "scope")


def test_source_ref_unique_per_candidate_and_ids_unique(mate_out):
    _, _, bundle = parts(mate_out)
    keys = [(e.candidate_id, e.source_ref) for e in bundle.evidence]
    assert len(keys) == len(set(keys))
    for lst in ([e.evidence_id for e in bundle.evidence], [c.claim_id for c in bundle.claims]):
        assert len(lst) == len(set(lst))


def test_evidence_category_must_match_source():
    with pytest.raises(ValidationError):
        EvidenceItem.model_validate({
            "evidence_id": "x", "candidate_id": "L1", "evidence_type": "t", "category": "fact", "source": "engine",
            "confidence": "engine", "source_ref": "r",
            "temporal": {"step_ref": "s", "move_uci": "m", "position_before_ref": "b", "position_after_ref": "a", "applies_to": "move"},
            "payload": {}})


def test_two_independent_candidates_in_one_bundle(multi):
    pkg, src, bundle = multi
    assert [c.candidate_id for c in bundle.candidates] == ["L1", "L2"]
    ev = {e.evidence_id: e for e in bundle.evidence}
    for cand in ("L1", "L2"):
        mine = [c for c in bundle.claims if c.candidate_id == cand]
        assert mine and all(ev[r].candidate_id == cand for c in mine for r in c.evidence_refs)
        assert {c.temporal.step_ref for c in mine} == {f"{cand}.S1"}
    assert {c.temporal.move_uci for c in bundle.claims if c.candidate_id == "L2"} == {"d2d4"}
    assert all(r.status == "valid" for r in validate_bundle(bundle, pkg, src))
    # cùng source_ref (FD.*) ở hai candidate không xung đột
    dup = [e.source_ref for e in bundle.evidence if e.candidate_id == "L1"]
    assert set(dup) & {e.source_ref for e in bundle.evidence if e.candidate_id == "L2"}


# --- Claim Builder ---------------------------------------------------------------------------
def types(out):
    return {c.claim_type for c in out.explain_bundle.claims}


def test_builder_move_facts_and_capture(mate_out):
    t = types(mate_out)
    assert {"move_made", "capture", "material_change", "material.value", "king_safety.in_check", "mobility.legal_moves"} <= t
    assert "promotion" not in t and "castling" not in t and "en_passant" not in t


def test_builder_no_claims_for_unchanged_or_absent_data():
    out = run(START_FEN, ["e2e4", "e7e5"])
    t = types(out)
    assert "capture" not in t and "material_change" not in t and "material.value" not in t and "king_safety.in_check" not in t
    assert {"move_made", "engine.eval", "engine.depth"} <= t
    assert not any(e.source_ref == "FD.white.material.value" for e in out.explain_bundle.evidence)


@pytest.mark.parametrize(
    "fen,uci,etype",
    [("8/P7/8/8/8/8/k6K/8 w - - 0 1", "a7a8q", "promotion"),
     ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "e1g1", "castling"),
     ("rnbqkbnr/ppp1pppp/8/3pP3/8/8/PPPP1PPP/RNBQKBNR w KQkq d6 0 3", "e5d6", "en_passant"),
     ("1r5k/P7/8/8/8/8/8/K7 w - - 0 1", "a7b8q", "promotion")],
)
def test_builder_special_moves(fen, uci, etype):
    out = run(fen, [uci])
    assert etype in types(out)
    if uci == "a7b8q":
        assert "capture" in types(out)  # bắt-phong cấp = promotion + capture (Phase 3)
    text = format_explanation(out.explain_bundle.explanations)
    assert {"promotion": "phong thành", "castling": "nhập thành", "en_passant": "en passant"}[etype] in text


def test_builder_engine_facts_preserve_cp_and_mate_semantics():
    cp = run(START_FEN, ["e2e4"], score=chess.engine.PovScore(chess.engine.Cp(35), chess.WHITE))
    e = next(e for e in cp.explain_bundle.evidence if e.evidence_type == "engine.eval")
    assert e.payload == {"type": "cp", "value": 35, "pov": "side_to_move", "white_value": 35}
    d = next(e for e in cp.explain_bundle.evidence if e.evidence_type == "engine.depth")
    assert d.payload["depth"] == 10
    neg = run(MATE_IN_1_FEN, ["h5f7"], score=chess.engine.PovScore(chess.engine.Mate(-2), chess.WHITE))
    e = next(e for e in neg.explain_bundle.evidence if e.evidence_type == "engine.eval")
    assert e.payload["type"] == "mate" and e.payload["value"] == -2


def test_builder_piece_activity_only_for_mover(mate_out):
    refs = {e.source_ref for e in mate_out.explain_bundle.evidence}
    assert "FD.white.piece_activity.pieces" in refs and "FD.black.piece_activity.pieces" not in refs


def test_builder_skips_features_when_report_not_linked(mate_out):
    pkg, _, _ = parts(mate_out)
    wrong = build_feature_report(START_FEN, "e2e4", "L1.S1")
    b = build_evidence_and_claims(pkg, {"L1": CandidateSources(deltas=list(pkg.deltas), feature_report=wrong)})
    assert not any(e.source_ref.startswith("FD.") for e in b.evidence)
    assert {"move_made", "capture", "engine.eval"} <= {c.claim_type for c in b.claims}


# --- validate_bundle: bất biến chung ----------------------------------------------------------
def test_valid_bundle_passes_and_all_claims_valid(mate_out):
    pkg, src, bundle = parts(mate_out)
    res = validate_bundle(bundle, pkg, src)
    assert len(res) == len(bundle.claims) and all(r.status == "valid" and r.reasons == [] for r in res)
    assert [r.model_dump() for r in res] == [v.model_dump() for v in bundle.validations]


def test_reject_evidence_payload_changed(mate_out):
    pkg, src, bundle = parts(mate_out)
    def f(d): find(d, "evidence", "source_ref", "FD.black.mobility.legal_moves")["payload"]["after"] = 99
    with pytest.raises(BundleValidationError, match="payload"):
        validate_bundle(mutate(bundle, f), pkg, src)
    def g(d): find(d, "evidence", "source_ref", "L1.eval")["payload"]["value"] = 5
    with pytest.raises(BundleValidationError):
        validate_bundle(mutate(bundle, g), pkg, src)


def test_reject_evidence_label_changed(mate_out):
    pkg, src, bundle = parts(mate_out)
    for field, val in (("evidence_type", "capture"), ("confidence", "engine")):
        def f(d, field=field, val=val): find(d, "evidence", "source_ref", "L1.S1")[field] = val
        with pytest.raises(BundleValidationError):
            validate_bundle(mutate(bundle, f), pkg, src)


def test_reject_nonexistent_source_ref(mate_out):
    pkg, src, bundle = parts(mate_out)
    def f(d): find(d, "evidence", "source_ref", "L1.S1.capture")["source_ref"] = "L1.S1.nope"
    with pytest.raises(BundleValidationError, match="không tồn tại"):
        validate_bundle(mutate(bundle, f), pkg, src)


def test_reject_duplicate_ids(mate_out):
    pkg, src, bundle = parts(mate_out)
    cases = [
        lambda d: d["evidence"][1].update(evidence_id=d["evidence"][0]["evidence_id"]),
        lambda d: d["claims"][1].update(claim_id=d["claims"][0]["claim_id"]),
        lambda d: d["explanations"][0]["segments"][1].update(segment_id=d["explanations"][0]["segments"][0]["segment_id"]),
    ]
    for fn in cases:
        with pytest.raises(BundleValidationError, match="trùng"):
            validate_bundle(mutate(mate_out.explain_bundle, fn), pkg, src)


def test_reject_duplicate_source_ref_in_same_candidate(mate_out):
    pkg, src, bundle = parts(mate_out)
    def f(d):
        dup = copy.deepcopy(find(d, "evidence", "source_ref", "L1.eval"))
        dup["evidence_id"] = "E:L1:dup"
        d["evidence"].append(dup)
    with pytest.raises(BundleValidationError, match="source_ref bị trùng"):
        validate_bundle(mutate(bundle, f), pkg, src)


@pytest.mark.parametrize("field,val", [("candidate_id", "L9"), ("step_ref", "L1.S2"), ("move_uci", "h5h6")])
def test_reject_wrong_candidate_identity(mate_out, field, val):
    pkg, src, bundle = parts(mate_out)
    def f(d): d["candidates"][0][field] = val
    with pytest.raises(BundleValidationError):
        validate_bundle(mutate(bundle, f), pkg, src)


@pytest.mark.parametrize("which", ["position_before", "position_after"])
def test_reject_wrong_position(mate_out, which):
    pkg, src, bundle = parts(mate_out)
    def f(d): d["candidates"][0][which]["fen"] = START_FEN
    with pytest.raises(BundleValidationError):
        validate_bundle(mutate(bundle, f), pkg, src)
    def g(d): d["candidates"][0][which]["position_ref"] = "L1.S1.x"
    with pytest.raises(BundleValidationError):
        validate_bundle(mutate(bundle, g), pkg, src)


@pytest.mark.parametrize("field", ["step_ref", "move_uci", "position_before_ref", "position_after_ref"])
def test_reject_evidence_temporal_mismatch(mate_out, field):
    pkg, src, bundle = parts(mate_out)
    def f(d): find(d, "evidence", "source_ref", "L1.S1.capture")["temporal"][field] = "X"
    with pytest.raises(BundleValidationError):
        validate_bundle(mutate(bundle, f), pkg, src)


def test_reject_evidence_applies_to_changed(mate_out):
    pkg, src, bundle = parts(mate_out)
    def f(d): find(d, "evidence", "source_ref", "L1.eval")["temporal"]["applies_to"] = "transition"
    with pytest.raises(BundleValidationError):
        validate_bundle(mutate(bundle, f), pkg, src)


def test_reject_feature_report_for_other_step_or_position(mate_out):
    pkg, src, bundle = parts(mate_out)
    reports = {
        "other move": build_feature_report(MATE_IN_1_FEN, "h5h6", "L1.S1"),
        "other position": build_feature_report(START_FEN, "e2e4", "L1.S1"),
        "other step_ref": build_feature_report(MATE_IN_1_FEN, "h5f7", "L1.S2"),
    }
    for name, rep in reports.items():
        with pytest.raises(BundleValidationError, match="FD\\."):
            validate_bundle(bundle, pkg, {"L1": CandidateSources(deltas=list(pkg.deltas), feature_report=rep)})


@pytest.mark.parametrize("field", ["step_ref", "move_uci", "position_before_ref", "position_after_ref"])
def test_reject_claim_temporal_mismatch(mate_out, field):
    pkg, src, bundle = parts(mate_out)
    def f(d): find(d, "claims", "claim_type", "capture")["temporal"][field] = "L1.S2" if field == "step_ref" else "X"
    r = status(mutate(bare(bundle), f), pkg, src, "capture")
    assert r.status == "rejected" and "temporal" in r.reasons[0]


def test_reject_claim_unknown_candidate_and_missing_evidence(mate_out):
    pkg, src, bundle = parts(mate_out)
    def f(d): find(d, "claims", "claim_type", "capture")["candidate_id"] = "L9"
    assert status(mutate(bare(bundle), f), pkg, src, "capture").status == "rejected"
    def g(d): find(d, "claims", "claim_type", "capture")["evidence_refs"] = ["E:nope"]
    r = status(mutate(bare(bundle), g), pkg, src, "capture")
    assert r.status == "rejected" and "không tồn tại" in r.reasons[0]


def test_reject_claim_referencing_other_candidate_evidence(multi):
    pkg, src, bundle = multi
    def f(d):
        c = next(x for x in d["claims"] if x["candidate_id"] == "L1" and x["claim_type"] == "engine.eval")
        c["evidence_refs"] = ["E:L2:L2.eval"]
    r = status(mutate(bundle, f), pkg, src, "engine.eval")
    assert r.status == "rejected" and any("thuộc candidate" in x for x in r.reasons)


def test_reject_claim_describes_and_type_and_category_mismatch(mate_out):
    pkg, src, bundle = parts(mate_out)
    def f(d): find(d, "claims", "claim_type", "engine.eval")["temporal"]["describes"] = "move"
    assert "describes" in status(mutate(bare(bundle), f), pkg, src, "engine.eval").reasons[0]
    def g(d): find(d, "claims", "claim_type", "mobility.legal_moves")["claim_type"] = "engine.eval"
    res = validate_bundle(mutate(bare(bundle), g), pkg, src)
    assert any("claim_type" in r for v in res for r in v.reasons)
    def h(d):
        c = find(d, "claims", "claim_type", "capture")
        c["evidence_refs"] = c["evidence_refs"] + ["E:L1:L1.eval"]
    assert any("category" in r or "describes" in r for r in status(mutate(bare(bundle), h), pkg, src, "capture").reasons)


def test_reject_duplicate_claim(mate_out):
    pkg, src, bundle = parts(mate_out)
    def f(d):
        c = copy.deepcopy(find(d, "claims", "claim_type", "capture"))
        c["claim_id"] = "C:dup"
        d["claims"].append(c)
    res = validate_bundle(mutate(bare(bundle), f), pkg, src)
    assert res[-1].status == "rejected" and "trùng" in res[-1].reasons[0]


def test_segment_pointing_to_missing_or_rejected_claim_is_error(mate_out):
    pkg, src, bundle = parts(mate_out)
    def f(d): d["explanations"][0]["segments"][0]["claim_ids"] = ["C:nope"]
    with pytest.raises(BundleValidationError, match="không tồn tại"):
        validate_bundle(mutate(bundle, f), pkg, src)
    def g(d):
        find(d, "claims", "claim_type", "capture")["temporal"]["describes"] = "scope"
    with pytest.raises(BundleValidationError, match="bị từ chối"):
        validate_bundle(mutate(bundle, g), pkg, src)
    def h(d): d["explanations"][0]["segments"][0]["kind"] = "limitation"
    with pytest.raises(BundleValidationError, match="kind"):
        validate_bundle(mutate(bundle, h), pkg, src)


# --- Narrator ----------------------------------------------------------------------------------
def texts(out):
    return " ".join(s.text for x in out.explain_bundle.explanations for s in x.segments)


def test_narrator_vietnamese_traceable_and_checked(mate_out):
    bundle = mate_out.explain_bundle
    x = bundle.explanations[0]
    assert x.language == "vi" and x.candidate_id == "L1"
    assert "Trắng đi hậu từ h5 đến f7 (Qxf7#)" in texts(mate_out)
    assert check_narration(bundle, bundle.explanations) == []
    status_by = {v.claim_id: v.status for v in bundle.validations}
    for s in x.segments:
        assert s.claim_ids and all(status_by[c] == "valid" for c in s.claim_ids)
    assert [s.kind for s in x.segments][-4:] == ["limitation"] * 4


def test_narrator_uses_only_valid_claims(mate_out):
    pkg, src, bundle = parts(mate_out)
    def f(d): find(d, "claims", "claim_type", "mobility.legal_moves")["temporal"]["describes"] = "scope"
    bad = mutate(bare(bundle), f)
    res = validate_bundle(bad, pkg, src)
    rej = {r.claim_id for r in res if r.status == "rejected"}
    assert rej
    ex = TemplateNarrator().narrate(bad, res)
    assert not any(c in rej for x in ex for s in x.segments for c in s.claim_ids)
    t = " ".join(s.text for x in ex for s in x.segments)
    assert "Số nước hợp lệ của Trắng" not in t and "Số nước hợp lệ của Đen" in t  # chỉ Claim bị từ chối biến mất


def test_narrator_evaluation_cp_and_mate_with_pov():
    cp_w = run(START_FEN, ["e2e4"], score=chess.engine.PovScore(chess.engine.Cp(35), chess.WHITE))
    assert "+0.35 theo góc nhìn Trắng" in texts(cp_w)
    black_fen = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
    cp_b = run(black_fen, ["e7e5"], score=chess.engine.PovScore(chess.engine.Cp(35), chess.BLACK))
    assert "-0.35 theo góc nhìn Trắng" in texts(cp_b)  # POV bên đi (Đen) 35 = -35 theo Trắng
    assert "chiếu hết đối thủ sau 1 nước" in texts(run(MATE_IN_1_FEN, ["h5f7"], score=MATE))
    neg = run(MATE_IN_1_FEN, ["h5f7"], score=chess.engine.PovScore(chess.engine.Mate(-3), chess.WHITE))
    t = texts(neg)
    assert "bị chiếu hết sau 3 nước" in t and "+" not in t.split("Theo engine")[1].split(".")[0]
    assert "tính từ thế cờ trước nước đi" in t


def test_narrator_mobility_keeps_basis_before_after(mate_out):
    t = texts(mate_out)
    assert "28 (giả định nếu đến lượt Đen) → 0 (Đen đang đến lượt)" in t
    assert "43 (Trắng đang đến lượt) → 40 (giả định nếu đến lượt Trắng)" in t


def test_narrator_limitations_exact_contract_text(mate_out):
    t = [s.text for s in mate_out.explain_bundle.explanations[0].segments if s.kind == "limitation"]
    assert t == list(LIMITATION_TEXT.values())
    assert "vì sao engine chọn nước này" in t[2]


FENS = [(START_FEN, ["e2e4", "e7e5"]), (MATE_IN_1_FEN, ["h5f7"]), ("8/P7/8/8/8/8/k6K/8 w - - 0 1", ["a7a8q"]),
        ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", ["e1g1"]), ("4k3/8/8/8/8/8/4P3/4K3 w - - 0 1", ["e2e4"]),
        ("rnbqkbnr/ppp1pppp/8/3pP3/8/8/PPPP1PPP/RNBQKBNR w KQkq d6 0 3", ["e5d6"])]


@pytest.mark.parametrize("fen,pv", FENS)
def test_narration_checks_pass_and_no_motif_or_causal_words(fen, pv):
    out = run(fen, pv)
    b = out.explain_bundle
    assert check_narration(b, b.explanations) == []
    low = texts(out).lower()
    for w in ("fork", "ghim", "skewer", "đòn đôi", "chiến thuật", "vì vậy", "do đó", "tốt hơn", "an toàn", "kiểm soát"):
        assert w not in low
    assert texts(out) == texts(run(fen, pv))  # deterministic


def test_check_narration_catches_unsupported_content(mate_out):
    b = mate_out.explain_bundle
    seg = b.explanations[0].segments[0]
    def with_text(t):
        s = seg.model_copy(update={"text": t})
        return [b.explanations[0].model_copy(update={"segments": [s]})]
    assert check_narration(b, with_text(seg.text + " Sau đó Hậu đi Qh7.")) != []          # nước không có trong evidence
    assert check_narration(b, with_text(seg.text + " Đồng thời quân ở c3 bị đe doạ.")) != []  # ô lạ
    assert check_narration(b, with_text(seg.text + " Có 17 quân bị ảnh hưởng.")) != []        # số lạ
    assert check_narration(b, with_text(seg.text + " Đây là một cú fork.")) != []              # motif
    assert check_narration(b, with_text(seg.text + " Vì vậy nước đi này tốt hơn.")) != []     # nhân quả/đánh giá
    assert check_narration(b, with_text(seg.text)) == []


def test_app_raises_when_narrator_output_unsupported(monkeypatch):
    class Bad(TemplateNarrator):
        def narrate(self, bundle, validations):
            ex = super().narrate(bundle, validations)
            ex[0].segments[0].text += " Hậu đi Qh7."
            return ex
    import movetrace.app as app
    monkeypatch.setattr(app, "TemplateNarrator", Bad)
    with pytest.raises(NarrationError):
        run(MATE_IN_1_FEN, ["h5f7"])


# --- JSON / contract -----------------------------------------------------------------------------
def test_output_json_roundtrip_and_envelope(mate_out):
    d = json.loads(mate_out.to_json())
    assert list(d) == ["output_version", "evidence_package", "feature_report", "explain_bundle"] and d["output_version"] == "0.2-proposed"
    assert ExplainOutput.from_json(mate_out.to_json()) == mate_out
    assert EvidencePackage.model_validate(d["evidence_package"]).schema_version == "0.2-proposed"
    assert MoveTraceOutput(evidence_package=mate_out.evidence_package, feature_report=mate_out.feature_report).output_version == "0.1-proposed"


def test_output_json_tamper_is_rejected(mate_out):
    d = json.loads(mate_out.to_json())
    d["explain_bundle"]["evidence"][0]["payload"]["fen_after"] = START_FEN
    with pytest.raises(ValidationError):
        ExplainOutput.model_validate(d)
    d = json.loads(mate_out.to_json())
    d["explain_bundle"]["validations"][0]["status"] = "rejected"
    with pytest.raises(ValidationError):
        ExplainOutput.model_validate(d)


def test_design_v3_json_example_parses_and_validates(mate_out):
    pkg, src, _ = parts(mate_out)
    T = {"step_ref": "L1.S1", "move_uci": "h5f7", "position_before_ref": "L1.S1.before", "position_after_ref": "L1.S1.after"}
    fa = pkg.best_line.steps[0].fen_after
    ex = {
      "candidates": [{"candidate_id": "L1", "rank": 1, "step_ref": "L1.S1", "move_uci": "h5f7", "san": "Qxf7#", "mover": "white",
        "position_before": {"position_ref": "L1.S1.before", "fen": MATE_IN_1_FEN}, "position_after": {"position_ref": "L1.S1.after", "fen": fa}}],
      "evidence": [
        {"evidence_id": "E.L1.move_made", "candidate_id": "L1", "evidence_type": "move_made", "category": "fact", "source": "rules", "confidence": "exact", "source_ref": "L1.S1",
         "temporal": {**T, "applies_to": "move"},
         "payload": {"id": "L1.S1", "source": "rules", "confidence": "exact", "ply": 1, "mover": "white",
                     "move": {"uci": "h5f7", "san": "Qxf7#", "piece": "queen", "from_square": "h5", "to_square": "f7", "promotion": None},
                     "captured": "pawn", "gives_check": True, "is_checkmate": True, "fen_after": fa}},
        {"evidence_id": "E.L1.capture", "candidate_id": "L1", "evidence_type": "capture", "category": "fact", "source": "rules", "confidence": "exact", "source_ref": "L1.S1.capture",
         "temporal": {**T, "applies_to": "move"},
         "payload": {"id": "L1.S1.capture", "source": "rules", "confidence": "exact", "step_ref": "L1.S1", "event_type": "capture",
                     "capturing_color": "white", "capturing_piece": "queen", "from_square": "h5", "square": "f7", "captured_color": "black", "captured_piece": "pawn"}},
        {"evidence_id": "E.L1.mobility.black", "candidate_id": "L1", "evidence_type": "mobility.legal_moves", "category": "fact", "source": "rules", "confidence": "exact", "source_ref": "FD.black.mobility.legal_moves",
         "temporal": {**T, "applies_to": "transition"},
         "payload": {"id": "FD.black.mobility.legal_moves", "source": "rules", "confidence": "exact", "feature": "mobility.legal_moves", "color": "black",
                     "definitions_version": "features-defs-0.1", "before_ref": "FS.before.black.mobility.legal_moves", "after_ref": "FS.after.black.mobility.legal_moves",
                     "basis_before": "hypothetical_turn_flipped", "basis_after": "side_to_move", "kind": "scalar", "before": 28, "after": 0, "change": -28}},
        {"evidence_id": "E.L1.engine.eval", "candidate_id": "L1", "evidence_type": "engine.eval", "category": "engine_evaluation", "source": "engine", "confidence": "engine", "source_ref": "L1.eval",
         "temporal": {**T, "applies_to": "position_before"}, "payload": {"type": "mate", "value": 1, "pov": "side_to_move", "white_value": 1}},
        {"evidence_id": "E.L1.limit.descriptive_only", "candidate_id": "L1", "evidence_type": "limitation.descriptive_only", "category": "limitation", "source": "contract", "confidence": "exact", "source_ref": "contract.descriptive_only",
         "temporal": {**T, "applies_to": "scope"}, "payload": {"key": "descriptive_only"}}],
      "claims": [
        {"claim_id": "C.L1.move_made", "candidate_id": "L1", "claim_type": "move_made", "evidence_refs": ["E.L1.move_made"], "temporal": {**T, "describes": "move"}},
        {"claim_id": "C.L1.capture", "candidate_id": "L1", "claim_type": "capture", "evidence_refs": ["E.L1.capture"], "temporal": {**T, "describes": "move"}},
        {"claim_id": "C.L1.mobility.black", "candidate_id": "L1", "claim_type": "mobility.legal_moves", "evidence_refs": ["E.L1.mobility.black"], "temporal": {**T, "describes": "transition"}},
        {"claim_id": "C.L1.engine.eval", "candidate_id": "L1", "claim_type": "engine.eval", "evidence_refs": ["E.L1.engine.eval"], "temporal": {**T, "describes": "position_before"}},
        {"claim_id": "C.L1.limit.descriptive_only", "candidate_id": "L1", "claim_type": "limitation.descriptive_only", "evidence_refs": ["E.L1.limit.descriptive_only"], "temporal": {**T, "describes": "scope"}}],
      "validations": [{"claim_id": c, "status": "valid", "reasons": []} for c in
                      ("C.L1.move_made", "C.L1.capture", "C.L1.mobility.black", "C.L1.engine.eval", "C.L1.limit.descriptive_only")],
      "explanations": [{"candidate_id": "L1", "language": "vi", "segments": [
        {"segment_id": "S1", "kind": "fact", "text": "Trắng đi hậu từ h5 đến f7 (Qxf7#), bắt một tốt đen ở f7.", "claim_ids": ["C.L1.move_made", "C.L1.capture"]},
        {"segment_id": "S2", "kind": "fact", "text": "Số nước hợp lệ của Đen: 28 → 0.", "claim_ids": ["C.L1.mobility.black"]},
        {"segment_id": "S3", "kind": "engine_evaluation", "text": "Theo engine, bên đi chiếu hết sau 1 nước.", "claim_ids": ["C.L1.engine.eval"]},
        {"segment_id": "S4", "kind": "limitation", "text": "Các số liệu chỉ mô tả thay đổi quan sát được.", "claim_ids": ["C.L1.limit.descriptive_only"]}]}]
    }
    bundle = ExplainBundle.model_validate(ex)
    res = validate_bundle(bundle, pkg, src)
    assert all(r.status == "valid" for r in res)
    assert check_narration(bundle, bundle.explanations) == []


# --- Regression / CLI ------------------------------------------------------------------------------
def test_explain_does_not_change_phase3_phase4_outputs():
    infos = [info(START_FEN, ["e2e4", "e7e5", "g1f3"], depth=10)]
    cfg = EngineConfig(depth=10)
    ad = lambda: StockfishAdapter(cfg, popen=lambda path, **kw: FakeEngine(infos))
    plain = analyze(START_FEN, cfg, adapter=ad())
    feat = analyze_with_features(START_FEN, cfg, adapter=ad())
    exp = explain(START_FEN, cfg, adapter=ad())
    assert exp.evidence_package == plain == feat.evidence_package and exp.feature_report == feat.feature_report
    assert exp.evidence_package.to_json() == plain.to_json() and exp.evidence_package.schema_version == "0.2-proposed"


@pytest.fixture
def fake_cli(monkeypatch):
    infos = [info(START_FEN, ["e2e4", "e7e5"], depth=10)]
    mk = lambda cfg: StockfishAdapter(cfg, popen=lambda path, **kw: FakeEngine(infos))
    import movetrace.app as app
    monkeypatch.setattr(cli, "analyze", lambda fen, config=None: app.analyze(fen, config, adapter=mk(config)))
    monkeypatch.setattr(cli, "analyze_with_features", lambda fen, config=None: app.analyze_with_features(fen, config, adapter=mk(config)))
    monkeypatch.setattr(cli, "explain", lambda fen, config=None: app.explain(fen, config, adapter=mk(config)))


def test_cli_default_and_features_unchanged_and_explain_added(fake_cli, capsys):
    cli.main([START_FEN]); base = capsys.readouterr().out
    cli.main([START_FEN, "--features"]); feat = capsys.readouterr().out
    cli.main([START_FEN, "--explain"]); exp = capsys.readouterr().out
    assert "Giải thích" not in base and "Giải thích" not in feat and "Feature" not in base
    assert exp.startswith(base.rstrip("\n")) and "--- Giải thích" in exp and "[Giới hạn]" in exp and "Feature delta" not in exp
    cli.main([START_FEN, "--explain", "--features"]); both = capsys.readouterr().out
    assert both.startswith(feat.rstrip("\n")) and "--- Giải thích" in both


def test_cli_json_modes(fake_cli, capsys):
    cli.main([START_FEN, "--json"])
    assert set(json.loads(capsys.readouterr().out)) >= {"schema_version", "deltas"}
    cli.main([START_FEN, "--features", "--json"])
    assert list(json.loads(capsys.readouterr().out)) == ["output_version", "evidence_package", "feature_report"]
    cli.main([START_FEN, "--explain", "--json"])
    out = ExplainOutput.from_json(capsys.readouterr().out)
    assert out.output_version == "0.2-proposed" and out.explain_bundle.explanations[0].candidate_id == "L1"


def test_fuzz_random_positions_explanations_valid_and_roundtrip():
    import random

    rnd = random.Random(7)
    n = 0
    for _ in range(6):
        b = chess.Board()
        for _p in range(rnd.randint(0, 80)):
            moves = list(b.legal_moves)
            if not moves:
                break
            m = rnd.choice(moves)
            if len(list(b.legal_moves)) > 0 and not b.is_game_over():
                out = run(b.fen(), [m.uci()])
                bd = out.explain_bundle
                assert check_narration(bd, bd.explanations) == []
                assert all(v.status == "valid" for v in bd.validations)
                assert ExplainOutput.from_json(out.to_json()) == out
                n += 1
            b.push(m)
    assert n > 40
