"""Kiểm tra ảnh người dùng đưa vào: định dạng, kích thước, giải mã. KHÔNG nhận diện bàn cờ."""
from __future__ import annotations

import io
import warnings
from dataclasses import dataclass

MAX_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 25_000_000
ALLOWED_FORMATS = {"PNG", "JPEG", "WEBP", "BMP", "GIF"}


class ImageInputError(Exception):
    """Lỗi nhập ảnh; ``code`` ổn định cho máy, ``str(e)`` là thông báo tiếng Việt cho người dùng."""

    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.status = status


@dataclass(frozen=True)
class ImageInfo:
    format: str
    width: int
    height: int
    size_bytes: int


def inspect_image(data: bytes) -> ImageInfo:
    """Xác minh ``data`` là ảnh raster hợp lệ, giải mã đầy đủ. Dữ liệu không được lưu."""
    if not data:
        raise ImageInputError("empty", "Dữ liệu ảnh rỗng.")
    if len(data) > MAX_BYTES:
        raise ImageInputError("too_large", f"Ảnh quá lớn (tối đa {MAX_BYTES // 1024 // 1024} MB).", 413)
    try:
        from PIL import Image, UnidentifiedImageError
    except ImportError as exc:  # pragma: no cover - phụ thuộc môi trường
        raise ImageInputError(
            "pillow_missing", "Thiếu Pillow. Cài bằng: pip install -e \".[vision]\"", 500
        ) from exc
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)  # đã tự kiểm MAX_PIXELS bên dưới
            fmt, width, height = _open_and_decode(Image, data)
    except ImageInputError:
        raise
    except UnidentifiedImageError as exc:
        raise ImageInputError("not_an_image", "Dữ liệu không phải ảnh hợp lệ hoặc định dạng không nhận ra.", 415) from exc
    except Image.DecompressionBombError as exc:
        raise ImageInputError("too_many_pixels", "Ảnh có quá nhiều điểm ảnh.", 413) from exc
    except Exception as exc:  # file hỏng/cắt cụt, OSError, SyntaxError của plugin...
        raise ImageInputError("decode_failed", "Không giải mã được ảnh (file có thể bị hỏng).", 422) from exc
    return ImageInfo(format=fmt, width=width, height=height, size_bytes=len(data))


def _open_and_decode(Image, data: bytes) -> tuple[str, int, int]:
    with Image.open(io.BytesIO(data)) as img:
        fmt = img.format or ""
        if fmt not in ALLOWED_FORMATS:
            raise ImageInputError(
                "unsupported_format",
                f"Định dạng ảnh không được hỗ trợ ({fmt or 'không rõ'}). Dùng PNG, JPEG, WebP, BMP hoặc GIF.",
                415,
            )
        width, height = img.size
        if width <= 0 or height <= 0 or width * height > MAX_PIXELS:
            raise ImageInputError(
                "too_many_pixels",
                f"Ảnh có quá nhiều điểm ảnh ({width}×{height}; tối đa {MAX_PIXELS:,}).",
                413,
            )
        img.load()  # giải mã thật để bắt file hỏng/cắt cụt
        return fmt, width, height
