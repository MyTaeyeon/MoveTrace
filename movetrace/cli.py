"""CLI tối thiểu: movetrace "<FEN>" [--json] [--depth N] ..."""

from __future__ import annotations

import argparse
import sys

from .app import analyze, analyze_with_features, format_features_text, format_text
from .engine import EngineConfig
from .errors import MoveTraceError


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="movetrace", description="Phân tích một thế cờ (FEN) bằng Stockfish.")
    p.add_argument("fen", help="Chuỗi FEN (đặt trong dấu ngoặc kép)")
    p.add_argument("--json", action="store_true", help="In Evidence Package dạng JSON")
    p.add_argument("--features", action="store_true", help="Thêm Feature Snapshot/Delta (Phase 4) của nước đầu best line")
    p.add_argument("--depth", type=int, default=EngineConfig.depth)
    p.add_argument("--multipv", type=int, default=EngineConfig.multipv)
    p.add_argument("--timeout", type=float, default=EngineConfig.timeout, help="Giới hạn thời gian (giây)")
    p.add_argument("--engine", default=None, help="Đường dẫn Stockfish (mặc định: $MOVETRACE_STOCKFISH hoặc PATH)")
    args = p.parse_args(argv)

    cfg = EngineConfig(path=args.engine, depth=args.depth, multipv=args.multipv, timeout=args.timeout)
    try:
        out = analyze_with_features(args.fen, cfg) if args.features else None
        pkg = out.evidence_package if out else analyze(args.fen, cfg)
    except MoveTraceError as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 1
    if out:  # chỉ khi bật --features; mặc định output cũ không đổi
        print(out.to_json() if args.json else format_text(pkg) + "\n\n" + format_features_text(out.feature_report))
        return 0
    print(pkg.to_json() if args.json else format_text(pkg))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
