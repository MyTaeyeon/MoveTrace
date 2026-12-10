"""HTTP server local cho MoveTrace UI. Chỉ bind 127.0.0.1; không CORS; không lưu ảnh; không DB.

API (JSON):
  GET  /api/config        -> giới hạn ảnh
  POST /api/image         -> raw body image/*; xác minh ảnh, trả metadata (KHÔNG nhận diện bàn cờ)
  GET  /api/profile       -> trạng thái hồ sơ hiệu chuẩn M0 (trong bộ nhớ)
  POST /api/profile       -> raw image/*, header X-MoveTrace-Kind: start|highlight; hiệu chuẩn M0
  POST /api/profile/reset -> xóa hồ sơ hiệu chuẩn
  POST /api/recognize     -> raw image/*; chạy M0 (experimental) trả 64 ô + ô uncertain + hướng; KHÔNG tạo FEN
  POST /api/check         -> JSON {cells, orientation, metadata...}; chẩn đoán, không trả FEN
  POST /api/fen           -> như /api/check nhưng trả FEN khi mọi điều kiện đạt (không âm thầm sửa)
Ảnh không được lưu; không gọi Engine/Explanation.
"""
from __future__ import annotations

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from urllib.parse import unquote, urlsplit

from . import fen_builder, recognition
from .image_input import ALLOWED_FORMATS, MAX_BYTES, MAX_PIXELS, ImageInputError, inspect_image

HOST = "127.0.0.1"
_STATIC = {"/": ("index.html", "text/html; charset=utf-8"),
           "/app.js": ("app.js", "text/javascript; charset=utf-8"),
           "/app.css": ("app.css", "text/css; charset=utf-8")}
_ALLOWED_SOURCES = {"clipboard", "drop", "file"}
MAX_JSON_BYTES = 64 * 1024
_CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; "
        "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


class UIServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port: int = 0, profile_path: str | None = None):
        super().__init__((HOST, port), _Handler)
        self.profiles = recognition.ProfileStore()
        if profile_path:  # lỗi nạp ném ra cho người gọi (CLI báo rõ)
            try:
                self.profiles.load_file(profile_path)
            except Exception:
                self.server_close()
                raise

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
        if path == "/api/profile":
            return self._json(200, {"ok": True, "profile": self.server.profiles.status()})
        self._error(404, "not_found", "Không tìm thấy.")

    # ---- đọc body ----
    def _content_length(self, limit: int, too_large_msg: str):
        """Trả độ dài hợp lệ hoặc None (đã gửi lỗi)."""
        if "chunked" in (self.headers.get("Transfer-Encoding") or "").lower():
            self._error(411, "length_required", "Cần Content-Length.", close=True)
            return None
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._error(411, "length_required", "Cần Content-Length.", close=True)
            return None
        if length < 0:
            self._error(400, "bad_length", "Content-Length không hợp lệ.", close=True)
            return None
        if length > limit:  # từ chối trước khi đọc body
            self._error(413, "too_large", too_large_msg, close=True)
            return None
        return length

    def _read_exact(self, length: int):
        data = self.rfile.read(length)
        if len(data) != length:
            self._error(400, "truncated", "Body bị cắt cụt.", close=True)
            return None
        return data

    def _read_image(self):
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if not ctype.startswith("image/"):
            self._error(415, "bad_content_type", "Content-Type phải là image/*.", close=True)
            return None
        length = self._content_length(MAX_BYTES, f"Ảnh quá lớn (tối đa {MAX_BYTES // 1024 // 1024} MB).")
        return None if length is None else self._read_exact(length)

    def _read_json(self):
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            self._error(415, "bad_content_type", "Content-Type phải là application/json.", close=True)
            return None
        length = self._content_length(MAX_JSON_BYTES, "Yêu cầu quá lớn.")
        raw = None if length is None else self._read_exact(length)
        if raw is None:
            return None
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            self._error(400, "bad_json", "Body không phải JSON hợp lệ.")
            return None

    def do_POST(self):
        if not self._origin_ok():
            return self._error(403, "forbidden_origin", "Host/Origin không hợp lệ.", close=True)
        path = urlsplit(self.path).path
        routes = {"/api/image": self._post_image, "/api/profile": self._post_profile, "/api/recognize": self._post_recognize,
                  "/api/profile/reset": self._post_reset, "/api/check": lambda: self._post_fen(False),
                  "/api/fen": lambda: self._post_fen(True)}
        handler = routes.get(path)
        if handler is None:
            return self._error(404, "not_found", "Không tìm thấy.", close=True)
        handler()

    def _post_image(self):
        data = self._read_image()
        if data is None:
            return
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
                           "note": "Ảnh mới được kiểm tra/xem trước. Bấm \"Nhận diện bàn cờ\" để chạy M0 (experimental)."}})

    def _open_validated(self, data: bytes):
        """Xác minh ảnh (như /api/image) rồi trả đối tượng PIL; lỗi đã được gửi -> None."""
        try:
            inspect_image(data)
        except ImageInputError as e:
            self._error(e.status, e.code, str(e))
            return None
        try:
            return recognition.open_image(data)
        except recognition.RecognitionUnavailable as e:
            self._error(503, "recognition_unavailable", str(e))
            return None

    def _post_profile(self):
        data = self._read_image()
        if data is None:
            return
        kind = self.headers.get("X-MoveTrace-Kind", "")
        if kind not in ("start", "highlight"):
            return self._error(400, "bad_kind", "X-MoveTrace-Kind phải là start hoặc highlight.")
        img = self._open_validated(data)
        if img is None:
            return
        store = self.server.profiles
        try:
            st = store.calibrate_start(img) if kind == "start" else store.calibrate_highlight(img)
        except recognition.calibration_error_type() as e:
            return self._error(422, "calibration_failed", f"Hiệu chuẩn thất bại: {e}")
        self._json(200, {"ok": True, "profile": st})

    def _post_reset(self):
        length = self._content_length(1024, "Yêu cầu quá lớn.")
        if length is None or (length and self._read_exact(length) is None):
            return
        self.server.profiles.reset()
        self._json(200, {"ok": True, "profile": self.server.profiles.status()})

    def _post_recognize(self):
        data = self._read_image()
        if data is None:
            return
        img = self._open_validated(data)
        if img is None:
            return
        profile = self.server.profiles.get()
        if profile is None:
            return self._error(409, "not_calibrated", "Chưa hiệu chuẩn: hãy nạp ảnh thế cờ ban đầu (Trắng ở dưới) trước khi nhận diện.")
        try:
            result = recognition.recognize_image(img, profile)
        except Exception:  # lỗi bất ngờ của M0: không đoán, báo lỗi rõ
            return self._error(500, "recognition_failed", "Nhận diện thất bại do lỗi nội bộ; không có kết quả.")
        self._json(200, {"ok": True, "recognition": result})

    def _post_fen(self, generate: bool):
        payload = self._read_json()
        if payload is None:
            return
        res = fen_builder.evaluate(payload)
        if not generate:
            res = {**res, "fen": None}
        self._json(200, {"ok": True, "result": res})
