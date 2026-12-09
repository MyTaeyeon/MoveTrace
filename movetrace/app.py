"""Orchestrator: FEN -> validate -> engine -> evidence package."""

from __future__ import annotations

from .claim_validator import validate_bundle
from .claims import build_evidence_and_claims
from .engine import EngineConfig, StockfishAdapter
from .evidence import build_evidence
from .explain_schema import ExplainOutput
from .explain_sources import sources_for_best_line
from .feature_schema import FeatureReport, MoveTraceOutput
from .narrator import NarrationError, TemplateNarrator, check_narration
from .features import build_feature_report
from .schema import EvidencePackage
from .validator import validate_fen


def analyze(fen: str, config: EngineConfig | None = None, adapter: StockfishAdapter | None = None) -> EvidencePackage:
    """Validator chạy trước; đầu vào sai/kết thúc thì engine không bao giờ được gọi."""
    board = validate_fen(fen)
    adapter = adapter or StockfishAdapter(config)
    result = adapter.analyse(board)
    return build_evidence(fen.strip(), board, result)


def analyze_with_features(
    fen: str, config: EngineConfig | None = None, adapter: StockfishAdapter | None = None
) -> MoveTraceOutput:
    """Phase 4: `analyze` (không đổi) rồi Position Feature Analyzer cho nước đầu của best line.

    Feature chỉ được tính SAU khi best move đã chọn xong và chỉ đọc nó; không ảnh hưởng engine/best move.
    """
    pkg = analyze(fen, config, adapter)
    first = pkg.best_line.steps[0]
    report = build_feature_report(pkg.input.fen, pkg.best_move.uci, first.id)
    return MoveTraceOutput(evidence_package=pkg, feature_report=report)


def explain(
    fen: str, config: EngineConfig | None = None, adapter: StockfishAdapter | None = None
) -> ExplainOutput:
    """Phase 5: analyze + feature (không đổi) -> Evidence/Claim -> validate -> narrate (template tiếng Việt).

    Chỉ candidate PV #1 và nước đầu của nó. Claim bị từ chối không vào Explanation.
    """
    base = analyze_with_features(fen, config, adapter)
    pkg, report = base.evidence_package, base.feature_report
    sources = sources_for_best_line(pkg, report)
    bundle = build_evidence_and_claims(pkg, sources)
    results = validate_bundle(bundle, pkg, sources)
    explanations = TemplateNarrator().narrate(bundle, results)
    problems = check_narration(bundle, explanations)
    if problems:
        raise NarrationError("Giải thích chứa nội dung không được Claim hỗ trợ: " + "; ".join(problems))
    bundle = bundle.model_copy(update={"validations": results, "explanations": explanations})
    return ExplainOutput(evidence_package=pkg, feature_report=report, explain_bundle=bundle)


def format_features_text(rep: FeatureReport) -> str:
    """Tóm tắt số liệu feature (mô tả, không đánh giá). Chỉ in khi người dùng bật --features."""
    lines = [
        "--- Feature (số liệu tính bằng luật cờ; KHÔNG phải đánh giá nước đi) ---",
        f"Nước đầu của best line: {rep.move_uci}; so sánh position trước/sau.",
    ]
    for snap in (rep.before, rep.after):
        lines.append(f"[{snap.role}] {snap.fen}")
        for side in (snap.white, snap.black):
            m, k, p = side.material, side.king_safety, side.pawn_structure
            c = m.counts
            lines.append(
                f"  {side.color}: quân P{c.pawn} N{c.knight} B{c.bishop} R{c.rook} Q{c.queen} (giá trị {m.value}); "
                f"nước hợp lệ {side.mobility.legal_moves} ({side.mobility.basis}); "
                f"ô tấn công {side.attack_map.count}; quân được bảo vệ {side.defense_map.count}; "
                f"tốt: thông {len(p.passed_pawns)}, cô lập {len(p.isolated_pawns)}, chồng {len(p.doubled_pawns)}, liên kết {len(p.connected_pawns)}; "
                f"vua {k.king_square} chiếu={k.in_check} ô thoát {None if k.legal_escape_squares is None else len(k.legal_escape_squares)}"
            )
    lines.append(f"Feature delta ({len(rep.deltas)} bản ghi, chỉ feature có đổi):")
    for d in rep.deltas:
        if d.kind == "scalar":
            lines.append(f"  {d.id}: {d.before} -> {d.after}")
        elif d.kind == "set":
            lines.append(f"  {d.id}: +{d.added} -{d.removed}")
        else:
            lines.append(f"  {d.id}: {len(d.changes)} ô đổi (xem JSON)")
    return "\n".join(lines)


def format_text(pkg: EvidencePackage) -> str:
    best = pkg.best_line
    ev = best.eval
    if ev.type == "mate":
        who = "bên đi" if ev.value > 0 else "đối thủ"
        ev_text = f"chiếu hết sau {abs(ev.value)} nước ({who} chiếu hết)"
    else:
        ev_text = f"{ev.white_value / 100:+.2f} (góc nhìn Trắng)"
    pv = " ".join(s.move.san for s in best.steps)
    return (
        f"FEN: {pkg.input.fen}\n"
        f"Bên đi: {'Trắng' if pkg.input.side_to_move == 'white' else 'Đen'}\n"
        f"Nước tốt nhất: {pkg.best_move.san} ({pkg.best_move.uci})\n"
        f"Đánh giá: {ev_text}\n"
        f"Độ sâu: {best.depth}\n"
        f"PV: {pv}\n"
        f"Engine: {pkg.meta.engine.name}"
    )
