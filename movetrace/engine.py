"""Engine Adapter: chạy Stockfish (binary) qua UCI bằng python-chess."""

from __future__ import annotations

import os
import shutil
import threading
from dataclasses import dataclass, field
from typing import Callable

import chess
import chess.engine

from .errors import (
    EngineCommunicationError,
    EngineNotFoundError,
    EngineStartError,
    EngineTimeoutError,
)

ENV_PATH = "MOVETRACE_STOCKFISH"
# Thư mục Debian/Ubuntu đặt gói apt `stockfish` (không nằm trong PATH mặc định).
_FALLBACK_DIRS = ("/usr/games",)
# Bản Stockfish cài cục bộ trong repo (tools/stockfish/**, git bỏ qua).
_LOCAL_TOOLS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "stockfish")


def _find_local_stockfish() -> str | None:
    if not os.path.isdir(_LOCAL_TOOLS_DIR):
        return None
    for root, _dirs, files in os.walk(_LOCAL_TOOLS_DIR):
        for name in sorted(files):
            low = name.lower()
            if low.startswith("stockfish") and (low.endswith(".exe") or low == "stockfish"):
                return os.path.join(root, name)
    return None


@dataclass(frozen=True)
class EngineConfig:
    path: str | None = None  # None -> $MOVETRACE_STOCKFISH -> PATH
    depth: int = 16
    multipv: int = 1
    threads: int = 1
    hash_mb: int = 64
    timeout: float = 60.0  # giây, giới hạn cứng cho một lần phân tích


@dataclass(frozen=True)
class EngineLine:
    rank: int
    depth: int
    seldepth: int | None
    score: chess.engine.PovScore
    pv: list[chess.Move]


@dataclass(frozen=True)
class EngineResult:
    engine_name: str
    config: EngineConfig
    lines: list[EngineLine] = field(default_factory=list)

    @property
    def best_move(self) -> chess.Move:
        """Nước tốt nhất = nước đầu của PV #1 (không lấy từ nguồn khác)."""
        return self.lines[0].pv[0]


def resolve_stockfish_path(path: str | None = None) -> str:
    candidate = path or os.environ.get(ENV_PATH)
    if candidate:
        if shutil.which(candidate) is None and not os.path.isfile(candidate):
            raise EngineNotFoundError(f"Không tìm thấy Stockfish tại '{candidate}'.")
        return candidate
    found = shutil.which("stockfish")
    if found:
        return found
    for d in _FALLBACK_DIRS:
        p = os.path.join(d, "stockfish")
        if os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    local = _find_local_stockfish()
    if local:
        return local
    raise EngineNotFoundError(
        f"Không tìm thấy Stockfish. Cài Stockfish rồi đặt biến môi trường {ENV_PATH}=/đường/dẫn/stockfish "
        "hoặc thêm vào PATH (xem README)."
    )


class StockfishAdapter:
    """Mỗi lần `analyse` mở một tiến trình Stockfish và luôn đóng nó khi xong/lỗi."""

    def __init__(
        self,
        config: EngineConfig | None = None,
        popen: Callable[..., chess.engine.SimpleEngine] | None = None,
    ):
        self.config = config or EngineConfig()
        # `popen` cho phép test thay bằng engine giả.
        self._custom_popen = popen is not None
        self._popen = popen or chess.engine.SimpleEngine.popen_uci

    def analyse(self, board: chess.Board) -> EngineResult:
        cfg = self.config
        if not any(board.legal_moves):
            raise EngineCommunicationError("Thế cờ không còn nước đi hợp lệ; không gọi engine.")
        path = (cfg.path or "stockfish") if self._custom_popen else resolve_stockfish_path(cfg.path)

        try:
            engine = self._popen(path, timeout=15.0)
        except FileNotFoundError as exc:
            raise EngineNotFoundError(f"Không chạy được Stockfish '{path}': {exc}") from exc
        except PermissionError as exc:
            raise EngineStartError(f"Không có quyền chạy '{path}': {exc}") from exc
        except (chess.engine.EngineError, chess.engine.EngineTerminatedError, OSError, TimeoutError) as exc:
            raise EngineStartError(f"Stockfish không khởi động được hoặc không nói UCI: {exc!r}") from exc

        timed_out = threading.Event()

        def _kill() -> None:
            timed_out.set()
            try:
                engine.close()
            except Exception:  # noqa: BLE001 - best effort
                pass

        watchdog = threading.Timer(cfg.timeout, _kill)
        watchdog.daemon = True
        try:
            watchdog.start()
            try:
                self._configure(engine)
                infos = engine.analyse(board, chess.engine.Limit(depth=cfg.depth), multipv=cfg.multipv)
                name = engine.id.get("name", "unknown")
            except (chess.engine.EngineTerminatedError, chess.engine.EngineError, TimeoutError, OSError) as exc:
                if timed_out.is_set():
                    raise EngineTimeoutError(f"Phân tích vượt quá {cfg.timeout:g}s và đã bị dừng.") from exc
                raise EngineCommunicationError(f"Lỗi giao tiếp với Stockfish: {exc!r}") from exc
        finally:
            watchdog.cancel()
            self._close(engine)

        if timed_out.is_set():
            raise EngineTimeoutError(f"Phân tích vượt quá {cfg.timeout:g}s.")
        return EngineResult(engine_name=name, config=cfg, lines=self._to_lines(board, infos))

    def _configure(self, engine: chess.engine.SimpleEngine) -> None:
        cfg = self.config
        options = {"Threads": cfg.threads, "Hash": cfg.hash_mb}
        engine.configure({k: v for k, v in options.items() if k in engine.options})

    @staticmethod
    def _close(engine: chess.engine.SimpleEngine) -> None:
        try:
            engine.quit()
        except Exception:  # noqa: BLE001
            try:
                engine.close()
            except Exception:  # noqa: BLE001
                pass

    @staticmethod
    def _to_lines(board: chess.Board, infos) -> list[EngineLine]:
        if isinstance(infos, dict):
            infos = [infos]
        lines: list[EngineLine] = []
        for i, info in enumerate(infos, start=1):
            pv = info.get("pv")
            score = info.get("score")
            if not pv or score is None or "depth" not in info:
                raise EngineCommunicationError("Engine trả về kết quả thiếu PV, score hoặc depth.")
            lines.append(EngineLine(rank=info.get("multipv", i), depth=info["depth"], seldepth=info.get("seldepth"), score=score, pv=list(pv)))
        lines.sort(key=lambda l: l.rank)
        return lines
