"""Position Feature Analyzer (Phase 4).

Tính đặc điểm của position TRƯỚC và SAU nước đầu tiên của best line, tạo Feature Snapshot và Feature Delta.
Chỉ dùng luật cờ (python-chess) và định nghĩa trong `FEATURE_DEFINITIONS`; không heuristic, không điểm tổng hợp,
không LLM, không đánh giá tốt/xấu. Cùng position -> cùng kết quả (không có ngẫu nhiên, mọi danh sách xếp theo a1..h8).
"""

from __future__ import annotations

from collections import Counter

import chess

from .errors import MoveTraceError
from .feature_schema import (
    DEFINITIONS_VERSION,
    REPORT_VERSION,
    AttackMap,
    DefenseMap,
    FeatureDelta,
    FeatureReport,
    FeatureSnapshot,
    KingSafety,
    MappingChange,
    MappingFeatureDelta,
    MaterialCounts,
    MaterialFeatures,
    MobilityFeatures,
    PawnStructure,
    PieceActivityEntry,
    PositionStatus,
    ScalarFeatureDelta,
    SetFeatureDelta,
    SideFeatures,
)

_COLORS = {chess.WHITE: "white", chess.BLACK: "black"}
PIECE_VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}  # vua: không tính
_MATERIAL_TYPES = (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)

# Tên feature (thứ tự = thứ tự delta) -> (kind, định nghĩa). Mọi feature là exact / rule-based.
FEATURE_DEFINITIONS: dict[str, tuple[str, str]] = {
    **{
        f"material.count.{chess.piece_name(t)}": ("scalar", f"Số {chess.piece_name(t)} của bên đó đang có trên bàn (đếm từ board; quân phong cấp tính theo loại hiện tại).")
        for t in _MATERIAL_TYPES
    },
    "material.value": ("scalar", "Tổng giá trị quân theo bảng cố định P=1,N=3,B=3,R=5,Q=9; vua không tính. Không dùng để kết luận bên nào hơn."),
    "mobility.legal_moves": ("scalar", "Số nước đi HỢP LỆ (legal, không phải pseudo-legal) của bên đó. Bên đang đến lượt: số thật. Bên còn lại: số nước nếu đến lượt họ (đổi lượt, bỏ quyền en passant), basis=hypothetical_turn_flipped. Không phải strategic mobility."),
    "attack_map.attacker_counts": ("mapping", "Ô -> số quân của bên đó tấn công ô (python-chess attacks: nước bắt theo loại quân, quân trượt bị chặn bởi quân đứng giữa, KHÔNG x-ray, bỏ qua ghim, tốt chỉ tấn công chéo, kể cả ô có quân cùng màu/đối phương). Không phải safe control."),
    "defense_map.defender_counts": ("mapping", "Ô có quân CÙNG MÀU (kể cả vua) -> số quân khác cùng màu tấn công ô đó theo attack map (pseudo, bỏ qua ghim, không x-ray; vua tính là bên bảo vệ dù ô bị đối phương tấn công). Ô trống không thuộc defense map. Không phải khả năng phòng thủ chiến thuật."),
    "piece_activity.pieces": ("mapping", "Ô -> dữ kiện của quân đứng đó: loại, màu, đang ở ô xuất phát chuẩn của loại quân đó hay không (không suy ra lịch sử phát triển), ô tấn công và số ô tấn công. Không có điểm active/inactive."),
    "pawn_structure.passed_pawns": ("set", "Tốt không có tốt đối phương nào ở cột cùng hoặc cột kề trên các hàng phía trước nó (hướng tiến của bên đó)."),
    "pawn_structure.isolated_pawns": ("set", "Tốt không có tốt cùng màu nào ở cột kề (mọi hàng)."),
    "pawn_structure.doubled_pawns": ("set", "Mọi tốt nằm trên cột có từ 2 tốt cùng màu trở lên."),
    "pawn_structure.connected_pawns": ("set", "Hợp của phalanx_pawns, supported_pawns, defending_pawns."),
    "pawn_structure.phalanx_pawns": ("set", "Tốt có tốt cùng màu ở cột kề, cùng hàng."),
    "pawn_structure.supported_pawns": ("set", "Tốt đang được một tốt cùng màu bảo vệ (tốt đó ở cột kề, lùi một hàng so với hướng tiến)."),
    "pawn_structure.defending_pawns": ("set", "Tốt đang bảo vệ một tốt cùng màu (tốt đó ở cột kề, tiến một hàng)."),
    "king_safety.king_square": ("scalar", "Ô của vua."),
    "king_safety.in_check": ("scalar", "Ô vua bị quân đối phương tấn công (với bên đến lượt = đang bị chiếu)."),
    "king_safety.zone_squares": ("set", "King zone: ô vua và các ô kề (tối đa 9, cắt ở biên bàn cờ)."),
    "king_safety.zone_attackers": ("set", "Ô của các quân đối phương có ít nhất một ô tấn công nằm trong king zone (tính từng quân, ghim bị bỏ qua)."),
    "king_safety.zone_attacked_squares": ("set", "Các ô king zone bị ít nhất một quân đối phương tấn công. Không dùng để kết luận vua an toàn/nguy hiểm."),
    "king_safety.legal_escape_squares": ("set", "Ô đến của các nước vua hợp lệ (loại trừ nhập thành; gồm bắt quân). Cùng quy ước basis như mobility. 0 ô không nghĩa là chiếu hết."),
}

_START = chess.Board()
_START_SQUARES: set[tuple[bool, int, int]] = {(p.color, p.piece_type, sq) for sq, p in _START.piece_map().items()}


class FeatureAnalysisError(MoveTraceError):
    """Không thể phân tích feature (FEN/nước đi không hợp lệ)."""


def _sorted_names(squares) -> list[str]:
    return [chess.square_name(s) for s in sorted(squares)]


def _legal_moves(board: chess.Board, color: chess.Color) -> list[chess.Move] | None:
    """Nước hợp lệ của `color`; bên không đến lượt: đổi lượt trên bản sao và bỏ ô en passant."""
    if board.king(color) is None:
        return None
    b = board.copy(stack=False)
    if b.turn != color:
        b.turn = color
        b.ep_square = None
    return list(b.legal_moves)


def _side(board: chess.Board, color: chess.Color, attack: dict, masks: dict, legal: dict) -> SideFeatures:
    enemy = not color
    own = board.occupied_co[color]

    mat = {t: len(board.pieces(t, color)) for t in _MATERIAL_TYPES}
    material = MaterialFeatures(
        counts=MaterialCounts(**{chess.piece_name(t): n for t, n in mat.items()}),
        value=sum(PIECE_VALUES[t] * n for t, n in mat.items()),
    )

    basis = "side_to_move" if board.turn == color else "hypothetical_turn_flipped"
    moves = legal[color]
    if moves is None:
        mobility = MobilityFeatures(status="unavailable", unavailable_reason="thiếu vua: không xác định được nước hợp lệ", basis=basis)
    else:
        mobility = MobilityFeatures(status="available", basis=basis, legal_moves=len(moves))

    cnt = attack[color]
    attack_map = AttackMap(
        squares=_sorted_names(cnt), count=len(cnt), attacker_counts={chess.square_name(s): cnt[s] for s in sorted(cnt)}
    )
    defended = {s: n for s, n in cnt.items() if own & chess.BB_SQUARES[s]}
    defense_map = DefenseMap(
        defended_squares=_sorted_names(defended),
        count=len(defended),
        defender_counts={chess.square_name(s): defended[s] for s in sorted(defended)},
    )

    activity = {}
    for sq in chess.scan_forward(own):
        p = board.piece_at(sq)
        att = list(chess.scan_forward(masks[sq]))
        activity[chess.square_name(sq)] = PieceActivityEntry(
            color=_COLORS[color],
            piece=chess.piece_name(p.piece_type),
            on_standard_initial_square=(color, p.piece_type, sq) in _START_SQUARES,
            attacked_squares=_sorted_names(att),
            attacked_count=len(att),
        )

    return SideFeatures(
        color=_COLORS[color],
        material=material,
        mobility=mobility,
        attack_map=attack_map,
        defense_map=defense_map,
        piece_activity=activity,
        pawn_structure=_pawns(board, color),
        king_safety=_king(board, color, enemy, attack, masks, moves, basis),
    )


def _pawns(board: chess.Board, color: chess.Color) -> PawnStructure:
    own = list(board.pieces(chess.PAWN, color))
    enemy = list(board.pieces(chess.PAWN, not color))
    fwd = 1 if color == chess.WHITE else -1  # hướng tiến theo hàng
    own_set = set(own)
    per_file = Counter(chess.square_file(s) for s in own)

    passed, isolated, doubled, phalanx, supported, defending = set(), set(), set(), set(), set(), set()
    for s in own:
        f, r = chess.square_file(s), chess.square_rank(s)
        adj = [x for x in (f - 1, f + 1) if 0 <= x <= 7]
        if not any(abs(chess.square_file(e) - f) <= 1 and (chess.square_rank(e) - r) * fwd > 0 for e in enemy):
            passed.add(s)
        if not any(per_file[x] for x in adj):
            isolated.add(s)
        if per_file[f] >= 2:
            doubled.add(s)
        for x in adj:
            if chess.square(x, r) in own_set:
                phalanx.add(s)
            if 0 <= r - fwd <= 7 and chess.square(x, r - fwd) in own_set:
                supported.add(s)
            if 0 <= r + fwd <= 7 and chess.square(x, r + fwd) in own_set:
                defending.add(s)
    connected = phalanx | supported | defending
    return PawnStructure(
        passed_pawns=_sorted_names(passed),
        isolated_pawns=_sorted_names(isolated),
        doubled_pawns=_sorted_names(doubled),
        connected_pawns=_sorted_names(connected),
        phalanx_pawns=_sorted_names(phalanx),
        supported_pawns=_sorted_names(supported),
        defending_pawns=_sorted_names(defending),
    )


def _king(board, color, enemy, attack, masks, moves, basis) -> KingSafety:
    ksq = board.king(color)
    if ksq is None:
        return KingSafety(status="unavailable", unavailable_reason="thiếu vua")
    zone = chess.SquareSet(chess.BB_KING_ATTACKS[ksq] | chess.BB_SQUARES[ksq])
    zone_mask = int(zone)
    attackers = [s for s in chess.scan_forward(board.occupied_co[enemy]) if masks[s] & zone_mask]
    attacked = [s for s in zone if s in attack[enemy]]
    escapes = {m.to_square for m in moves if m.from_square == ksq and chess.square_distance(m.from_square, m.to_square) == 1}  # nhập thành = vua đi 2 ô
    return KingSafety(
        status="available",
        king_square=chess.square_name(ksq),
        in_check=ksq in attack[enemy],
        zone_squares=_sorted_names(zone),
        zone_attackers=_sorted_names(attackers),
        zone_attacked_squares=_sorted_names(attacked),
        escape_basis=basis,
        legal_escape_squares=_sorted_names(escapes),
    )


def compute_snapshot(board: chess.Board, role: str) -> FeatureSnapshot:
    """Feature Snapshot của `board` (không sửa board). `role` = "before" | "after"."""
    masks = {sq: board.attacks_mask(sq) for sq in board.piece_map()}
    attack = {chess.WHITE: Counter(), chess.BLACK: Counter()}
    for sq, p in board.piece_map().items():
        attack[p.color].update(chess.scan_forward(masks[sq]))
    legal = {c: _legal_moves(board, c) for c in (chess.WHITE, chess.BLACK)}
    return FeatureSnapshot(
        id=f"FS.{role}",
        role=role,
        definitions_version=DEFINITIONS_VERSION,
        fen=board.fen(),
        side_to_move=_COLORS[board.turn],
        position_status=PositionStatus(
            is_check=board.is_check(), is_checkmate=board.is_checkmate(), is_stalemate=board.is_stalemate()
        ),
        white=_side(board, chess.WHITE, attack, masks, legal),
        black=_side(board, chess.BLACK, attack, masks, legal),
    )


# --- Delta ------------------------------------------------------------------------------------
def _flat(side: SideFeatures) -> dict[str, tuple[str, object, str | None]]:
    """feature -> (kind, giá trị, basis). Đúng thứ tự FEATURE_DEFINITIONS."""
    m, mo, k = side.material, side.mobility, side.king_safety
    ps = side.pawn_structure
    vals: dict[str, tuple[object, str | None]] = {
        **{f"material.count.{n}": (getattr(m.counts, n), None) for n in type(m.counts).model_fields},
        "material.value": (m.value, None),
        "mobility.legal_moves": (mo.legal_moves, mo.basis),
        "attack_map.attacker_counts": (dict(side.attack_map.attacker_counts), None),
        "defense_map.defender_counts": (dict(side.defense_map.defender_counts), None),
        "piece_activity.pieces": ({s: e.model_dump() for s, e in side.piece_activity.items()}, None),
        **{f"pawn_structure.{n}": (getattr(ps, n), None) for n in type(ps).model_fields},
        "king_safety.king_square": (k.king_square, None),
        "king_safety.in_check": (k.in_check, None),
        "king_safety.zone_squares": (k.zone_squares, None),
        "king_safety.zone_attackers": (k.zone_attackers, None),
        "king_safety.zone_attacked_squares": (k.zone_attacked_squares, None),
        "king_safety.legal_escape_squares": (k.legal_escape_squares, k.escape_basis),
    }
    assert list(vals) == list(FEATURE_DEFINITIONS), "FEATURE_DEFINITIONS lệch với snapshot"
    return {n: (FEATURE_DEFINITIONS[n][0], v, b) for n, (v, b) in vals.items()}


def _sq_key(name: str) -> int:
    return chess.parse_square(name)


def _int(x: object) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def compute_deltas(before: FeatureSnapshot, after: FeatureSnapshot) -> list[FeatureDelta]:
    """Delta tính từ HAI snapshot; feature không đổi thì không có bản ghi. Thứ tự: feature rồi trắng, đen."""
    fb = {c: _flat(getattr(before, c)) for c in ("white", "black")}
    fa = {c: _flat(getattr(after, c)) for c in ("white", "black")}
    out: list[FeatureDelta] = []
    for name in FEATURE_DEFINITIONS:
        for color in ("white", "black"):
            kind, vb, bb = fb[color][name]
            _, va, ba = fa[color][name]
            if vb == va:
                continue
            common = dict(
                id=f"FD.{color}.{name}",
                feature=name,
                color=color,
                definitions_version=DEFINITIONS_VERSION,
                before_ref=f"{before.id}.{color}.{name}",
                after_ref=f"{after.id}.{color}.{name}",
                basis_before=bb,
                basis_after=ba,
            )
            if kind == "scalar":
                out.append(ScalarFeatureDelta(**common, before=vb, after=va, change=(va - vb) if _int(vb) and _int(va) else None))
            elif kind == "set":
                both = vb is not None and va is not None
                out.append(
                    SetFeatureDelta(
                        **common,
                        before=vb,
                        after=va,
                        added=sorted(set(va) - set(vb), key=_sq_key) if both else None,
                        removed=sorted(set(vb) - set(va), key=_sq_key) if both else None,
                        count_before=None if vb is None else len(vb),
                        count_after=None if va is None else len(va),
                    )
                )
            else:
                changes = []
                for key in sorted(set(vb) | set(va), key=_sq_key):
                    x, y = vb.get(key), va.get(key)
                    if x != y:
                        changes.append(MappingChange(key=key, before=x, after=y, change=(y - x) if _int(x) and _int(y) else None))
                out.append(MappingFeatureDelta(**common, before=vb, after=va, changes=changes, count_before=len(vb), count_after=len(va)))
    return out


LIMITATIONS = [
    "Số liệu mô tả được tính bằng luật cờ; không phải đánh giá. Feature tăng/giảm không có nghĩa nước đi tốt hay xấu.",
    "Chỉ so sánh position trước và sau NƯỚC ĐẦU TIÊN của best line (PV #1); không phân tích các nước sau hay biến khác.",
    "Attack/defense map là pseudo-attack (bỏ qua ghim, không x-ray, không xét an toàn khi chiếm ô); mobility bên không đến lượt là giá trị giả định (đổi lượt).",
    "Piece activity chỉ là dữ kiện (ô, ô tấn công, ô xuất phát chuẩn), không phải điểm active/inactive; king safety chỉ là chỉ số thành phần, không có điểm tổng hợp.",
    "Chưa có phát hiện đòn chiến thuật (fork, pin, skewer, discovered attack...) và chưa có feature tổng hợp/heuristic.",
]


def compute_report_parts(fen: str, move_uci: str) -> tuple[FeatureSnapshot, FeatureSnapshot, list[FeatureDelta]]:
    """Tính (snapshot trước, snapshot sau, delta). Nước/FEN không hợp lệ -> FeatureAnalysisError."""
    try:
        board = chess.Board(fen)
        move = chess.Move.from_uci(move_uci)
    except ValueError as exc:
        raise FeatureAnalysisError(f"FEN hoặc nước đi không parse được: {exc}") from exc
    if not board.is_legal(move):
        raise FeatureAnalysisError(f"Nước đi {move_uci} không hợp lệ trong position {fen}")
    before = compute_snapshot(board, "before")
    after_board = board.copy(stack=False)
    after_board.push(move)
    after = compute_snapshot(after_board, "after")
    return before, after, compute_deltas(before, after)


def build_feature_report(fen: str, move_uci: str, step_ref: str) -> FeatureReport:
    """Dựng FeatureReport cho `move_uci` trên `fen`."""
    before, after, deltas = compute_report_parts(fen, move_uci)
    return FeatureReport(
        report_version=REPORT_VERSION,
        step_ref=step_ref,
        move_uci=move_uci,
        before=before,
        after=after,
        deltas=deltas,
        limitations=list(LIMITATIONS),
    )
