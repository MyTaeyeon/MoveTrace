"""HTTP server local cho MoveTrace UI. Chỉ bind 127.0.0.1; không CORS; không lưu ảnh; không DB.

API (JSON):
  GET  /api/config  -> giới hạn ảnh
  POST /api/image   -> raw body image/*; xác minh ảnh, trả metadata (KHÔNG nhận diện bàn cờ)
"""
from __future__ import annotations

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from urllib.parse import unquote, urlsplit

from .image_input import ALLOWED_FORMATS, MAX_BYTES, MAX_PIXELS, ImageInputError, inspect_image

HOST = "127.0.0.1"
_STATIC = {"/": ("index.html", "text/html; charset=utf-8"),
           "/app.js": ("app.js", "text/javascript; charset=utf-8"),
           "/app.css": ("app.css", "text/css; charset=utf-8")}
_ALLOWED_SOURCES = {"clipboard", "drop", "file"}
_CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; "
        "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


class UIServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port: int = 0):
        super().__init__((HOST, port), _Handler)

    @property
    def allowed_hosts(self) -> set[str]:
        port = self.server_address[1]
        return {f"127.0.0.1:{port}", f"localhost:{port}"}


def _clean_name(raw: str | None) -> str | None:
    if not raw:
        return None
    name = unquote(raw)
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).replace("\\", "/").rsplit("/", 1)[-1].strip()
    return name[:200] or None


class _Handler(BaseHTTPRequestHandler):
    server: UIServer
    protocol_version = "HTTP/1.1"
    timeout = 30

    def log_message(self, fmt, *args):  # không log tên file/nội dung
        pass

    # ---- tiện ích ----
    def _send(self, status: int, body: bytes, ctype: str, extra: dict | None = None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", _CSP)
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, obj: dict, close: bool = False):
        self._send(status, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8",
                   {"Connection": "close"} if close else None)
        if close:
            self.close_connection = True

    def _error(self, status: int, code: str, message: str, close: bool = False):
        self._json(status, {"ok": False, "error": {"code": code, "message": message}}, close)

    def _origin_ok(self) -> bool:
        if self.headers.get("Host", "") not in self.server.allowed_hosts:  # chống DNS rebinding
            return False
        origin = self.headers.get("Origin")
        if origin is not None:  # chống CSRF từ trang khác
            if origin == "null" or urlsplit(origin).netloc not in self.server.allowed_hosts:
                return False
        if self.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none"):
            return False
        return True

    # ---- route ----
    def do_GET(self):
        if not self._origin_ok():
            return self._error(403, "forbidden_origin", "Host/Origin không hợp lệ.", close=True)
        path = urlsplit(self.path).path
        if path in _STATIC:
            name, ctype = _STATIC[path]
            body = resources.files("movetrace.ui").joinpath("static", name).read_bytes()
            return self._send(200, body, ctype)
        if path == "/api/config":
            return self._json(200, {"ok": True, "max_bytes": MAX_BYTES, "max_pixels": MAX_PIXELS,
                                    "formats": sorted(ALLOWED_FORMATS)})
        self._error(404, "not_found", "Không tìm thấy.")

    def do_POST(self):
        if not self._origin_ok():
            return self._error(403, "forbidden_origin", "Host/Origin không hợp lệ.", close=True)
        if urlsplit(self.path).path != "/api/image":
            return self._error(404, "not_found", "Không tìm thấy.", close=True)
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if not ctype.startswith("image/"):
            return self._error(415, "bad_content_type", "Content-Type phải là image/*.", close=True)
        if "chunked" in (self.headers.get("Transfer-Encoding") or "").lower():
            return self._error(411, "length_required", "Cần Content-Length.", close=True)
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            return self._error(411, "length_required", "Cần Content-Length.", close=True)
        if length < 0:
            return self._error(400, "bad_length", "Content-Length không hợp lệ.", close=True)
        if length > MAX_BYTES:  # từ chối trước khi đọc body
            return self._error(413, "too_large", f"Ảnh quá lớn (tối đa {MAX_BYTES // 1024 // 1024} MB).", close=True)
        data = self.rfile.read(length)
        if len(data) != length:
            return self._error(400, "truncated", "Body bị cắt cụt.", close=True)
        source = self.headers.get("X-MoveTrace-Source", "")
        source = source if source in _ALLOWED_SOURCES else "file"
        try:
            info = inspect_image(data)
        except ImageInputError as e:
            return self._error(e.status, e.code, str(e))
        self._json(200, {"ok": True, "image": {
            "format": info.format, "width": info.width, "height": info.height,
            "size_bytes": info.size_bytes, "source": source,
            "name": _clean_name(self.headers.get("X-MoveTrace-Filename")),
        }, "recognition": {"status": "not_run",
                           "note": "Chưa nhận diện bàn cờ; chưa có FEN. Nhận diện (M0) vẫn experimental và chưa được tích hợp."}})
