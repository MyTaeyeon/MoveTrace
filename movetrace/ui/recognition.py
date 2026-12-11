"""Adapter nhận diện bàn cờ từ ảnh bằng thư viện bên thứ ba ``chessimg2pos`` (MIT, ghim 0.2.1).

Ranh giới (D-037):
- Chỉ module này import ``chessimg2pos``; phần còn lại của MoveTrace chỉ thấy :class:`ModelManager` và dict
  kết quả đã chuẩn hóa (không đưa dict upstream thô ra API/UI).
- Gọi đúng ``predict_fen(image, output_type="full", legality=False, weights=<thư mục ONNX>)``: KHÔNG dùng bước
  legality của upstream (không sửa placement âm thầm), KHÔNG dùng PyTorch / checkpoint ``.pt``.
- Model (~170 MB) chỉ được tải ở lần nhận diện đầu tiên, bằng chính hàm tải của upstream (URL cố định + SHA-256
  được ghim trong upstream). Không bao giờ tải từ URL do người dùng cung cấp.
- Ảnh chỉ nằm trong bộ nhớ; không ghi xuống đĩa.
- Kết quả KHÔNG phải FEN hoàn chỉnh: chỉ có vị trí quân (trường 1) + hướng + độ tin cậy theo đúng nghĩa upstream.
  Output thiếu trường/lệch hợp đồng -> :class:`RecognitionError`, không đoán.
"""
from __future__ import annotations

import errno
import glob
import io
import math
import os
import re
import shutil
import sys
import threading
import time
from typing import Any, Protocol

RECOGNIZER = "chessimg2pos"
PINNED_VERSION = "0.2.1"
UPSTREAM_URL = "https://github.com/mdicio/chessimg2pos"
LICENSE = "MIT"
APPROX_MODEL_BYTES = 170 * 1024 * 1024  # theo upstream ("~170 MB"); chỉ để hiển thị, không dùng kiểm tra
MIN_FREE_BYTES = 450 * 1024 * 1024      # zip + bản giải nén (~2×170 MB) + dư; kiểm trước khi tải
WEIGHTS_ENV = "CHESSIMG2POS_V2_WEIGHTS"
_MODEL_FILES = ("board.onnx", "locator.onnx")

# [Mặc định Dev] Ngưỡng CẢNH BÁO (không phải ngưỡng "đúng"): dưới ngưỡng -> status "uncertain".
# 0.97 = ngưỡng upstream coi một ô là "chắc" trong bước legality (ô >= 0.97 không bao giờ bị đổi).
LOW_CONFIDENCE = 0.97
LOW_ORIENTATION_CONFIDENCE = 0.90
# [Mặc định Dev] Kiểm tra hình học để phát hiện "không có bàn cờ": locator của upstream luôn trả 4 góc.
MIN_BOARD_SIDE_PX = 64.0
MAX_SIDE_RATIO = 2.5
MAX_OUTSIDE_FRACTION = 0.10

CONFIDENCE_MEANING = ("Theo chessimg2pos: xác suất model gán cho ô KÉM chắc chắn nhất trong 64 ô (softmax). "
                      "Đây là độ tự tin của model, KHÔNG phải xác suất bàn cờ đúng.")
ORIENTATION_MEANING = "Theo chessimg2pos: xác suất của hướng được model chọn (Trắng/Đen ở dưới)."

_ROW_RE = re.compile(r"^[1-8KQRBNPkqrbnp]+$")


class RecognitionError(Exception):
    """Lỗi nhận diện; ``code`` ổn định cho máy, ``str(e)`` là thông báo tiếng Việt (không chứa stack trace)."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class ModelNotReady(RecognitionError):
    pass


# ------------------------------------------------------------------ backend (chỉ phần này chạm vào upstream)
class Backend(Protocol):
    def version(self) -> str: ...
    def weights_version(self) -> str | None: ...
    def cache_dir(self) -> str: ...
    def local_weights(self) -> str | None: ...
    def download(self) -> str: ...
    def downloaded_bytes(self) -> int | None: ...
    def predict(self, image: Any, weights: str) -> Any: ...


def _is_onnx_dir(path: str) -> bool:
    return os.path.isdir(path) and all(os.path.isfile(os.path.join(path, f)) for f in _MODEL_FILES)


class Chessimg2posBackend:
    """Bọc API công khai của chessimg2pos 0.2.1 (+ hằng số tải model của ``chessimg2pos.v2.weights``)."""

    _import_lock = threading.Lock()
    _mods: tuple | None = None

    def _upstream(self):
        """Import chessimg2pos một lần, có khóa: hai luồng import đồng thời có thể gây _DeadlockError của importlib."""
        with Chessimg2posBackend._import_lock:
            if Chessimg2posBackend._mods is None:
                import chessimg2pos  # import muộn: mở UI không cần onnxruntime/model
                from chessimg2pos.v2 import weights
                Chessimg2posBackend._mods = (chessimg2pos, weights)
            return Chessimg2posBackend._mods

    def _weights_mod(self):
        return self._upstream()[1]

    def version(self) -> str:
        return str(getattr(self._upstream()[0], "__version__", ""))

    def weights_version(self) -> str | None:
        return getattr(self._weights_mod(), "V2_WEIGHTS_VERSION", None)

    def cache_dir(self) -> str:
        return self._weights_mod().CACHE

    def local_weights(self) -> str | None:
        """Thư mục ONNX đã có sẵn (biến môi trường hoặc cache), không tải gì. Không bao giờ nhận ``.pt``."""
        override = os.environ.get(WEIGHTS_ENV)
        if override:
            if not _is_onnx_dir(override):
                raise RecognitionError(
                    "weights_override_invalid",
                    f"{WEIGHTS_ENV} phải là thư mục chứa board.onnx và locator.onnx. "
                    "MoveTrace không dùng checkpoint .pt/PyTorch và không tải model từ đường dẫn/URL khác.")
            return override
        cache = self.cache_dir()
        return cache if _is_onnx_dir(cache) else None

    def download(self) -> str:
        # Hàm tải của upstream: URL release cố định, kiểm SHA-256 trước khi giải nén, ghi vào thư mục tạm rồi mới
        # chuyển vào cache (tải dở không để lại model hỏng).
        return self._weights_mod().download_v2_onnx(verbose=False)

    def downloaded_bytes(self) -> int | None:
        """Ước lượng số byte đã tải (kích thước file zip tạm của upstream). Chỉ để hiển thị tiến độ."""
        parent = os.path.dirname(self.cache_dir())
        sizes = []
        for p in glob.glob(os.path.join(parent, "tmp*", "v2.zip")):
            try:
                sizes.append(os.path.getsize(p))
            except OSError:
                pass
        return max(sizes) if sizes else None

    def predict(self, image: Any, weights: str) -> Any:
        if not _is_onnx_dir(weights):  # bảo đảm chỉ ONNX Runtime, không bao giờ .pt
            raise RecognitionError("weights_invalid", "Thư mục model ONNX không hợp lệ.")
        return self._upstream()[0].predict_fen(image, output_type="full", legality=False, weights=weights)


# ------------------------------------------------------------------ chuẩn hóa output upstream
def _expand_rows(placement: Any, field: str) -> list[str]:
    if not isinstance(placement, str):
        raise RecognitionError("bad_output", f"Output của model thiếu hoặc sai kiểu trường '{field}'.")
    rows = placement.split("/")
    out = []
    for row in rows:
        if not _ROW_RE.match(row):
            raise RecognitionError("bad_output", f"Trường '{field}' của model không phải vị trí quân FEN hợp lệ.")
        s = re.sub(r"[1-8]", lambda m: "." * int(m.group()), row)
        out.append(s)
    if len(out) != 8 or any(len(r) != 8 for r in out):
        raise RecognitionError("bad_output", f"Trường '{field}' của model không có đúng 8×8 ô.")
    return out


def _compress(rows: list[str]) -> str:
    return "/".join(re.sub(r"\.+", lambda m: str(len(m.group())), r) for r in rows)


def _flip(rows: list[str]) -> list[str]:
    return [r[::-1] for r in reversed(rows)]


def _prob(raw: dict, key: str) -> float | None:
    v = raw.get(key)
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not 0.0 <= v <= 1.0:
        raise RecognitionError("bad_output", f"Trường '{key}' của model không phải xác suất trong [0, 1].")
    return float(v)


def _corners(raw: dict) -> list[list[float]]:
    c = raw.get("board_corners")
    ok = isinstance(c, (list, tuple)) and len(c) == 4 and all(
        isinstance(p, (list, tuple)) and len(p) == 2 and all(
            isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in p) for p in c)
    if not ok:
        raise RecognitionError("bad_output", "Output của model thiếu hoặc sai trường 'board_corners' (4 góc x, y).")
    return [[round(float(x), 1), round(float(y), 1)] for x, y in c]


def _board_geometry_problem(corners: list[list[float]], size: tuple[int, int]) -> str | None:
    """Lý do coi là 'không thấy bàn cờ' (None nếu hình học hợp lý). Chỉ là kiểm tra thô, không chứng minh có bàn cờ."""
    w, h = size
    sides = [math.dist(corners[i], corners[(i + 1) % 4]) for i in range(4)]
    if min(sides) < MIN_BOARD_SIDE_PX:
        return f"vùng bàn cờ model tìm được quá nhỏ (cạnh ngắn nhất {min(sides):.0f} px < {MIN_BOARD_SIDE_PX:.0f} px)"
    if max(sides) / min(sides) > MAX_SIDE_RATIO:
        return "vùng bàn cờ model tìm được bị méo bất thường"
    tol = MAX_OUTSIDE_FRACTION * max(w, h)
    if any(x < -tol or y < -tol or x > w + tol or y > h + tol for x, y in corners):
        return "vùng bàn cờ model tìm được nằm ngoài ảnh"
    cross = []
    for i in range(4):
        (x0, y0), (x1, y1), (x2, y2) = corners[i], corners[(i + 1) % 4], corners[(i + 2) % 4]
        cross.append((x1 - x0) * (y2 - y1) - (y1 - y0) * (x2 - x1))
    if not (all(c > 0 for c in cross) or all(c < 0 for c in cross)):
        return "4 góc model trả về không tạo thành tứ giác lồi"
    return None


def _w(code: str, message: str) -> dict:
    return {"code": code, "message": message}


def _plausibility_warnings(rows: list[str]) -> list[dict]:
    cells = "".join(rows)
    out = []
    if all(ch == "." for ch in cells):
        out.append(_w("empty_board", "Model không thấy quân nào trên bàn cờ."))
        return out
    for king, side in (("K", "trắng"), ("k", "đen")):
        n = cells.count(king)
        if n != 1:
            out.append(_w("king_count", f"Model đọc được {n} vua {side} (thế cờ hợp lệ cần đúng 1)."))
    if any(ch in "Pp" for ch in rows[0] + rows[7]):
        out.append(_w("pawn_on_back_rank", "Model đọc được tốt ở hàng biên (hàng 1/8) — không thể có trong thế cờ hợp lệ."))
    for side, pieces, pawn in (("trắng", "KQRBNP", "P"), ("đen", "kqrbnp", "p")):
        if sum(cells.count(c) for c in pieces) > 16 or cells.count(pawn) > 8:
            out.append(_w("too_many_pieces", f"Model đọc được quá nhiều quân/tốt {side}."))
    return out


def normalize(raw: Any, image_size: tuple[int, int], recognizer: dict) -> dict:
    """Dict upstream -> cấu trúc nội bộ ổn định. Không sửa placement; thiếu/lệch hợp đồng -> RecognitionError."""
    if not isinstance(raw, dict):
        raise RecognitionError("upstream_api_changed", "chessimg2pos trả về kiểu dữ liệu không như hợp đồng (cần dict).")
    missing = [k for k in ("fen", "orientation", "board_corners") if k not in raw]
    if missing:
        raise RecognitionError("upstream_api_changed",
                               f"Output của chessimg2pos thiếu trường bắt buộc: {', '.join(missing)}. Không đoán giá trị thay thế.")
    changes = raw.get("legality_changes", 0)
    if changes not in (0, None, [], {}):
        raise RecognitionError("upstream_contract_violation",
                               "chessimg2pos báo đã sửa placement (legality_changes) dù đã gọi legality=False; kết quả bị từ chối.")
    ori = raw["orientation"]
    if ori not in ("white", "black"):
        raise RecognitionError("bad_output", f"Hướng bàn cờ do model trả về không hợp lệ ({ori!r}).")
    rows = _expand_rows(raw["fen"], "fen")
    if "fen_as_drawn" in raw and raw["fen_as_drawn"] is not None:
        drawn = _expand_rows(raw["fen_as_drawn"], "fen_as_drawn")
        if (_flip(drawn) if ori == "black" else drawn) != rows:
            raise RecognitionError("bad_output", "Output của model tự mâu thuẫn: 'fen' không khớp 'fen_as_drawn' với hướng đã báo.")
        drawn_provided = True
    else:  # tái dựng thứ tự ảnh từ fen + hướng (phép lật tất định, không đoán)
        drawn = _flip(rows) if ori == "black" else rows
        drawn_provided = False
    confidence = _prob(raw, "confidence")
    ori_conf = _prob(raw, "orientation_confidence")
    corners = _corners(raw)

    recog = {**recognizer}
    geo = _board_geometry_problem(corners, image_size)
    if geo:
        return {"status": "no_board", "reason": f"Không tìm thấy bàn cờ đáng tin trong ảnh: {geo}.",
                "board_corners": corners, "image_size": list(image_size), "confidence": confidence,
                "orientation_confidence": ori_conf, "recognizer": recog, "warnings": [], "placement": None,
                "fen_as_drawn": None, "cells": None, "orientation": None, "is_complete_fen": False}

    warnings: list[dict] = []
    if confidence is None:
        warnings.append(_w("confidence_missing", "Model không trả độ tin cậy; không có căn cứ nào cho thấy kết quả đáng tin — hãy kiểm tra từng ô."))
    elif confidence < LOW_CONFIDENCE:
        warnings.append(_w("low_confidence", f"Độ tin cậy thấp: ô kém chắc chắn nhất chỉ đạt {confidence:.2f} "
                           f"(< {LOW_CONFIDENCE}). Có thể có ô bị đọc sai — hãy đối chiếu từng ô với ảnh."))
    orientation_certain = ori_conf is not None and ori_conf >= LOW_ORIENTATION_CONFIDENCE
    if ori_conf is None:
        warnings.append(_w("orientation_confidence_missing", "Model không trả độ tin cậy của hướng bàn cờ — hãy tự chọn hướng."))
    elif not orientation_certain:
        warnings.append(_w("orientation_uncertain", f"Hướng bàn cờ không rõ (độ tin cậy {ori_conf:.2f} < {LOW_ORIENTATION_CONFIDENCE}) — hãy tự chọn hướng."))
    warnings.extend(_plausibility_warnings(rows))

    orientation = "white_bottom" if ori == "white" else "black_bottom"
    return {
        "status": "uncertain" if warnings else "ok",
        "recognizer": recog,
        "placement": _compress(rows),               # trường 1 FEN (góc nhìn Trắng), đúng như model trả, KHÔNG sửa
        "fen_as_drawn": _compress(drawn),
        "fen_as_drawn_from_model": drawn_provided,
        "cells": "".join(drawn),                    # 64 ô theo thứ tự ảnh (trên-trái), '.' = trống
        "orientation": orientation,                 # hướng model chọn
        "orientation_certain": orientation_certain,
        "orientation_confidence": ori_conf,
        "orientation_confidence_meaning": ORIENTATION_MEANING,
        "confidence": confidence,
        "confidence_meaning": CONFIDENCE_MEANING,
        "thresholds": {"low_confidence": LOW_CONFIDENCE, "low_orientation_confidence": LOW_ORIENTATION_CONFIDENCE},
        "board_corners": corners,
        "image_size": list(image_size),
        "warnings": warnings,
        "legality_correction": False,
        "is_complete_fen": False,  # chỉ là vị trí quân; metadata chưa có
    }


def open_image(data: bytes):
    """Bytes (đã qua ``image_input.inspect_image``) -> PIL RGB trong bộ nhớ, xoay theo EXIF như trình duyệt hiển thị."""
    from PIL import Image, ImageOps
    with Image.open(io.BytesIO(data)) as im:
        im = ImageOps.exif_transpose(im)
        im.load()
        return im.convert("RGB")


def _log(msg: str) -> None:
    print(f"movetrace-ui: {msg}", file=sys.stderr, flush=True)


# ------------------------------------------------------------------ quản lý model (một lần mỗi process)
class ModelManager:
    """Trạng thái model: idle -> preparing -> [downloading ->] loading -> ready | error. Thread-safe.

    - Không tải gì cho tới khi :meth:`ensure_started` được gọi (từ yêu cầu nhận diện đầu tiên).
    - Chỉ một luồng chuẩn bị model tại một thời điểm; lỗi -> ``error`` và lần nhận diện sau sẽ thử lại.
    - Suy luận được tuần tự hóa (một predictor dùng chung trong process).
    """

    def __init__(self, backend: Backend | None = None):
        self.backend: Backend = backend or Chessimg2posBackend()
        self._lock = threading.Lock()
        self._infer_lock = threading.Lock()
        self._state = "idle"
        self._error: dict | None = None
        self._weights: str | None = None
        self._since = time.monotonic()
        self._thread: threading.Thread | None = None
        self.prepare_count = 0  # số lần bắt đầu chuẩn bị (để test)

    # ---- trạng thái ----
    def _set(self, state: str, error: dict | None = None):
        with self._lock:
            self._state, self._error, self._since = state, error, time.monotonic()

    @property
    def state(self) -> str:
        return self._state

    def recognizer_info(self) -> dict:
        try:
            version = self.backend.version()
        except Exception:
            version = None
        try:
            wv = self.backend.weights_version()
        except Exception:
            wv = None
        return {"name": RECOGNIZER, "version": version, "pinned_version": PINNED_VERSION, "weights_version": wv,
                "backend": "onnxruntime", "legality_correction": False, "third_party": True, "license": LICENSE,
                "upstream": UPSTREAM_URL}

    def status(self) -> dict:
        with self._lock:
            state, error, since = self._state, self._error, self._since
        cached = None
        if state in ("idle", "error", "preparing"):
            try:
                cached = self.backend.local_weights() is not None
            except RecognitionError:
                cached = False
            except Exception:
                cached = None
        st = {"state": state, "cached": True if state in ("loading", "ready") else cached,
              "elapsed_s": round(time.monotonic() - since, 1), "error": error,
              "approx_total_bytes": APPROX_MODEL_BYTES, "downloaded_bytes": None,
              "recognizer": self.recognizer_info()}
        if state == "downloading":
            try:
                st["downloaded_bytes"] = self.backend.downloaded_bytes()
            except Exception:
                pass
        return st

    def ensure_started(self) -> dict:
        """Bắt đầu chuẩn bị model nếu chưa (idle/error). Idempotent; không chặn."""
        with self._lock:
            if self._state in ("idle", "error"):
                self._state, self._error, self._since = "preparing", None, time.monotonic()
                self.prepare_count += 1
                self._thread = threading.Thread(target=self._prepare, name="movetrace-model", daemon=True)
                self._thread.start()
        return self.status()

    def wait(self, timeout: float | None = None) -> str:
        t = self._thread
        if t is not None:
            t.join(timeout)
        return self._state

    def _prepare(self):
        try:
            self._check_version()
            weights = self.backend.local_weights()
            if weights is None:
                self._check_disk()
                self._set("downloading")
                weights = self._download()
            self._set("loading")
            self._load(weights)
            with self._lock:
                self._weights = weights
            self._set("ready")
        except RecognitionError as e:
            self._set("error", {"code": e.code, "message": str(e)})
        except Exception as e:  # không lộ stack trace qua API; chỉ ghi một dòng ra console của server local
            _log(f"chuẩn bị model thất bại: {type(e).__name__}: {e}")
            self._set("error", {"code": "model_prepare_failed", "message": "Chuẩn bị model thất bại do lỗi không xác định."})

    def _check_version(self):
        try:
            v = self.backend.version()
        except ImportError as e:
            raise RecognitionError("recognizer_missing",
                                   'Chưa cài chessimg2pos. Cài bằng: pip install -e ".[vision]"') from e
        if v != PINNED_VERSION:
            raise RecognitionError("recognizer_version_mismatch",
                                   f"chessimg2pos đang cài là {v!r}, MoveTrace chỉ hỗ trợ bản ghim {PINNED_VERSION}.")

    def _check_disk(self):
        parent = os.path.dirname(self.backend.cache_dir())
        probe = parent
        while probe and not os.path.exists(probe):
            probe = os.path.dirname(probe)
        try:
            free = shutil.disk_usage(probe or ".").free
        except OSError:
            return
        if free < MIN_FREE_BYTES:
            raise RecognitionError("disk_full", f"Không đủ dung lượng đĩa để tải model (còn {free // 2**20} MB, cần khoảng "
                                                f"{MIN_FREE_BYTES // 2**20} MB tại {parent}).")

    def _download(self) -> str:
        try:
            import requests
            net_errors: tuple = (requests.exceptions.RequestException,)
            timeout_errors: tuple = (requests.exceptions.Timeout,)
        except ImportError:  # pragma: no cover - requests là dependency của chessimg2pos
            net_errors, timeout_errors = (), ()
        import zipfile
        try:
            self.backend.download()
        except timeout_errors as e:
            raise RecognitionError("download_timeout", "Tải model quá thời gian chờ. Kiểm tra mạng rồi thử lại.") from e
        except net_errors as e:
            raise RecognitionError("network_error", "Không kết nối được tới máy chủ tải model (GitHub). Kiểm tra mạng rồi thử lại.") from e
        except zipfile.BadZipFile as e:
            raise RecognitionError("bad_archive", "File model tải về không giải nén được.") from e
        except OSError as e:
            if e.errno in (errno.ENOSPC, getattr(errno, "EDQUOT", -1)):
                raise RecognitionError("disk_full", "Hết dung lượng đĩa khi tải/giải nén model.") from e
            raise RecognitionError("download_failed", "Không ghi được model vào thư mục cache.") from e
        except RuntimeError as e:
            text = str(e)
            if "SHA-256" in text:
                raise RecognitionError("hash_mismatch", "Model tải về không khớp SHA-256 được ghim nên KHÔNG được dùng. Hãy thử lại.") from e
            m = re.search(r"HTTP (\d{3})", text)
            if m:
                raise RecognitionError("http_error", f"Máy chủ tải model trả lỗi HTTP {m.group(1)}.") from e
            if "not found" in text:
                raise RecognitionError("bad_archive", "Gói model tải về thiếu file board.onnx/locator.onnx.") from e
            raise RecognitionError("download_failed", "Tải model thất bại.") from e
        weights = self.backend.local_weights()  # xác nhận lại từ cache: đủ board.onnx + locator.onnx
        if weights is None:
            raise RecognitionError("download_failed", "Tải xong nhưng không thấy board.onnx/locator.onnx trong cache.")
        return weights

    def _load(self, weights: str):
        """Nạp model bằng một lần suy luận trên ảnh trống (kết quả bỏ đi) qua đúng API predict_fen."""
        from PIL import Image
        try:
            with self._infer_lock:
                self.backend.predict(Image.new("RGB", (256, 256), (128, 128, 128)), weights)
        except RecognitionError:
            raise
        except ImportError as e:
            raise RecognitionError("runtime_missing", "Thiếu onnxruntime để chạy model.") from e
        except MemoryError as e:
            raise RecognitionError("model_load_failed", "Không đủ bộ nhớ để nạp model.") from e
        except Exception as e:
            raise RecognitionError("model_load_failed", "Không nạp được model ONNX (file hỏng hoặc onnxruntime không tương thích).") from e

    # ---- nhận diện ----
    def recognize(self, data: bytes) -> dict:
        """Nhận diện ảnh (bytes đã kiểm tra). Model chưa sẵn sàng -> ModelNotReady (không có kết quả giả)."""
        with self._lock:
            ready, weights = self._state == "ready", self._weights
        if not ready or weights is None:
            raise ModelNotReady("model_not_ready", "Model chưa sẵn sàng; chưa có kết quả nhận diện.")
        try:
            image = open_image(data)
        except Exception as e:
            raise RecognitionError("decode_failed", "Không giải mã được ảnh để nhận diện.") from e
        try:
            with self._infer_lock:
                raw = self.backend.predict(image, weights)
        except RecognitionError:
            raise
        except Exception as e:
            raise RecognitionError("model_error", "Model gặp lỗi khi nhận diện ảnh này; không có kết quả.") from e
        return normalize(raw, image.size, self.recognizer_info())

