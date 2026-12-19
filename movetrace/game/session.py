"""Điều phối một lượt theo dõi ván: ảnh -> nhận diện -> suy ra nước -> nhận xét -> phân tích/giải thích.

Python thuần; mọi thành phần nặng được tiêm vào (test không cần model, Stockfish hay Qt):
  * ``recognize(image_bytes) -> dict``: kết quả đã chuẩn hóa của ``movetrace.ui.recognition`` (D-037).
  * ``analyze(fen) -> EvidencePackage``: ``movetrace.app.analyze`` (không đổi).
  * ``explain(fen) -> ExplainOutput``: ``movetrace.app.explain`` (Phase 5, không đổi); lỗi -> dùng ``analyze``.
Mọi lỗi được trả về trong :class:`TurnReport` (không ném ra ngoài), để giao diện không bao giờ sập vì một lần chụp.
"""
from __future__ import annotations

import dataclasses
import re
from dataclasses import dataclass, field
from typing import Callable

import chess

from ..errors import EngineError, GameOverError, MoveTraceError
from ..schema import EvidencePackage
from .inference import InferenceLimits
from .mistakes import MistakeThresholds, detect_mistakes
from .review import MoveReview, ReviewThresholds, review_move
from .tracker import GameTracker, InvalidPlacement, Observation, color_name

Recognize = Callable[[bytes], dict]
Analyze = Callable[[str], EvidencePackage]
Explain = Callable[[str], object]

CACHE_LIMIT = 64


@dataclass
class TurnReport:
    status: str                                   # "ok" | "warning" | "error"
    message: str                                  # một câu ngắn cho trạng thái mascot
    stage: str | None = None                      # nơi lỗi: recognition|tracking|analysis
    observation: Observation | None = None
    recognition_warnings: list[str] = field(default_factory=list)
    review: MoveReview | None = None
    review_error: str | None = None
    analysis: EvidencePackage | None = None
    explanation_text: str | None = None
    explanation_error: str | None = None
    terminal: str | None = None                   # thế cờ hiện tại đã kết thúc ván (theo luật cờ)
    player_to_move: bool = True
    player: chess.Color = chess.WHITE
    move_list: list[str] = field(default_factory=list)


def _expand(placement: str) -> list[str]:
    return [re.sub(r"[1-8]", lambda m: "." * int(m.group()), r) for r in placement.split("/")]


def _compress(rows: list[str]) -> str:
    return "/".join(re.sub(r"\.+", lambda m: str(len(m.group())), r) for r in rows)


def placement_for_player(recognition: dict, player: chess.Color) -> str:
    """Vị trí quân (góc nhìn Trắng) từ thứ tự ô TRONG ẢNH, với giả định quân của người chơi ở phía dưới
    (mặc định của chess.com) [Mặc định Dev]. Không dùng hướng do model đoán."""
    drawn = recognition.get("fen_as_drawn")
    if not isinstance(drawn, str):
        raise ValueError("Kết quả nhận diện thiếu vị trí quân theo ảnh.")
    rows = _expand(drawn)
    if player == chess.BLACK:
        rows = [r[::-1] for r in reversed(rows)]
    return _compress(rows)


def _terminal(board: chess.Board) -> str | None:
    if board.is_checkmate():
        return "checkmate"
    if board.is_stalemate():
        return "stalemate"
    if board.is_insufficient_material():
        return "insufficient_material"
    return None


class GameSession:
    def __init__(self, recognize: Recognize, analyze: Analyze, explain: Explain | None = None, *,
                 limits: InferenceLimits = InferenceLimits(), thresholds: ReviewThresholds = ReviewThresholds(),
                 mistakes: MistakeThresholds | None = MistakeThresholds()):
        self._recognize = recognize
        self._analyze = analyze
        self._explain = explain
        self.limits = limits
        self.thresholds = thresholds
        self.mistakes = mistakes  # None = tắt phát hiện lỗi
        self.tracker: GameTracker | None = None
        self._cache: dict[str, EvidencePackage] = {}
        self.last_report: TurnReport | None = None

    # ---- ván ----
    @property
    def active(self) -> bool:
        return self.tracker is not None

    def start(self, player: chess.Color) -> None:
        self.tracker = GameTracker(player, self.limits)
        self._cache.clear()
        self.last_report = None

    def end(self) -> None:
        self.tracker = None
        self._cache.clear()
        self.last_report = None

    # ---- phân tích có cache (theo FEN đầy đủ) ----
    def _analysis(self, fen: str) -> EvidencePackage:
        pkg = self._cache.get(fen)
        if pkg is None:
            pkg = self._analyze(fen)
            self._remember(fen, pkg)
        return pkg

    def _remember(self, fen: str, pkg: EvidencePackage) -> None:
        self._cache[fen] = pkg
        while len(self._cache) > CACHE_LIMIT:
            self._cache.pop(next(iter(self._cache)))

    # ---- một lượt ----
    def process_capture(self, image: bytes) -> TurnReport:
        try:
            rep = self._process(image)
        except Exception as e:  # lưới an toàn cuối: không bao giờ ném ra giao diện
            rep = TurnReport("error", f"Lỗi không mong muốn ({type(e).__name__}); trạng thái ván có thể chưa cập nhật.",
                             stage="internal")
        if self.tracker is not None:
            rep.player = self.tracker.player
            rep.move_list = self.tracker.move_list()
        self.last_report = rep
        return rep

    def _process(self, image: bytes) -> TurnReport:
        tr = self.tracker
        if tr is None:
            return TurnReport("error", "Chưa bắt đầu theo dõi ván nào.", stage="tracking")
        # 1. nhận diện
        try:
            rec = self._recognize(image)
        except Exception as e:  # RecognitionError mang thông báo tiếng Việt; lỗi khác: chỉ tên lỗi
            msg = str(e) if getattr(e, "code", None) else f"Nhận diện thất bại ({type(e).__name__})."
            return TurnReport("error", msg, stage="recognition")
        if rec.get("status") == "no_board":
            return TurnReport("error", rec.get("reason") or "Không tìm thấy bàn cờ trong vùng đã chọn.", stage="recognition")
        warnings = [w.get("message", "") for w in rec.get("warnings") or [] if isinstance(w, dict)]
        expected = "white_bottom" if tr.player == chess.WHITE else "black_bottom"
        if rec.get("orientation_certain") and rec.get("orientation") not in (None, expected):
            warnings.append("Model cho rằng bàn cờ đang quay ngược với màu bạn chọn; MoveTrace vẫn đọc theo màu bạn chọn "
                            "(quân của bạn ở phía dưới).")
        # 2. suy ra nước
        try:
            placement = placement_for_player(rec, tr.player)
            obs = tr.observe(placement)
        except InvalidPlacement as e:
            return TurnReport("error", f"Bàn cờ nhận diện được không tạo thành thế cờ hợp lệ ({e}; có thể nhận diện sai). "
                              "Ván đang theo dõi giữ nguyên; hãy thử bấm lại.", stage="tracking", recognition_warnings=warnings)
        except ValueError as e:
            return TurnReport("error", f"Không đọc được vị trí quân: {e}", stage="tracking", recognition_warnings=warnings)
        rep = TurnReport("ok", "", observation=obs, recognition_warnings=warnings)
        board = chess.Board(obs.fen)
        # 3. nhận xét nước của người chơi (chỉ khi mạch liền)
        pm = obs.player_move if obs.chain_intact else None
        if pm is not None:
            try:
                before = self._analysis(pm.fen_before)
                after_board = chess.Board(pm.fen_after)
                after = None if _terminal(after_board) else self._analysis(pm.fen_after)
                rep.review = self._with_mistakes(review_move(tr.player, pm.fen_before, pm.uci, before, after,
                                                             self.thresholds), before, after)
            except MoveTraceError as e:
                rep.review_error = str(e)
            except ValueError as e:
                rep.review_error = f"Không nhận xét được nước của bạn: {e}"
        # 4. thế cờ hiện tại
        rep.terminal = _terminal(board)
        rep.player_to_move = board.turn == tr.player
        if rep.terminal is None and rep.player_to_move:
            try:
                rep.analysis = self._current(obs.fen, rep)
            except GameOverError as e:
                rep.terminal = e.reason
            except MoveTraceError as e:
                rep.status, rep.stage = "error", "analysis"
                rep.message = f"Không phân tích được thế cờ: {e}"
                return rep
        rep.status, rep.message = _summarize(rep, tr.player)
        return rep

    def _with_mistakes(self, review: MoveReview, before: EvidencePackage, after: EvidencePackage | None) -> MoveReview:
        """Gắn kết quả phát hiện lỗi; lỗi khi phát hiện không làm mất nhận xét nước."""
        if self.mistakes is None:
            return review
        try:
            found = detect_mistakes(review, before, after, self.mistakes)
        except Exception as e:
            return dataclasses.replace(review, mistakes_error=f"Không kiểm được lỗi ({type(e).__name__}: {e}).")
        return dataclasses.replace(review, mistakes=found)

    def _current(self, fen: str, rep: TurnReport) -> EvidencePackage:
        if self._explain is not None:
            try:
                out = self._explain(fen)
                pkg = out.evidence_package
                from ..narrator import format_explanation
                rep.explanation_text = format_explanation(out.explain_bundle.explanations)
                self._remember(fen, pkg)
                return pkg
            except (GameOverError, EngineError):
                raise  # lỗi Stockfish / ván kết thúc: phân tích lại cũng vậy
            except MoveTraceError as e:
                rep.explanation_error = str(e)
            except Exception as e:  # NarrationError, lỗi validation...: vẫn phân tích được, chỉ thiếu giải thích
                rep.explanation_error = f"Không tạo được giải thích ({type(e).__name__})."
        return self._analysis(fen)


def _summarize(rep: TurnReport, player: chess.Color) -> tuple[str, str]:
    obs = rep.observation
    warn = bool(rep.recognition_warnings) or not obs.chain_intact or bool(obs.assumed_fields)
    if rep.terminal:
        return "warning" if warn else "ok", "Ván đã kết thúc theo luật cờ."
    if not rep.player_to_move:
        return "warning", f"Chưa đến lượt bạn ({color_name(player)}); bấm lại sau khi đối thủ đi."
    best = rep.analysis.best_move.san if rep.analysis else "?"
    lead = {"ambiguous": "Nhiều cách suy ra nước đi cùng khớp — không chấm các nước đã qua. ",
            "chain_break": "Không suy ra được các nước đã đi (đứt mạch) — không chấm các nước đã qua. "}.get(obs.kind, "")
    return ("warning" if warn else "ok"), f"{lead}Nước nên đi: {best}."
