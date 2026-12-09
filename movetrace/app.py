"""Orchestrator: FEN -> validate -> engine -> evidence package."""

from __future__ import annotations

from .engine import EngineConfig, StockfishAdapter
from .evidence import build_evidence
from .schema import EvidencePackage
from .validator import validate_fen


def analyze(fen: str, config: EngineConfig | None = None, adapter: StockfishAdapter | None = None) -> EvidencePackage:
    """Validator chạy trước; đầu vào sai/kết thúc thì engine không bao giờ được gọi."""
    board = validate_fen(fen)
    adapter = adapter or StockfishAdapter(config)
    result = adapter.analyse(board)
    return build_evidence(fen.strip(), board, result)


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
