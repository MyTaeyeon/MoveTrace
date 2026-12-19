"""Văn bản hiển thị cho mascot từ :class:`TurnReport` (Python thuần).

Chỉ trình bày lại dữ liệu đã có (nước suy ra bằng luật cờ, nước/đánh giá/độ sâu của engine, giả định đã đánh dấu).
Không thêm nhận định nào ngoài nhãn phân loại theo ngưỡng quy ước (ghi rõ là quy ước, chờ PO chốt).
"""
from __future__ import annotations

import chess

from .mistakes import DETECTED, NOT_DETECTED, UNDETERMINED, MistakeFinding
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
    lines.extend(mistakes_text(r))
    return lines


# ------------------------------------------------------------------------------- phát hiện lỗi
MISTAKE_LABEL = {"missed_mate": "Bỏ lỡ chiếu hết", "king_danger": "Để vua nguy hiểm", "hanging_piece": "Treo quân",
                 "material_loss": "Mất vật chất", "missed_capture": "Bỏ lỡ bắt quân",
                 "undefended_piece": "Bỏ quân không được bảo vệ"}
PIECE = {"pawn": "Tốt", "knight": "Mã", "bishop": "Tượng", "rook": "Xe", "queen": "Hậu", "king": "Vua"}
PV_SHOW = 8  # số nửa nước PV tối đa hiển thị


def _pv(data: dict, plies: int | None = None) -> str:
    pv = data["pv_san"][:max(1, min(plies or PV_SHOW, PV_SHOW))]
    more = " …" if len(data["pv_san"]) > len(pv) else ""
    return " ".join(pv) + more


def _eval(data: dict) -> str:
    v = data["eval_value_player_pov"]
    if data["eval_type"] == "mate":
        return f"chiếu hết sau {abs(v)} nước ({'bạn' if v > 0 else 'đối thủ'} chiếu hết)"
    return f"{v / 100:+.2f}"


def _loss(f: MistakeFinding) -> str:
    lf = f.fact("engine.loss")
    if lf is None:
        return ""
    d = lf.data
    return f"chênh lệch {d['loss_cp']} cp" if d["loss_cp"] is not None else d["reason"]


def _piece(exp: dict) -> str:
    return f"{PIECE[exp['piece']]} {exp['square']}"


def _attackers(exp: dict) -> str:
    return ", ".join(f"{PIECE[p]} {s}" for p, s in zip(exp["attacker_pieces"], exp["attackers"]))


def finding_text(f: MistakeFinding) -> str:
    """Câu theo mẫu cố định cho một lỗi DETECTED; mọi ô/quân/nước/điểm lấy từ ``f.facts``."""
    label = MISTAKE_LABEL[f.kind]
    if f.kind == "missed_mate":
        b = f.fact("engine.before").data
        tail = (f"sau nước của bạn ván kết thúc: {TERMINAL_TEXT.get(f.fact('rules.terminal').data['terminal'])} (luật cờ)"
                if f.fact("rules.terminal") else f"sau nước của bạn engine đánh giá {_eval(f.fact('engine.after').data)}")
        return (f"{label}: ở thế trước, engine thấy {b['best_move_san']} dẫn tới {_eval(b)} (độ sâu {b['depth']}; "
                f"biến: {_pv(b)}); {tail}.")
    if f.kind == "king_danger":
        a = f.fact("engine.after").data
        if f.level == "forced_mate_against":
            return f"{label}: sau nước của bạn, engine thấy {_eval(a)} (độ sâu {a['depth']}; biến: {_pv(a)})."
        checks = ", ".join(c["san"] for c in f.fact("engine.after.checks").data["checks"])
        worse = []
        for w in f.fact("rules.king_safety").data["worsened"]:
            what = "ô quanh vua bị tấn công" if w["indicator"] == "zone_attacked_squares" else "tốt che vua"
            worse.append(f"{what} {len(w['before'])} → {len(w['after'])} ({', '.join(w['after']) or 'không còn'})")
        return (f"{label} [quy ước, chờ PO định nghĩa]: biến của engine ({_pv(a)}) có nước chiếu của đối thủ: {checks}; "
                f"nước của bạn làm {'; '.join(worse)}; {_loss(f)}.")
    if f.kind in ("hanging_piece", "material_loss"):
        a = f.fact("engine.after").data
        m = f.fact("rules.material_along_after_pv").data
        lost = f"bạn mất {-m['delta']} điểm vật chất sau {m['settle_ply']} nửa nước"
        if f.kind == "material_loss":
            return (f"{label}: biến của engine {_pv(a, m['settle_ply'] + m['quiet_plies'])} — {lost}; nước đầu của biến không bắt một quân "
                    f"đang bị đe dọa theo luật cờ nên không gọi là treo quân; {_loss(f)}.")
        e = f.fact("rules.exposure_after").data
        how = {"moved_into_attack": "bạn vừa đi quân này tới ô bị tấn công",
               "exposed_by_move": "trước nước của bạn quân này không bị đe dọa theo luật cờ",
               "not_rescued": "quân này đã bị đe dọa từ trước nước của bạn"}[f.level]
        return (f"{label}: {_piece(e)} bị {_attackers(e)} tấn công, {len(e['defenders'])} quân bảo vệ ({how}); "
                f"biến của engine: {_pv(a, m['settle_ply'] + m['quiet_plies'])} — {lost}; {_loss(f)}.")
    if f.kind == "missed_capture":
        b = f.fact("engine.before").data
        m = f.fact("rules.material_along_before_pv").data
        e = f.fact("rules.exposure_before").data
        text = (f"{label}: engine đề xuất {b['best_move_san']} bắt {_piece(e)} (biến: {_pv(b, m['settle_ply'] + m['quiet_plies'])} — "
                f"bạn được +{m['delta']} điểm vật chất sau {m['settle_ply']} nửa nước); {_loss(f)}.")
        pc = f.fact("rules.player_capture")
        if pc:
            text += f" Bạn đã bắt {PIECE[pc.data['piece']]} {pc.data['square']} thay vào đó."
        return text
    if f.kind == "undefended_piece":
        a = f.fact("engine.after").data
        e = next(p for p in f.fact("rules.undefended_attacked_after").data["pieces"] if p["square"] == f.squares[0])
        how = "do nước của bạn tạo ra" if f.level == "created_by_move" else "đã như vậy từ trước nước của bạn"
        return (f"{label}: {_piece(e)} bị {_attackers(e)} tấn công, không quân nào bảo vệ ({how}); engine bắt ngay "
                f"{a['pv_san'][0]}; {_loss(f)}.")
    return label


def mistakes_text(r: MoveReview) -> list[str]:
    if r.mistakes_error:
        return [f"Kiểm tra lỗi: {r.mistakes_error}"]
    if not r.mistakes or r.category == "best":
        return []
    lines = ["Kiểm tra lỗi (suy ra từ dữ liệu engine + luật cờ; ngưỡng là quy ước [Mặc định Dev, chờ PO chốt]):"]
    for f in r.mistakes:
        if f.status == DETECTED:
            lines.append("⚠ " + finding_text(f))
            lines.extend(f"   ({n})" for n in f.notes)
    for f in r.mistakes:
        if f.status == UNDETERMINED:
            lines.append(f"? Chưa xác định — {MISTAKE_LABEL[f.kind]}: {' '.join(f.notes)}")
    und = next((f for f in r.mistakes if f.kind == "undefended_piece"), None)
    if und is not None and und.status == NOT_DETECTED and und.squares:
        pcs = [p for p in und.fact("rules.undefended_attacked_after").data["pieces"]]
        lines.append("Dữ kiện (không kết luận là lỗi): " + "; ".join(f"{_piece(p)} bị {_attackers(p)} tấn công, không được "
                                                                     "bảo vệ" for p in pcs)
                     + " — engine không bắt ngay ở nước đầu biến.")
    clean = [MISTAKE_LABEL[f.kind].lower() for f in r.mistakes if f.status == NOT_DETECTED]
    if clean:
        lines.append("Không phát hiện: " + ", ".join(clean) + ".")
    if not any(f.status == DETECTED for f in r.mistakes):
        lines.insert(1, "Không phát hiện lỗi nào trong các loại đã kiểm.")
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
