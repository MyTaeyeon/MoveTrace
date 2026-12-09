"""CLI tối thiểu: movetrace "<FEN>" [--json] [--depth N] ..."""

from __future__ import annotations

import argparse
import sys

from .app import analyze, format_text
from .engine import EngineConfig
from .errors import MoveTraceError


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="movetrace", description="Phân tích một thế cờ (FEN) bằng Stockfish.")
    p.add_argument("fen", help="Chuỗi FEN (đặt trong dấu ngoặc kép)")
    p.add_argument("--json", action="store_true", help="In Evidence Package dạng JSON")
    p.add_argument("--depth", type=int, default=EngineConfig.depth)
    p.add_argument("--multipv", type=int, default=EngineConfig.multipv)
    p.add_argument("--timeout", type=float, default=EngineConfig.timeout, help="Giới hạn thời gian (giây)")
    p.add_argument("--engine", default=None, help="Đường dẫn Stockfish (mặc định: $MOVETRACE_STOCKFISH hoặc PATH)")
    args = p.parse_args(argv)

    cfg = EngineConfig(path=args.engine, depth=args.depth, multipv=args.multipv, timeout=args.timeout)
    try:
        pkg = analyze(args.fen, cfg)
    except MoveTraceError as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 1
    print(pkg.to_json() if args.json else format_text(pkg))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
