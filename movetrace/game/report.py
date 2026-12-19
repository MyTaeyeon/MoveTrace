"""Văn bản hiển thị cho mascot từ :class:`TurnReport` (Python thuần).

Chỉ trình bày lại dữ liệu đã có (nước suy ra bằng luật cờ, nước/đánh giá/độ sâu của engine, giả định đã đánh dấu).
Không thêm nhận định nào ngoài nhãn phân loại theo ngưỡng quy ước (ghi rõ là quy ước, chờ PO chốt).
"""
from __future__ import annotations

import chess

from .review import LABEL, MoveReview
from .session import TurnReport
from .tracker import FIELD_LABEL, MoveRecord, color_name

KIND_TEXT = {"unchanged": "Thế cờ không đổi so với lần bấm trước.",
             "moves": None,
             "takeback": "Phát hiện đi lại nước (takeback).",
             "takeback_moves": "Phát hiện đi lại nước (takeback), sau đó có nước mới.",
             "chain_break": "Không suy ra được các nước đã đi giữa hai lần bấm (đứt mạch). Bắt đầu đoạn mới từ thế cờ "
                            "nhận diện được; không chấm các nước đã qua.",
             "ambiguous": "Có nhiều cách suy ra nước đi cùng khớp với ảnh; MoveTrace không tự chọn. Bắt đầu đoạn mới từ thế "
                          "cờ nhận diện được; không chấm các nước đã qua."}

TERMINAL_TEXT = {"checkmate": "chiếu hết", "stalemate": "hòa pat (hết nước đi hợp lệ, không bị chiếu)",
                 "insufficient_material": "hòa do không đủ quân chiếu hết"}


def move_label(rec: MoveRecord) -> str:
    num = chess.Board(rec.fen_before).fullmove_number
    who = "bạn" if rec.by_player else "đối thủ"
    return f"{num}{'.' if rec.color == chess.WHITE else '...'} {rec.san} ({who})"


def _eval_text(pkg) -> str:
    """Chỉ dùng khi người chơi đang đến lượt: góc nhìn bên đi = góc nhìn người chơi."""
    ev = pkg.best_line.eval
    if ev.type == "mate":
        who = "bạn" if ev.value > 0 else "đối thủ"
        return f"chiếu hết sau {abs(ev.value)} nước ({who} chiếu hết)"
    return f"{ev.value / 100:+.2f} (góc nhìn bạn)"


def review_text(r: MoveReview) -> list[str]:
    lines = [f"Nước của bạn: {r.player_move_san}. Ở thế cờ trước nước đó, engine đề xuất {r.best_move_san} "
             f"(đánh giá {r.eval_best.text()}, góc nhìn bạn, độ sâu {r.eval_best.depth})."]
    if r.category == "best":
        lines.append(f"→ {r.player_move_san} {LABEL['best']}.")
    else:
        if r.terminal:
            lines.append(f"Sau nước của bạn: {TERMINAL_TEXT.get(r.terminal, r.terminal)} (luật cờ).")
        elif r.eval_after is not None:
            lines.append(f"Sau nước của bạn, engine đánh giá {r.eval_after.text()} (góc nhìn bạn, độ sâu {r.eval_after.depth}).")
        if r.loss_cp is not None:
            t = r.thresholds
            lines.append(f"Chênh lệch {r.loss_cp} cp → “{LABEL[r.category]}” theo ngưỡng quy ước "
                         f"{t.inaccuracy}/{t.mistake}/{t.blunder} cp [Mặc định Dev, chờ PO chốt].")
    lines.extend(r.notes)
    return lines


def summary_text(rep: TurnReport) -> str:
    """Toàn bộ nội dung lượt này (trừ phần giải thích Phase 5)."""
    lines: list[str] = []
    if rep.status == "error" and rep.observation is None:
        lines.append(rep.message)
        lines.extend(f"Cảnh báo nhận diện: {w}" for w in rep.recognition_warnings)
        return "\n".join(lines)
    obs = rep.observation
    lines.append(f"Bạn cầm {color_name(rep.player)}.")
    kt = KIND_TEXT.get(obs.kind)
    if kt:
        lines.append(kt)
    lines.extend(obs.notes)
    if obs.undone:
        lines.append("Nước bị lùi: " + ", ".join(r.san for r in obs.undone) + ".")
    if obs.added:
        lines.append("Nước suy ra được: " + ", ".join(move_label(r) for r in obs.added) + ".")
    if obs.kind == "ambiguous" and obs.candidates:
        shown = ["; ".join(c) or "(không đổi)" for c in obs.candidates[:4]]
        more = f" (+{len(obs.candidates) - 4} cách khác)" if len(obs.candidates) > 4 else ""
        lines.append("Các cách khớp: " + " | ".join(shown) + more + ".")
    if rep.review is not None:
        lines.append("")
        lines.extend(review_text(rep.review))
    elif rep.review_error:
        lines.append(f"Không nhận xét được nước của bạn: {rep.review_error}")
    lines.append("")
    if rep.terminal:
        lines.append(f"Ván đã kết thúc: {TERMINAL_TEXT.get(rep.terminal, rep.terminal)} (luật cờ).")
    elif not rep.player_to_move:
        lines.append(f"Chưa đến lượt bạn: thế cờ hiện tại là lượt của {color_name(not rep.player)}. "
                     "Bấm lại sau khi đối thủ đi.")
    elif rep.analysis is not None:
        pkg = rep.analysis
        lines.append(f"Nước nên đi bây giờ: {pkg.best_move.san} ({pkg.best_move.uci}) — đánh giá {_eval_text(pkg)}, "
                     f"độ sâu {pkg.best_line.depth}, {pkg.meta.engine.name}.")
    elif rep.status == "error":
        lines.append(rep.message)
    if obs.assumed_fields:
        lines.append("GIẢ ĐỊNH (không suy ra được từ lịch sử nước): "
                     + ", ".join(FIELD_LABEL[f] for f in obs.assumed_fields) + ".")
    lines.extend(f"Cảnh báo nhận diện: {w}" for w in rep.recognition_warnings)
    lines.append(f"FEN: {obs.fen}")
    return "\n".join(lines).strip()


def explanation_text(rep: TurnReport | None) -> str:
    if rep is None:
        return "Chưa có lượt phân tích nào."
    if rep.explanation_text:
        return rep.explanation_text
    if rep.explanation_error:
        return f"Không có giải thích cho lượt này: {rep.explanation_error}"
    return "Không có giải thích cho lượt này (chưa phân tích thế cờ hiện tại)."
