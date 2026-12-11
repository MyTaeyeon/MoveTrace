"""MoveTrace Desktop (Windows-first, PySide6/Qt 6): vỏ ứng dụng desktop bao quanh Web UI hiện có.

Ranh giới (xem docs/desktop-design.md):
  app.py            vòng đời ứng dụng, entry point ``movetrace-desktop``
  backend.py        chạy ``movetrace.ui.server.UIServer`` (không sửa lõi) trong một thread của tiến trình
  main_window.py    cửa sổ chính native (QWebEngineView hiển thị Web UI local)
  tray.py           QSystemTrayIcon
  settings.py       QSettings (đọc an toàn khi thiếu/hỏng/cũ)
  single_instance.py  chặn mở hai instance (QLocalServer)
  mascot/           overlay, panel, controller (máy trạng thái), registry asset, adapter sự kiện

Chỉ gói này import PySide6. Lõi MoveTrace, CLI, schema không phụ thuộc vào nó.
"""
