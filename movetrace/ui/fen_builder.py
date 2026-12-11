"""Dựng FEN từ bàn cờ người dùng đã xem/sửa + metadata. Hàm thuần, không I/O, không nhận diện ảnh.

Nguyên tắc (brief Screenshot → FEN; giữ nguyên khi đổi bộ nhận diện sang chessimg2pos, D-037):
- KHÔNG sửa âm thầm: dữ liệu sai/thiếu -> trả ``problems`` cụ thể và không có ``fen``.
- Phân biệt 3 mức: (1) cú pháp FEN, (2) vị trí + metadata nhất quán (python-chess ``Board.status``/validator hiện tại),
  (3) lịch sử ván cờ — ảnh tĩnh KHÔNG chứng minh được nên luôn ``verified=False``.
- Chỉ trường 1 (placement) đến từ ảnh/nhận diện/sửa tay; các trường còn lại là giả định mặc định hoặc do người dùng nhập.
- Cổng tạo FEN (D-037): người dùng phải xác nhận đã đối chiếu bàn cờ với ảnh (``board_reviewed``) và mọi trường metadata
  phải do người dùng nhập/xác nhận (không còn ``default_assumption``). Chưa đạt -> chỉ chẩn đoán, không có ``fen``.
"""
from __future__ import annotations

import re
from typing import Any

import chess

from ..errors import GameOverError, InvalidFenError, InvalidPositionError
from ..validator import _STATUS_MESSAGES, validate_fen

PIECE_CHARS = "KQRBNPkqrbnp"
EMPTY, UNCERTAIN = ".", "?"
ORIENTATIONS = ("white_bottom", "black_bottom")
CASTLING_RIGHTS = "KQkq"
DEFAULTS = {"side": "w", "castling": "KQkq", "en_passant": "-", "halfmove": "0", "fullmove": "1"}
SOURCES = ("default_assumption", "user_entered", "user_confirmed", "unspecified")
CONFIRMED_SOURCES = ("user_entered", "user_confirmed")
FIELD_LABELS = {"side": "bên đi tiếp", "castling": "quyền nhập thành", "en_passant": "en passant",
                "halfmove": "halfmove clock", "fullmove": "fullmove number"}
MAX_COUNTER = 9999
FILES = "abcdefgh"

HISTORY_NOTE = ("Lịch sử ván cờ KHÔNG được xác minh: ảnh tĩnh không chứng minh được quyền nhập thành, ô en passant, "
                "bên đi tiếp hay các bộ đếm nước đi. Chúng chỉ là giả định mặc định hoặc do người dùng cung cấp.")

# kiểm tra từng quyền nhập thành (cờ tiêu chuẩn): (ô vua, ô xe, vua, xe, tên bên)
_CASTLING_SPEC = {
    "K": ("e1", "h1", "K", "R", "trắng", "cánh vua"),
    "Q": ("e1", "a1", "K", "R", "trắng", "cánh hậu"),
    "k": ("e8", "h8", "k", "r", "đen", "cánh vua"),
    "q": ("e8", "a8", "k", "r", "đen", "cánh hậu"),
}


def image_index_to_square(index: int, orientation: str) -> str:
    """Ô ảnh (hàng*8+cột, từ trên-trái) -> tên ô cờ. Cùng quy ước với ``fen_as_drawn`` của chessimg2pos."""
    row, col = divmod(index, 8)
    if orientation == "white_bottom":
        return f"{FILES[col]}{8 - row}"
    if orientation == "black_bottom":
        return f"{FILES[7 - col]}{row + 1}"
    raise ValueError(orientation)


def placement_from_cells(cells: str, orientation: str) -> str:
    """64 ký tự theo thứ tự ảnh (``.`` = trống) -> trường 1 của FEN. Chỉ gọi khi không còn ``?``."""
    by_sq = {image_index_to_square(i, orientation): ch for i, ch in enumerate(cells)}
    rows = []
    for rank in range(8, 0, -1):
        out, empty = "", 0
        for f in FILES:
            ch = by_sq[f"{f}{rank}"]
            if ch == EMPTY:
                empty += 1
                continue
            out += (str(empty) if empty else "") + ch
            empty = 0
        rows.append(out + (str(empty) if empty else ""))
    return "/".join(rows)


def _p(code: str, message: str, **extra) -> dict:
    return {"code": code, "message": message, **extra}


def castling_diagnostics(piece_at: dict[str, str]) -> dict[str, dict]:
    """Từng quyền nhập thành: hợp lệ về vị trí vua/xe không (không suy ra lịch sử)."""
    out = {}
    for right, (ksq, rsq, king, rook, side, wing) in _CASTLING_SPEC.items():
        reasons = []
        if piece_at.get(ksq) != king:
            reasons.append(f"vua {side} không ở {ksq}")
        if piece_at.get(rsq) != rook:
            reasons.append(f"không có xe {side} ở {rsq}")
        out[right] = {"valid": not reasons, "reason": ("; ".join(reasons) + ".").capitalize() if reasons else None,
                      "wing": wing}
    return out


def evaluate(payload: Any) -> dict:
    """Đánh giá yêu cầu; KHÔNG ném lỗi với dữ liệu xấu (trả ``problems``). Kết quả có ``fen`` chỉ khi ``ok``.

    payload: ``cells`` (64 ký tự theo thứ tự ảnh; KQRBNPkqrbnp . ?), ``orientation`` (white_bottom|black_bottom|null),
    ``side`` (w|b), ``castling`` ("KQkq" hoặc "-"), ``en_passant`` ("-" hoặc ô), ``halfmove``, ``fullmove``,
    ``sources`` (nguồn từng trường metadata; phải là user_entered/user_confirmed mới tạo FEN), ``board_reviewed``
    (True khi người dùng xác nhận đã đối chiếu bàn cờ với ảnh) và tùy chọn ``edited`` (chỉ số ô ảnh người dùng đã sửa).
    """
    problems: list[dict] = []
    res: dict[str, Any] = {
        "ok": False, "fen": None, "problems": problems, "castling": None, "suggested_castling": None,
        "en_passant": None, "normalizations": [], "metadata_sources": {}, "assumed_fields": [],
        "edited_squares": [], "history": {"verified": False, "note": HISTORY_NOTE},
        "metadata": {},
        "checks": {"cells_complete": False, "no_uncertain": False, "orientation_known": False, "metadata_valid": False,
                   "syntax_valid": None, "consistent": None, "playable": None,
                   "board_reviewed": False, "metadata_confirmed": False},
    }
    if not isinstance(payload, dict):
        problems.append(_p("bad_request", "Yêu cầu phải là một đối tượng JSON."))
        return res
    checks = res["checks"]

    # ---- bàn cờ ----
    cells = payload.get("cells")
    cells_ok = isinstance(cells, str) and len(cells) == 64 and all(ch in PIECE_CHARS + EMPTY + UNCERTAIN for ch in cells)
    if not cells_ok:
        problems.append(_p("bad_cells", "Bàn cờ phải gồm đúng 64 ô, mỗi ô là một quân (KQRBNPkqrbnp), ô trống (.) hoặc ô chưa xác định (?)."))
    else:
        checks["cells_complete"] = True

    ori = payload.get("orientation")
    if ori in ORIENTATIONS:
        checks["orientation_known"] = True
    else:
        why = "chưa được chọn" if ori in (None, "", "unknown") else f"không hợp lệ ({ori!r})"
        problems.append(_p("orientation_unknown", f"Hướng bàn cờ {why}: hãy chọn Trắng ở dưới hoặc Đen ở dưới."))
        ori = None

    def sq_name(i: int) -> str:
        return image_index_to_square(i, ori) if ori else f"hàng {i // 8 + 1}, cột {i % 8 + 1} (ảnh)"

    if cells_ok:
        unc = [i for i, ch in enumerate(cells) if ch == UNCERTAIN]
        if unc:
            problems.append(_p("uncertain_cells", f"Còn {len(unc)} ô chưa xác định: " + ", ".join(sq_name(i) for i in unc)
                               + ". Hãy chọn quân hoặc ô trống cho từng ô; ô chưa xác định không được coi là ô trống.",
                               squares=[sq_name(i) for i in unc]))
        else:
            checks["no_uncertain"] = True
        edited = payload.get("edited", [])
        if isinstance(edited, list) and all(isinstance(i, int) and not isinstance(i, bool) and 0 <= i < 64 for i in edited):
            res["edited_squares"] = [sq_name(i) for i in sorted(set(edited))]

    # ---- metadata (không tự sửa) ----
    side = payload.get("side")
    castling = payload.get("castling")
    ep = payload.get("en_passant")
    half, full = payload.get("halfmove"), payload.get("fullmove")
    meta_problems = 0
    if side not in ("w", "b"):
        problems.append(_p("bad_side", f"Bên đi tiếp phải là w hoặc b (nhận {side!r})."))
        meta_problems += 1
    cset: set[str] = set()
    if not isinstance(castling, str) or not (castling == "-" or (castling and re.fullmatch(r"[KQkq]+", castling)
                                                                  and len(set(castling)) == len(castling))):
        problems.append(_p("bad_castling", f"Quyền nhập thành phải là tập con không lặp của KQkq hoặc '-' (nhận {castling!r})."))
        meta_problems += 1
    else:
        cset = set() if castling == "-" else set(castling)
        canon = "".join(r for r in CASTLING_RIGHTS if r in cset) or "-"
        if canon != castling:
            res["normalizations"].append(f"Thứ tự quyền nhập thành '{castling}' được viết lại theo chuẩn FEN '{canon}'.")
        castling = canon
    if not isinstance(ep, str) or not (ep == "-" or re.fullmatch(r"[a-h][36]", ep)):
        problems.append(_p("bad_en_passant", f"Ô en passant phải là '-' hoặc một ô ở hàng 3/6 (a3…h3, a6…h6); nhận {ep!r}."))
        meta_problems += 1

    def counter(v, name, lo):
        if isinstance(v, bool) or not (isinstance(v, int) or (isinstance(v, str) and re.fullmatch(r"[0-9]{1,5}", v.strip()))):
            return None, _p(f"bad_{name}", f"{'Halfmove clock' if name == 'halfmove' else 'Fullmove number'} phải là số nguyên (nhận {v!r}).")
        n = int(v)
        if not lo <= n <= MAX_COUNTER:
            return None, _p(f"bad_{name}", f"{'Halfmove clock' if name == 'halfmove' else 'Fullmove number'} phải trong khoảng {lo}–{MAX_COUNTER} (nhận {n}).")
        return n, None
    half_n, e1 = counter(half, "halfmove", 0)
    full_n, e2 = counter(full, "fullmove", 1)
    for e in (e1, e2):
        if e:
            problems.append(e)
            meta_problems += 1
    checks["metadata_valid"] = meta_problems == 0

    # nguồn metadata (chỉ phản ánh khai báo của UI)
    src_in = payload.get("sources") if isinstance(payload.get("sources"), dict) else {}
    for k in DEFAULTS:
        v = src_in.get(k)
        res["metadata_sources"][k] = v if v in SOURCES else "unspecified"
    res["assumed_fields"] = [k for k, v in res["metadata_sources"].items() if v == "default_assumption"]
    for k in DEFAULTS:
        v = payload.get(k)
        res["metadata"][k] = {"value": v if isinstance(v, (str, int)) and not isinstance(v, bool) else None,
                              "source": res["metadata_sources"][k],
                              "is_default": isinstance(v, (str, int)) and not isinstance(v, bool) and str(v).strip() == DEFAULTS[k]}

    # ---- cổng xác nhận của người dùng (không chặn chẩn đoán, chỉ chặn việc trả FEN) ----
    gate_problems: list[dict] = []
    if payload.get("board_reviewed") is True:
        checks["board_reviewed"] = True
    else:
        gate_problems.append(_p("board_not_reviewed", "Chưa xác nhận đã đối chiếu bàn cờ với ảnh gốc. Kết quả nhận diện có thể sai "
                                "ở bất kỳ ô nào; hãy kiểm tra rồi đánh dấu xác nhận."))
    unconfirmed = [k for k in DEFAULTS if res["metadata_sources"][k] not in CONFIRMED_SOURCES]
    if unconfirmed:
        gate_problems.append(_p("metadata_unconfirmed", "Metadata chưa được nhập/xác nhận: " + ", ".join(FIELD_LABELS[k] for k in unconfirmed)
                                + ". Các giá trị mặc định chỉ là giả định, không đọc được từ ảnh.", fields=unconfirmed))
    else:
        checks["metadata_confirmed"] = True
    problems.extend(gate_problems)

    # ---- cần bàn cờ đầy đủ + hướng để kiểm tra sâu hơn ----
    if not (checks["no_uncertain"] and checks["orientation_known"] and cells_ok):
        return res
    piece_at = {image_index_to_square(i, ori): ch for i, ch in enumerate(cells) if ch != EMPTY}
    diag = castling_diagnostics(piece_at)
    res["castling"] = {r: {"set": r in cset, **diag[r]} for r in CASTLING_RIGHTS}
    bad = [r for r in CASTLING_RIGHTS if r in cset and not diag[r]["valid"]]
    if bad:
        res["suggested_castling"] = "".join(r for r in CASTLING_RIGHTS if r in cset and diag[r]["valid"]) or "-"
        for r in bad:
            problems.append(_p("bad_castling_right", f"Quyền nhập thành {r} không hợp lệ: {diag[r]['reason']} "
                               f"Đề xuất bỏ quyền này (cần bạn xác nhận; hệ thống không tự xóa).", right=r))
    if meta_problems:
        return res

    placement = placement_from_cells(cells, ori)
    fen = f"{placement} {side} {castling} {ep} {half_n} {full_n}"
    res["en_passant"] = {"requested": ep, "normalized": None, "note": None}

    # mức 1: cú pháp
    try:
        board = chess.Board(fen)
    except ValueError as exc:
        checks["syntax_valid"] = False
        problems.append(_p("fen_syntax", f"FEN sai cú pháp: {exc}"))
        return res
    checks["syntax_valid"] = True

    # mức 2: nhất quán (python-chess status; thông điệp từ validator hiện tại)
    status = board.status()
    if status != chess.STATUS_VALID:
        checks["consistent"] = False
        for flag, msg in _STATUS_MESSAGES.items():
            if status & flag:
                if flag == chess.Status.BAD_CASTLING_RIGHTS and bad:
                    continue  # đã báo chi tiết từng quyền ở trên
                problems.append(_p("position_invalid", f"Vị trí/metadata không nhất quán: {msg}."))
        if not any(p["code"] in ("position_invalid", "bad_castling_right") for p in problems):
            problems.append(_p("position_invalid", "Vị trí/metadata không nhất quán."))
        return res
    checks["consistent"] = True

    # cổng cuối: đúng validator mà pipeline dùng (cũng loại thế chiếu hết/hòa bí)
    try:
        validate_fen(fen)
    except GameOverError as exc:
        checks["playable"] = False
        problems.append(_p("game_over", f"{exc} Pipeline phân tích sẽ từ chối FEN này nên chưa tạo FEN."))
        return res
    except (InvalidFenError, InvalidPositionError) as exc:  # pragma: no cover - đã bắt ở trên
        checks["playable"] = False
        problems.append(_p("validator", str(exc)))
        return res
    checks["playable"] = True

    out = board.fen()  # chuẩn hóa của python-chess (en passant chỉ giữ khi có người bắt hợp lệ)
    if out != fen:
        out_ep = out.split()[3]
        if out_ep != ep:
            res["en_passant"]["note"] = (f"Ô en passant '{ep}' đã được python-chess chuẩn hóa thành '{out_ep}' vì không có quân "
                                         "nào có thể bắt tốt qua đường hợp lệ trong thế này.")
            res["normalizations"].append(res["en_passant"]["note"])
        rest_a, rest_b = [x for i, x in enumerate(fen.split()) if i != 3], [x for i, x in enumerate(out.split()) if i != 3]
        if rest_a != rest_b:  # không kỳ vọng xảy ra; nếu có, không im lặng
            res["normalizations"].append(f"FEN chuẩn hóa khác bản dựng: '{fen}' -> '{out}'.")
    res["en_passant"]["normalized"] = out.split()[3]
    if gate_problems:  # vị trí hợp lệ nhưng người dùng chưa xác nhận -> không trả FEN
        return res
    res["fen"] = out
    res["ok"] = True
    return res
