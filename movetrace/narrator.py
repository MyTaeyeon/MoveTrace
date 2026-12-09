"""Explanation Narrator (Phase 5): template tiếng Việt deterministic + kiểm tra đầu ra.

Narrator chỉ nhận Claim đã validate và đọc dữ kiện từ Evidence mà Claim tham chiếu. Không có LLM, không motif,
không kết luận chiến lược/nhân quả. `check_narration` kiểm văn bản thực tế (độc lập nhà cung cấp, dùng được cho LLM sau này).
"""

from __future__ import annotations

import re
from typing import Protocol

from .errors import MoveTraceError
from .explain_schema import Claim, ClaimValidation, EvidenceItem, ExplainBundle, Explanation, Segment

PIECE = {"pawn": "tốt", "knight": "mã", "bishop": "tượng", "rook": "xe", "queen": "hậu", "king": "vua"}
COLOR = {"white": "Trắng", "black": "Đen"}
LIMITATION_TEXT = {
    "ordering_not_importance": "Thứ tự trình bày không phản ánh mức độ quan trọng của từng số liệu.",
    "descriptive_only": "Các số liệu trên chỉ mô tả thay đổi quan sát được giữa hai thế cờ, không phải đánh giá nước đi.",
    "no_reason_for_engine_choice": "Dữ liệu hiện có không đủ để nói vì sao engine chọn nước này.",
    "first_move_only": "Chỉ xét nước đầu tiên của đường chính do engine đưa ra, không xét các nước sau hay biến khác.",
}
PAWN_LABEL = {
    "pawn_structure.passed_pawns": "tốt thông",
    "pawn_structure.isolated_pawns": "tốt cô lập",
    "pawn_structure.doubled_pawns": "tốt chồng",
    "pawn_structure.connected_pawns": "tốt liên kết",
}
FORBIDDEN = (
    "fork", "pin", "skewer", "discovered", "hanging", "ghim", "đòn đôi", "đòn xiên", "treo quân", "chiến thuật",
    "chiến lược", "kiểm soát", "an toàn", "nguy hiểm", "tốt hơn", "xấu hơn", "thắng", "thua", "ưu thế", "lợi thế",
    "vì vậy", "do đó", "bởi vì", "nhờ", "nên",
)


class NarrationError(MoveTraceError):
    """Văn bản giải thích chứa nội dung không được Claim hỗ trợ."""


class Narrator(Protocol):
    def narrate(self, bundle: ExplainBundle, validations: list[ClaimValidation]) -> list[Explanation]: ...


def _basis(color: str, basis: str | None) -> str:
    if basis == "side_to_move":
        return f"{COLOR[color]} đang đến lượt"
    if basis == "hypothetical_turn_flipped":
        return f"giả định nếu đến lượt {COLOR[color]}"
    return "không rõ cơ sở"


def _yn(v) -> str:
    return "không xác định" if v is None else ("có" if v else "không")


def _eval_text(p: dict) -> str:
    if p["type"] == "mate":
        n = abs(p["value"])
        if p["value"] > 0:
            return f"Theo engine, bên đi chiếu hết đối thủ sau {n} nước (tính từ thế cờ trước nước đi)."
        return f"Theo engine, bên đi bị chiếu hết sau {n} nước (tính từ thế cờ trước nước đi)."
    return f"Theo engine, thế cờ trước nước đi được đánh giá {p['white_value'] / 100:+.2f} theo góc nhìn Trắng."


class TemplateNarrator:
    """Template tiếng Việt: mỗi segment trích đúng các Claim đã dùng."""

    def narrate(self, bundle: ExplainBundle, validations: list[ClaimValidation]) -> list[Explanation]:
        valid = {v.claim_id for v in validations if v.status == "valid"}
        ev = {e.evidence_id: e for e in bundle.evidence}
        out = []
        for cand in bundle.candidates:
            cid = cand.candidate_id
            items: list[tuple[Claim, EvidenceItem]] = [
                (c, ev[c.evidence_refs[0]]) for c in bundle.claims if c.candidate_id == cid and c.claim_id in valid
            ]
            by: dict[str, list[tuple[Claim, EvidenceItem]]] = {}
            for c, e in items:
                by.setdefault(e.evidence_type, []).append((c, e))
            segs: list[Segment] = []

            def add(kind: str, text: str, used: list[tuple[Claim, EvidenceItem]]) -> None:
                segs.append(Segment(segment_id=f"S:{cid}:{len(segs) + 1}", kind=kind, text=text, claim_ids=[c.claim_id for c, _ in used]))

            # Sự thật về nước đi
            mv = by.get("move_made", [])
            if mv:
                p = mv[0][1].payload
                m = p["move"]
                text = f"{COLOR[p['mover']]} đi {PIECE[m['piece']]} từ {m['from_square']} đến {m['to_square']} ({m['san']})."
                used = [mv[0]]
                for c, e in by.get("capture", []):
                    q = e.payload
                    text += f" Nước này bắt {PIECE[q['captured_piece']]} {COLOR[q['captured_color']]} ở {q['square']}."
                    used.append((c, e))
                for c, e in by.get("en_passant", []):
                    q = e.payload
                    text += f" Nước này bắt tốt {COLOR[q['captured_color']]} qua đường (en passant); tốt bị bắt nằm ở {q['captured_square']}."
                    used.append((c, e))
                for c, e in by.get("promotion", []):
                    text += f" Tốt phong thành {PIECE[e.payload['promoted_to']]}."
                    used.append((c, e))
                for c, e in by.get("castling", []):
                    q = e.payload
                    wing = "cánh vua" if q["side"] == "kingside" else "cánh hậu"
                    text += f" Đây là nhập thành {wing}: vua đi {q['king_from']}-{q['king_to']}, xe đi {q['rook_from']}-{q['rook_to']}."
                    used.append((c, e))
                if p["is_checkmate"]:
                    text += " Nước đi này chiếu hết."
                elif p["gives_check"]:
                    text += " Nước đi này chiếu vua đối phương."
                add("fact", text, used)

            # Material
            parts, used = [], []
            for c, e in by.get("material_change", []):
                ch = "; ".join(f"{COLOR[x['color']]} {PIECE[x['piece']]} {x['before']}→{x['after']}" for x in e.payload["changes"])
                parts.append(f"Số quân thay đổi: {ch}.")
                used.append((c, e))
            vals = by.get("material.value", [])
            if vals:
                v = "; ".join(f"{COLOR[e.payload['color']]} {e.payload['before']}→{e.payload['after']}" for _, e in vals)
                parts.append(f"Tổng giá trị quân (theo bảng quy ước, không tính vua): {v}.")
                used += vals
            if parts:
                add("fact", " ".join(parts), used)

            # Trạng thái bị chiếu
            chk = by.get("king_safety.in_check", [])
            if chk:
                t = " ".join(f"Vua {COLOR[e.payload['color']]}: bị chiếu {_yn(e.payload['before'])} → {_yn(e.payload['after'])}." for _, e in chk)
                add("fact", t, chk)

            # Mobility (giữ basis trước/sau)
            mob = by.get("mobility.legal_moves", [])
            if mob:
                t = " ".join(
                    f"Số nước hợp lệ của {COLOR[e.payload['color']]}: {e.payload['before']} ({_basis(e.payload['color'], e.payload['basis_before'])})"
                    f" → {e.payload['after']} ({_basis(e.payload['color'], e.payload['basis_after'])})."
                    for _, e in mob
                )
                add("fact", t, mob)

            # Cấu trúc tốt
            pw, ptxt = [], []
            for feat, label in PAWN_LABEL.items():
                for c, e in by.get(feat, []):
                    q = e.payload
                    if q["added"] is None or q["removed"] is None:
                        continue
                    ptxt.append(
                        f"{label.capitalize()} của {COLOR[q['color']]}: thêm {', '.join(q['added']) or 'không có'}; bớt {', '.join(q['removed']) or 'không có'}."
                    )
                    pw.append((c, e))
            if pw:
                add("fact", " ".join(ptxt), pw)

            # Số liệu khác (chỉ đếm / quan sát)
            other, otxt = [], []
            for c, e in by.get("attack_map.attacker_counts", []):
                otxt.append(f"Số ô bị tấn công của {COLOR[e.payload['color']]}: {e.payload['count_before']}→{e.payload['count_after']}.")
                other.append((c, e))
            for c, e in by.get("defense_map.defender_counts", []):
                otxt.append(f"Số quân được bảo vệ của {COLOR[e.payload['color']]}: {e.payload['count_before']}→{e.payload['count_after']}.")
                other.append((c, e))
            for c, e in by.get("piece_activity.pieces", []):
                if not mv:
                    continue
                m = mv[0][1].payload["move"]
                chg = {x["key"]: x for x in e.payload["changes"]}
                a, b = chg.get(m["from_square"]), chg.get(m["to_square"])
                if a and b and isinstance(a["before"], dict) and isinstance(b["after"], dict):
                    otxt.append(
                        f"Quân vừa đi tấn công {a['before']['attacked_count']} ô tại {m['from_square']} (trước) và {b['after']['attacked_count']} ô tại {m['to_square']} (sau)."
                    )
                    other.append((c, e))
            for c, e in by.get("king_safety.legal_escape_squares", []):
                q = e.payload
                if q["count_before"] is None or q["count_after"] is None:
                    continue
                otxt.append(
                    f"Số ô vua {COLOR[q['color']]} có thể đi hợp lệ: {q['count_before']} ({_basis(q['color'], q['basis_before'])})"
                    f" → {q['count_after']} ({_basis(q['color'], q['basis_after'])})."
                )
                other.append((c, e))
            if other:
                add("fact", " ".join(otxt), other)

            # Engine (giữ cp/mate và POV theo nguồn)
            eng = by.get("engine.eval", [])
            if eng:
                text, used = _eval_text(eng[0][1].payload), [eng[0]]
                for c, e in by.get("engine.depth", []):
                    text += f" Độ sâu tìm kiếm: {e.payload['depth']}."
                    used.append((c, e))
                add("engine_evaluation", text, used)

            # Giới hạn (hằng số hợp đồng)
            for key, text in LIMITATION_TEXT.items():
                for c, e in by.get(f"limitation.{key}", []):
                    add("limitation", text, [(c, e)])
            out.append(Explanation(candidate_id=cid, segments=segs))
        return out


def format_explanation(explanations: list[Explanation]) -> str:
    label = {"fact": "Dữ kiện", "engine_evaluation": "Engine", "limitation": "Giới hạn"}
    lines = ["--- Giải thích (chỉ dựa trên bằng chứng đã kiểm chứng) ---"]
    for x in explanations:
        for s in x.segments:
            lines.append(f"[{label[s.kind]}] {s.text}")
    return "\n".join(lines)


# --- Kiểm tra đầu ra ---------------------------------------------------------------------------
_SQ = r"[a-h][1-8]"
_SQ_RE = re.compile(rf"(?<![\w]){_SQ}(?![\w])")
_SAN_RE = re.compile(
    rf"(?<![\w])(?:[KQRBN][a-h]?[1-8]?x?{_SQ}|[a-h]x{_SQ}(?:=[QRBN])?|{_SQ}=[QRBN]|O-O(?:-O)?)[+#]?(?![\w])"
)
_NUM_RE = re.compile(r"(?<![\w.])[+-]?\d+(?:\.\d+)?")


def _walk(x, nums: set, sqs: set, sans: set, key: str | None = None) -> None:
    if isinstance(x, dict):
        for k, v in x.items():
            if re.fullmatch(_SQ, str(k)):
                sqs.add(str(k))
            _walk(v, nums, sqs, sans, str(k))
    elif isinstance(x, list):
        for v in x:
            _walk(v, nums, sqs, sans, key)
    elif isinstance(x, bool) or x is None:
        return
    elif isinstance(x, int):
        nums.update({str(x), str(abs(x)), f"{x / 100:+.2f}", f"{x / 100:.2f}"})
    elif isinstance(x, str):
        if re.fullmatch(_SQ, x):
            sqs.add(x)
        if key == "san":
            sans.add(x)
        if key in ("san", "uci"):
            sqs.update(_SQ_RE.findall(x) if key == "san" else re.findall(_SQ, x))


def check_narration(bundle: ExplainBundle, explanations: list[Explanation]) -> list[str]:
    """Trả danh sách vấn đề (rỗng = đạt). Mỗi segment chỉ được dùng số/ô/SAN có trong Evidence của các Claim nó trích dẫn."""
    claims = {c.claim_id: c for c in bundle.claims}
    ev = {e.evidence_id: e for e in bundle.evidence}
    problems: list[str] = []
    for x in explanations:
        for s in x.segments:
            nums: set = set()
            sqs: set = set()
            sans: set = set()
            for cid in s.claim_ids:
                if cid not in claims:
                    problems.append(f"{s.segment_id}: claim '{cid}' không tồn tại")
                    continue
                for r in claims[cid].evidence_refs:
                    _walk(ev[r].payload, nums, sqs, sans)
            for t in _SAN_RE.findall(s.text):
                if t not in sans and not re.fullmatch(_SQ, t):
                    problems.append(f"{s.segment_id}: nước '{t}' không có trong Evidence")
            for t in _SQ_RE.findall(s.text):
                if t not in sqs:
                    problems.append(f"{s.segment_id}: ô '{t}' không có trong Evidence")
            for t in _NUM_RE.findall(s.text):
                if t not in nums and t.lstrip("+") not in nums:
                    problems.append(f"{s.segment_id}: số '{t}' không có trong Evidence")
            low = s.text.lower()
            for w in FORBIDDEN:
                if re.search(rf"(?<!\w){re.escape(w)}(?!\w)", low):
                    problems.append(f"{s.segment_id}: từ/cụm bị cấm '{w}'")
    return problems
