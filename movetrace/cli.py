"""CLI tối thiểu: movetrace "<FEN>" [--json] [--depth N] ..."""

from __future__ import annotations

import argparse
import sys

from .app import analyze, analyze_with_features, explain, format_features_text, format_text
from .narrator import format_explanation
from .engine import EngineConfig
from .errors import MoveTraceError


def _use_utf8_streams() -> None:
    """Console Windows mặc định cp1252 không in được tiếng Việt; chỉ đổi mã hóa, không đổi nội dung."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            reconfigure(encoding="utf-8", errors="replace")


def main(argv: list[str] | None = None) -> int:
    _use_utf8_streams()
    p = argparse.ArgumentParser(prog="movetrace", description="Phân tích một thế cờ (FEN) bằng Stockfish.")
    p.add_argument("fen", help="Chuỗi FEN (đặt trong dấu ngoặc kép)")
    p.add_argument("--json", action="store_true", help="In Evidence Package dạng JSON")
    p.add_argument("--features", action="store_true", help="Thêm Feature Snapshot/Delta (Phase 4) của nước đầu best line")
    p.add_argument("--explain", action="store_true", help="Thêm giải thích tiếng Việt dựa trên Evidence/Claim đã kiểm chứng (Phase 5; ngầm bật --features)")
    p.add_argument("--depth", type=int, default=EngineConfig.depth)
    p.add_argument("--multipv", type=int, default=EngineConfig.multipv)
    p.add_argument("--timeout", type=float, default=EngineConfig.timeout, help="Giới hạn thời gian (giây)")
    p.add_argument("--engine", default=None, help="Đường dẫn Stockfish (mặc định: $MOVETRACE_STOCKFISH hoặc PATH)")
    args = p.parse_args(argv)

    cfg = EngineConfig(path=args.engine, depth=args.depth, multipv=args.multipv, timeout=args.timeout)
    try:
        exp = explain(args.fen, cfg) if args.explain else None
        out = exp or (analyze_with_features(args.fen, cfg) if args.features else None)
        pkg = out.evidence_package if out else analyze(args.fen, cfg)
    except MoveTraceError as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 1
    if out:  # chỉ khi bật --features/--explain; mặc định output cũ không đổi
        if args.json:
            print(out.to_json())
        else:
            text = format_text(pkg)
            if args.features:
                text += "\n\n" + format_features_text(out.feature_report)
            if exp:
                text += "\n\n" + format_explanation(exp.explain_bundle.explanations)
            print(text)
        return 0
    print(pkg.to_json() if args.json else format_text(pkg))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
