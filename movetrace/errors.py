"""Các lỗi có chủ đích của MoveTrace (thông điệp tiếng Việt, hiển thị trực tiếp cho người dùng)."""


class MoveTraceError(Exception):
    """Lớp cha của mọi lỗi do MoveTrace chủ động ném ra."""


class InvalidFenError(MoveTraceError):
    """Chuỗi FEN sai định dạng (không parse được)."""


class InvalidPositionError(MoveTraceError):
    """FEN parse được nhưng thế cờ không hợp lệ theo luật (vd. thiếu vua)."""


class GameOverError(MoveTraceError):
    """Thế cờ đã kết thúc (chiếu hết / hòa bí): không còn nước đi hợp lệ."""

    def __init__(self, message: str, reason: str):
        super().__init__(message)
        self.reason = reason  # "checkmate" | "stalemate"


class EngineError(MoveTraceError):
    """Lớp cha của các lỗi engine."""


class EngineNotFoundError(EngineError):
    """Không tìm thấy binary Stockfish."""


class EngineStartError(EngineError):
    """Engine không khởi động được hoặc không nói UCI."""


class EngineTimeoutError(EngineError):
    """Phân tích vượt quá thời gian cho phép."""


class EngineCommunicationError(EngineError):
    """Lỗi giao tiếp UCI / engine chết giữa chừng / kết quả không dùng được."""
