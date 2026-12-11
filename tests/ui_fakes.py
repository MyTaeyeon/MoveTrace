"""Backend giả cho ModelManager (không cần model thật/mạng). Output mô phỏng đúng hợp đồng chessimg2pos 0.2.1 output_type="full"."""
from __future__ import annotations

import threading
import time

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR"
MID = "r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R"   # Trắng đi tiếp, chưa kết thúc


def flip(p: str) -> str:
    import re
    rows = [re.sub(r"[1-8]", lambda m: "1" * int(m.group()), r) for r in p.split("/")]
    rows = [r[::-1] for r in reversed(rows)]
    return "/".join(re.sub(r"1+", lambda m: str(len(m.group())), r) for r in rows)


def raw(fen=START, orientation="white", confidence=0.995, orientation_confidence=0.999, size=(400, 400), **extra):
    w, h = size
    drawn = flip(fen) if orientation == "black" else fen
    d = {"fen": fen, "fen_as_drawn": drawn, "orientation": orientation, "orientation_confidence": orientation_confidence,
         "confidence": confidence, "board_corners": [[10.0, 10.0], [w - 10.0, 10.0], [w - 10.0, h - 10.0], [10.0, h - 10.0]],
         "legality_changes": 0}
    d.update(extra)
    return {k: v for k, v in d.items() if v is not _DROP}


_DROP = object()
DROP = _DROP


def scenario(size):
    """Kết quả giả theo chiều rộng ảnh (để test trình duyệt chọn kịch bản bằng kích thước ảnh)."""
    w, h = size
    table = {
        300: lambda: raw(START, size=size),
        301: lambda: raw(MID, "black", size=size),
        302: lambda: raw(MID, size=size, confidence=0.61),
        303: lambda: raw("8/8/8/8/8/8/8/8", size=size, board_corners=[[150, 150], [160, 150], [160, 160], [150, 160]]),
        304: lambda: (_ for _ in ()).throw(RuntimeError("onnx boom /secret/path")),
        305: lambda: raw(MID, "black", size=size, orientation_confidence=0.55),
        306: lambda: raw(MID, size=size, confidence=DROP),
    }
    f = table.get(w)
    return f() if f else raw(START, size=size)


class FakeBackend:
    def __init__(self, cached=True, version="0.2.1", download_steps=0, download_errors=(), load_error=None,
                 predict=scenario, predict_delay=0.0):
        self.cached = cached
        self._version = version
        self.download_steps = download_steps
        self.download_errors = list(download_errors)
        self.load_error = load_error
        self._predict = predict
        self.predict_delay = predict_delay
        self.download_calls = 0
        self.predict_calls: list[tuple] = []
        self._bytes = None
        self.active = 0
        self.max_active = 0
        self._mu = threading.Lock()
        self.release = threading.Event()
        self.release.set()

    def version(self):
        return self._version

    def weights_version(self):
        return "0.2.0"

    def cache_dir(self):
        return "/nonexistent-movetrace-test/chessimg2pos/0.2.0/v2"

    def local_weights(self):
        return "FAKE_ONNX_DIR" if self.cached else None

    def download(self):
        self.download_calls += 1
        if self.download_errors:
            raise self.download_errors.pop(0)
        for i in range(self.download_steps):
            self._bytes = (i + 1) * 10 * 1024 * 1024
            time.sleep(0.15)
        self.release.wait(10)
        self.cached = True
        return "FAKE_ONNX_DIR"

    def downloaded_bytes(self):
        return self._bytes

    def predict(self, image, weights):
        with self._mu:
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        try:
            self.predict_calls.append((image.size, weights))
            if self.predict_delay:
                time.sleep(self.predict_delay)
            if image.size == (256, 256) and self.load_error is not None:  # lần nạp/khởi động
                raise self.load_error
            return self._predict(image.size)
        finally:
            with self._mu:
                self.active -= 1
