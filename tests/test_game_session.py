"""Điều phối lượt theo dõi ván + nhận xét nước + văn bản mascot (engine/nhận diện giả; không cần Qt/Stockfish)."""
from __future__ import annotations

import chess
import pytest

from movetrace.errors import EngineNotFoundError
from movetrace.game.report import explanation_text, summary_text
from movetrace.game.review import ReviewThresholds, review_move
from movetrace.game.session import GameSession, placement_for_player
from movetrace.ui.recognition import RecognitionError

from .game_fakes import ScriptedPipeline, fen4, play, recognition

W, B = chess.WHITE, chess.BLACK
START4 = fen4(chess.STARTING_FEN)


class Feed:
    """recognize() giả: trả lần lượt các kết quả đã xếp hàng."""

    def __init__(self):
        self.queue = []

    def push(self, item):
        self.queue.append(item)

    def __call__(self, image: bytes):
        item = self.queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def make(table=None, explain=True, player=W, **kw):
    pipe = ScriptedPipeline(table)
    feed = Feed()
    s = GameSession(feed, pipe.analyze, pipe.explain if explain else None, **kw)
    s.start(player)
    return s, feed, pipe


def shot(s, feed, board_or_placement, player=None, **kw):
    pl = board_or_placement.board_fen() if isinstance(board_or_placement, chess.Board) else board_or_placement
    feed.push(recognition(pl, player if player is not None else s.tracker.player, **kw))
    return s.process_capture(b"png")


# ---------------------------------------------------------------- luồng bình thường
def test_start_position_suggests_move_with_explanation():
    s, feed, pipe = make({START4: (["e2e4", "e7e5"], 30)})
    rep = shot(s, feed, chess.Board())
    assert rep.status == "ok" and rep.observation.kind == "unchanged"
    assert rep.analysis.best_move.uci == "e2e4" and rep.review is None
    assert rep.explanation_text and "Giải thích" in rep.explanation_text
    text = summary_text(rep)
    assert "Thế cờ không đổi" in text and "Nước nên đi bây giờ: e4 (e2e4)" in text and "GIẢ ĐỊNH" not in text
    assert explanation_text(rep) == rep.explanation_text


def test_player_move_reviewed_against_best_move_with_thresholds():
    after_e4 = fen4(play("e4").fen())
    s, feed, pipe = make({START4: (["d2d4"], 40), after_e4: (["e7e5"], -10)})
    shot(s, feed, chess.Board())
    rep = shot(s, feed, play("e4", "e5"))
    r = rep.review
    assert r.player_move_san == "e4" and r.best_move_san == "d4"
    assert r.eval_best.value == 40 and r.eval_after.value == 10  # góc nhìn người chơi (Trắng)
    assert r.loss_cp == 30 and r.category == "small"
    assert pipe.calls.count(START4) == 1  # phân tích thế trước lấy lại từ cache của lần bấm trước
    text = summary_text(rep)
    assert "Nước suy ra được: 1. e4 (bạn), 1... e5 (đối thủ)." in text
    assert "Chênh lệch 30 cp" in text and "[Mặc định Dev, chờ PO chốt]" in text
    # cùng dữ liệu, ngưỡng khác -> nhóm khác (ngưỡng cấu hình được)
    s2, feed2, _ = make({START4: (["d2d4"], 40), after_e4: (["e7e5"], -10)}, thresholds=ReviewThresholds(10, 20, 30))
    assert shot(s2, feed2, play("e4", "e5")).review.category == "blunder"


@pytest.mark.parametrize("loss,cat", [(49, "small"), (50, "inaccuracy"), (100, "mistake"), (299, "mistake"), (300, "blunder")])
def test_threshold_boundaries(loss, cat):
    assert ReviewThresholds().classify(loss) == cat


def test_after_eval_higher_than_best_is_zero_with_note():
    after_e4 = fen4(play("e4").fen())
    s, feed, _ = make({START4: (["d2d4"], 20), after_e4: (["e7e5"], -35)})
    r = shot(s, feed, play("e4", "e5")).review
    assert r.loss_cp == 0 and r.category == "small" and any("sai số" in n for n in r.notes)


def test_threshold_validation():
    with pytest.raises(ValueError):
        ReviewThresholds(100, 50, 300)


def test_best_move_played_is_not_scored_by_subtraction():
    after_e4 = fen4(play("e4").fen())
    s, feed, _ = make({START4: (["e2e4"], 40), after_e4: (["e7e5"], 5)})
    rep = shot(s, feed, play("e4", "e5"))
    assert rep.review.category == "best" and rep.review.loss_cp is None
    assert "trùng nước tốt nhất" in summary_text(rep)


def test_mate_scores_are_not_classified():
    after_e4 = fen4(play("e4").fen())
    s, feed, _ = make({START4: (["d2d4"], ("mate", 5)), after_e4: (["e7e5"], -20)})
    rep = shot(s, feed, play("e4", "e5"))
    assert rep.review.category is None and rep.review.loss_cp is None
    assert any("chiếu hết" in n for n in rep.review.notes)


def test_player_move_that_mates_is_reported_from_rules():
    seq = ["f3", "e5", "g4"]
    before = fen4(play(*seq).fen())
    s, feed, pipe = make({before: (["d8h4"], ("mate", 1))}, player=B)
    shot(s, feed, play("f3"))
    shot(s, feed, play("f3", "e5", "g4"))
    rep = shot(s, feed, play(*seq, "Qh4#"))
    assert rep.review.category == "best" and rep.review.terminal == "checkmate" and rep.review.eval_after is None
    assert rep.terminal == "checkmate" and rep.analysis is None
    assert "Ván đã kết thúc: chiếu hết" in summary_text(rep)


def test_not_players_turn_reviews_but_does_not_suggest():
    s, feed, pipe = make()
    rep = shot(s, feed, play("e4"))
    assert rep.status == "warning" and not rep.player_to_move and rep.analysis is None
    assert rep.review is not None and rep.review.player_move_san == "e4"
    assert "Chưa đến lượt bạn" in summary_text(rep)


def test_black_player_reads_flipped_board():
    s, feed, _ = make(player=B)
    rep = shot(s, feed, play("e4"))
    assert rep.observation.added[0].san == "e4" and rep.player_to_move and rep.analysis is not None
    assert summary_text(rep).startswith("Bạn cầm Đen.")


def test_placement_for_player_uses_image_order_not_model_orientation():
    pl = play("e4").board_fen()
    rec = recognition(pl, B, orientation="white_bottom")  # model đoán sai hướng
    assert placement_for_player(rec, B) == pl


def test_orientation_disagreement_is_warned():
    s, feed, _ = make()
    rep = shot(s, feed, chess.Board(), orientation="black_bottom")
    assert rep.status == "warning" and any("quay ngược" in w for w in rep.recognition_warnings)


# ---------------------------------------------------------------- đứt mạch / mơ hồ / takeback
def test_chain_break_analyzes_current_marks_assumptions_and_skips_review():
    s, feed, _ = make()
    shot(s, feed, chess.Board())
    rep = shot(s, feed, play("e4", "e5", "Nf3", "Nc6"))
    assert rep.status == "warning" and rep.observation.kind == "chain_break"
    assert rep.review is None and rep.analysis is not None
    text = summary_text(rep)
    assert "đứt mạch" in text and "GIẢ ĐỊNH" in text and "lượt đi" in text and "quyền nhập thành" in text
    assert "đứt mạch" in rep.message


def test_ambiguous_does_not_guess():
    start = "r3k2r/pppppppp/8/8/8/8/PPPPPPPP/R3K2R w KQkq - 0 1"
    s, feed, _ = make()
    s.tracker = s.tracker.__class__(W, start_fen=start)
    shot(s, feed, play("Kf1", "Kf8", fen=start))
    rep = shot(s, feed, play(fen=start))
    assert rep.observation.kind == "ambiguous" and rep.review is None and rep.status == "warning"
    text = summary_text(rep)
    assert "không tự chọn" in text and "Các cách khớp:" in text


def test_takeback_flow():
    s, feed, _ = make()
    shot(s, feed, play("e4", "e5"))
    shot(s, feed, play("e4", "e5", "d4", "d5"))
    rep = shot(s, feed, play("e4", "e5"))
    assert rep.observation.kind == "takeback" and rep.review is None and rep.status == "ok"
    assert "đi lại nước" in summary_text(rep) and "Nước bị lùi: d5, d4." in summary_text(rep)


# ---------------------------------------------------------------- lỗi
def test_recognition_error_keeps_game_state():
    s, feed, _ = make()
    shot(s, feed, play("e4", "e5"))
    fen = s.tracker.fen
    feed.push(RecognitionError("model_error", "Model gặp lỗi khi nhận diện ảnh này; không có kết quả."))
    rep = s.process_capture(b"x")
    assert rep.status == "error" and rep.stage == "recognition" and "Model gặp lỗi" in rep.message
    feed.push(RuntimeError("/secret/path boom"))
    rep = s.process_capture(b"x")
    assert rep.status == "error" and "secret" not in rep.message and "RuntimeError" in rep.message
    assert summary_text(rep) == rep.message
    assert s.tracker.fen == fen


def test_no_board_is_error():
    s, feed, _ = make()
    feed.push({"status": "no_board", "reason": "Không tìm thấy bàn cờ đáng tin trong ảnh: quá nhỏ."})
    rep = s.process_capture(b"x")
    assert rep.status == "error" and "Không tìm thấy bàn cờ" in rep.message


def test_invalid_recognized_position_is_error_and_state_kept():
    s, feed, _ = make()
    shot(s, feed, play("e4", "e5"))
    rep = shot(s, feed, "8/8/8/8/8/8/8/8", warnings=["Model không thấy quân nào trên bàn cờ."])
    assert rep.status == "error" and rep.stage == "tracking" and "giữ nguyên" in rep.message
    assert rep.recognition_warnings and "Cảnh báo nhận diện" in summary_text(rep)
    assert s.tracker.fen == play("e4", "e5").fen()


def test_engine_error_is_reported_without_crash():
    s, feed, _ = make()

    def boom(fen):
        raise EngineNotFoundError("Không tìm thấy Stockfish.")
    s._analyze = boom
    s._explain = None
    rep = shot(s, feed, chess.Board())
    assert rep.status == "error" and rep.stage == "analysis" and "Stockfish" in rep.message
    assert "Stockfish" in summary_text(rep)


def test_engine_error_inside_explain_is_not_swallowed():
    s, feed, _ = make()

    def boom(fen):
        raise EngineNotFoundError("Không tìm thấy Stockfish.")
    s._explain = boom
    s._analyze = boom
    rep = shot(s, feed, chess.Board())
    assert rep.status == "error" and rep.stage == "analysis"


def test_explanation_failure_falls_back_to_analysis():
    s, feed, _ = make()

    def bad_explain(fen):
        raise RuntimeError("narration rejected")
    s._explain = bad_explain
    rep = shot(s, feed, chess.Board())
    assert rep.analysis is not None and rep.explanation_text is None
    assert "Không có giải thích" in explanation_text(rep)


def test_review_error_does_not_block_suggestion():
    s, feed, pipe = make()
    real = pipe.analyze
    def flaky(fen):
        if fen4(fen) == START4:
            raise EngineNotFoundError("Không tìm thấy Stockfish.")
        return real(fen)
    s._analyze = flaky
    rep = shot(s, feed, play("e4", "e5"))
    assert rep.review is None and "Stockfish" in rep.review_error and rep.analysis is not None


def test_capture_without_game():
    s, feed, _ = make()
    s.end()
    rep = s.process_capture(b"x")
    assert rep.status == "error" and "Chưa bắt đầu" in rep.message
    assert explanation_text(None).startswith("Chưa có")


def test_review_move_rejects_mismatched_inputs():
    pipe = ScriptedPipeline()
    pkg = pipe.analyze(chess.STARTING_FEN)
    with pytest.raises(ValueError):
        review_move(B, chess.STARTING_FEN, "e2e4", pkg, None)  # không phải lượt người chơi
    with pytest.raises(ValueError):
        review_move(W, chess.STARTING_FEN, "e2e5", pkg, None)  # nước không hợp lệ
    other = pipe.analyze(play("e4", "e5").fen())
    with pytest.raises(ValueError):
        review_move(W, chess.STARTING_FEN, "e2e4", other, None)  # phân tích của thế khác


def test_existing_outputs_untouched_by_game_module():
    """Phân tích dùng app.analyze/app.explain nguyên vẹn: EvidencePackage/ExplainOutput giống hệt gọi trực tiếp."""
    s, feed, pipe = make({START4: (["e2e4"], 30)})
    rep = shot(s, feed, chess.Board())
    assert rep.analysis.to_json() == pipe.explain(chess.STARTING_FEN).evidence_package.to_json()
