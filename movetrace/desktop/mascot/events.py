"""Sự kiện ứng dụng (interface nội bộ) và adapter từ quan sát của ``UIServer`` sang sự kiện.

Interface: ``AppEvent(operation, outcome, message, data)``. Bất kỳ thành phần nào của app desktop phát sự kiện
qua ``bridge.EventBridge.publish``; mascot chỉ nhận ``AppEvent``, không biết gì về engine/HTTP.

Nguyên tắc: thông điệp chỉ mô tả việc ĐÃ xảy ra trong ứng dụng (đang nhận diện, có N cảnh báo, đã tạo FEN...),
không nhận xét chất lượng nước đi/thế cờ, không bịa kết quả phân tích. Số liệu duy nhất được dùng là số đếm lấy
nguyên từ phản hồi của pipeline (số cảnh báo, số vấn đề).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Outcome(str, Enum):
    STARTED = "started"      # thao tác bắt đầu / đang chạy
    SUCCEEDED = "succeeded"  # hoàn tất, pipeline không báo cảnh báo
    WARNING = "warning"      # hoàn tất nhưng pipeline báo cảnh báo/vấn đề cần người dùng xử lý
    FAILED = "failed"        # thao tác lỗi


class Operation(str, Enum):
    IMAGE = "image"              # kiểm tra/xem trước ảnh
    MODEL = "model"              # chuẩn bị model nhận diện
    RECOGNITION = "recognition"  # nhận diện bàn cờ
    FEN = "fen"                  # tạo FEN đã xác nhận
    WINDOW = "window"            # tải giao diện trong cửa sổ chính
    ANALYSIS = "analysis"        # dành cho tương lai: Web UI hiện KHÔNG chạy phân tích nên chưa có nơi phát


@dataclass(frozen=True)
class AppEvent:
    operation: Operation
    outcome: Outcome
    message: str
    data: dict = field(default_factory=dict)


def _count(x) -> int:
    return len(x) if isinstance(x, list) else 0


def from_server_event(ev: dict) -> AppEvent | None:
    """Quan sát của ``UIServer.notify`` -> ``AppEvent`` hoặc None (bỏ qua). Không ném lỗi với dữ liệu lạ."""
    if not isinstance(ev, dict):
        return None
    phase, path, method = ev.get("phase"), ev.get("path"), ev.get("method")
    status, body = ev.get("status"), ev.get("body")
    body = body if isinstance(body, dict) else {}
    err = body.get("error") if isinstance(body.get("error"), dict) else {}
    if status == 403 and err.get("code") == "forbidden_origin":
        return None  # request không đến từ giao diện của app; không phải thao tác của người dùng

    if phase == "start":
        if path == "/api/recognize":
            return AppEvent(Operation.RECOGNITION, Outcome.STARTED, "Đang nhận diện bàn cờ từ ảnh…")
        return None  # /api/image, /api/check, /api/fen: nhanh, không cần trạng thái "đang xử lý"
    if phase != "end" or not isinstance(status, int):
        return None

    failed = status >= 400
    if path == "/api/image" and method == "POST":
        if failed:
            return AppEvent(Operation.IMAGE, Outcome.FAILED, "Ảnh không dùng được.", {"code": err.get("code")})
        return None  # ảnh hợp lệ: chưa có kết quả gì để báo
    if path == "/api/recognize":
        if failed:
            return AppEvent(Operation.RECOGNITION, Outcome.FAILED, "Nhận diện thất bại; không có kết quả.",
                            {"code": err.get("code")})
        if status == 202:
            return AppEvent(Operation.MODEL, Outcome.STARTED, "Đang chuẩn bị model nhận diện…")
        rec = body.get("recognition") if isinstance(body.get("recognition"), dict) else {}
        if rec.get("status") == "no_board":
            return AppEvent(Operation.RECOGNITION, Outcome.WARNING, "Không tìm thấy bàn cờ đáng tin trong ảnh.",
                            {"status": "no_board"})
        n = _count(rec.get("warnings"))
        if n:
            return AppEvent(Operation.RECOGNITION, Outcome.WARNING,
                            f"Nhận diện xong, có {n} cảnh báo — hãy đối chiếu bàn cờ với ảnh.", {"warnings": n})
        return AppEvent(Operation.RECOGNITION, Outcome.SUCCEEDED,
                        "Nhận diện xong — hãy đối chiếu từng ô với ảnh trước khi xác nhận.", {"warnings": 0})
    if path == "/api/model" and method == "GET" and not failed:
        model = body.get("model") if isinstance(body.get("model"), dict) else {}
        if model.get("state") == "error":
            return AppEvent(Operation.MODEL, Outcome.FAILED, "Không chuẩn bị được model nhận diện.")
        return None  # các trạng thái khác: client đang hỏi định kỳ, không đổi trạng thái mascot
    if path == "/api/fen" and method == "POST":
        if failed:
            return AppEvent(Operation.FEN, Outcome.FAILED, "Không xử lý được yêu cầu tạo FEN.", {"code": err.get("code")})
        res = body.get("result") if isinstance(body.get("result"), dict) else {}
        if res.get("ok") is True and isinstance(res.get("fen"), str) and res.get("fen"):
            return AppEvent(Operation.FEN, Outcome.SUCCEEDED, "Đã tạo FEN đã xác nhận.")
        n = _count(res.get("problems"))
        return AppEvent(Operation.FEN, Outcome.WARNING,
                        f"Chưa tạo được FEN: còn {n} vấn đề cần xử lý." if n else "Chưa tạo được FEN.", {"problems": n})
    # /api/check chạy nền sau mỗi lần sửa; /api/config: không đổi trạng thái mascot.
    return None
