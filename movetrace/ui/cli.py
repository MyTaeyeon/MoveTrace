"""Entry point ``movetrace-ui``: chạy server local (127.0.0.1)."""
from __future__ import annotations

import argparse
import sys

from .server import HOST, UIServer


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="movetrace-ui", description="MoveTrace — giao diện web local (ảnh bàn cờ → FEN)")
    p.add_argument("--port", type=int, default=8765, help="cổng (mặc định 8765; 0 = ngẫu nhiên)")
    p.add_argument("--profile", metavar="FILE.npz", help="nạp hồ sơ hiệu chuẩn M0 (tạo bằng m0spike.cli calibrate) thay vì hiệu chuẩn trong UI")
    p.add_argument("--open", action="store_true", help="mở trình duyệt mặc định")
    args = p.parse_args(argv)
    try:
        srv = UIServer(args.port, args.profile)
    except OSError as e:
        print(f"Không mở được cổng {args.port}: {e}", file=sys.stderr)
        return 1
    except Exception as e:  # --profile hỏng/không nạp được M0
        print(f"Không nạp được hồ sơ hiệu chuẩn: {e}", file=sys.stderr)
        return 1
    url = f"http://{HOST}:{srv.server_address[1]}/"
    print(f"MoveTrace UI: {url}  (chỉ truy cập từ máy này; Ctrl+C để dừng)", flush=True)
    if args.open:
        import webbrowser
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
