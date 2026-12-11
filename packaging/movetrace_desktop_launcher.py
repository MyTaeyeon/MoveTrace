"""Script khởi chạy cho PyInstaller (bản đóng gói). Chạy từ mã nguồn thì dùng ``movetrace-desktop``."""
import sys

from movetrace.desktop.app import main

if __name__ == "__main__":
    sys.exit(main())
