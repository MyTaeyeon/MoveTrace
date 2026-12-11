"""HTTP server local cho MoveTrace UI. Chỉ bind 127.0.0.1; không CORS; không lưu ảnh; không DB.

API (JSON):
  GET  /api/config     -> giới hạn ảnh
  POST /api/image      -> raw body image/*; xác minh ảnh, trả metadata (KHÔNG nhận diện bàn cờ, không tải model)
  GET  /api/model      -> trạng thái model nhận diện (idle/preparing/downloading/loading/ready/error); không tải gì
  POST /api/recognize  -> raw body image/*; xác minh ảnh như /api/image rồi nhận diện bằng chessimg2pos (bên thứ ba).
                          Model chưa sẵn sàng -> 202 + bắt đầu chuẩn bị model (tải ở lần đầu); client hỏi /api/model rồi gửi lại.
                          Trả vị trí quân + hướng + độ tin cậy đã chuẩn hóa; KHÔNG tạo FEN.
  POST /api/check      -> JSON {cells, orientation, metadata, sources, board_reviewed}; chẩn đoán, không trả FEN
  POST /api/fen        -> như /api/check nhưng trả FEN khi mọi điều kiện + xác nhận của người dùng đạt (không âm thầm sửa)
Ảnh không được lưu; không gọi Engine/Explanation.
``UIServer(observer=...)`` (tùy chọn) cho phép app desktop quan sát request/phản hồi; mặc định None, hành vi không đổi.
"""
from __future__ import annotations

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from urllib.parse import unquote, urlsplit

from . import fen_builder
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

    def __init__(self, port: int = 0, model=None, observer=None):
        super().__init__((HOST, port), _Handler)
        if model is None:
            from .recognition import ModelManager  # không import chessimg2pos/onnxruntime ở đây (nạp muộn)
            model = ModelManager()
        self.model = model
        # observer (tùy chọn, dùng bởi movetrace.desktop): callable(dict) nhận {"phase", "method", "path", "status", "body"}:
        # "start" khi một POST đã qua kiểm Host/Origin và có route; "end" ngay trước khi gửi mỗi phản hồi JSON
        # (body = đúng dict sẽ gửi). Chỉ quan sát: không đổi phản hồi; lỗi của observer bị bỏ qua. None = như cũ.
        self.observer = observer

    def notify(self, event: dict) -> None:
        obs = self.observer
        if obs is None:
            return
        try:
            obs(event)
        except Exception:  # observer không bao giờ được làm hỏng request
            pass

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
        self.server.notify({"phase": "end", "method": self.command, "path": urlsplit(self.path).path,
                            "status": status, "body": obj})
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
        if path == "/api/model":
            return self._json(200, {"ok": True, "model": self.server.model.status()})
        if path == "/api/config":
            return self._json(200, {"ok": True, "max_bytes": MAX_BYTES, "max_pixels": MAX_PIXELS,
                                    "formats": sorted(ALLOWED_FORMATS)})
        self._error(404, "not_found", "Không tìm thấy.")

    def do_POST(self):
        if not self._origin_ok():
            return self._error(403, "forbidden_origin", "Host/Origin không hợp lệ.", close=True)
        routes = {"/api/image": self._post_image, "/api/recognize": self._post_recognize,
                  "/api/check": lambda: self._post_fen(False), "/api/fen": lambda: self._post_fen(True)}
        path = urlsplit(self.path).path
        handler = routes.get(path)
        if handler is None:
            return self._error(404, "not_found", "Không tìm thấy.", close=True)
        self.server.notify({"phase": "start", "method": "POST", "path": path, "status": None, "body": None})
        handler()

    # ---- đọc body ----
    def _content_length(self, limit: int, too_large_msg: str):
        """Độ dài hợp lệ, hoặc None (đã gửi lỗi)."""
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
        """Body ảnh đã qua đủ kiểm tra của image_input (định dạng, kích thước, giải mã), hoặc None."""
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if not ctype.startswith("image/"):
            self._error(415, "bad_content_type", "Content-Type phải là image/*.", close=True)
            return None
        length = self._content_length(MAX_BYTES, f"Ảnh quá lớn (tối đa {MAX_BYTES // 1024 // 1024} MB).")
        data = None if length is None else self._read_exact(length)
        if data is None:
            return None
        try:
            info = inspect_image(data)
        except ImageInputError as e:
            self._error(e.status, e.code, str(e))
            return None
        return data, info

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

    # ---- handlers ----
    def _post_image(self):
        got = self._read_image()
        if got is None:
            return
        _, info = got
        source = self.headers.get("X-MoveTrace-Source", "")
        source = source if source in _ALLOWED_SOURCES else "file"
        self._json(200, {"ok": True, "image": {
            "format": info.format, "width": info.width, "height": info.height,
            "size_bytes": info.size_bytes, "source": source,
            "name": _clean_name(self.headers.get("X-MoveTrace-Filename")),
        }, "recognition": {"status": "not_run",
                           "note": "Ảnh mới được kiểm tra/xem trước. Bấm \"Nhận diện bàn cờ\" để nhận diện bằng chessimg2pos (bên thứ ba)."}})

    def _post_recognize(self):
        from .recognition import ModelNotReady, RecognitionError
        got = self._read_image()
        if got is None:
            return
        data, _ = got
        model = self.server.model
        if model.state != "ready":
            return self._json(202, {"ok": True, "status": "model_preparing", "model": model.ensure_started()})
        try:
            result = model.recognize(data)
        except ModelNotReady:
            return self._json(202, {"ok": True, "status": "model_preparing", "model": model.ensure_started()})
        except RecognitionError as e:
            return self._error(422, e.code, str(e))
        except Exception:  # không trả stack trace
            return self._error(500, "recognition_failed", "Nhận diện thất bại do lỗi nội bộ; không có kết quả.")
        self._json(200, {"ok": True, "status": "done", "recognition": result})

    def _post_fen(self, generate: bool):
        payload = self._read_json()
        if payload is None:
            return
        res = fen_builder.evaluate(payload)
        if not generate:
            res = {**res, "fen": None}
        self._json(200, {"ok": True, "result": res})
