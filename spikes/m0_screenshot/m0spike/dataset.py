"""Sinh bộ ca kiểm thử TỔNG HỢP (seeded). Nhãn GT đến từ bộ dựng, không từ bộ nhận diện."""
from __future__ import annotations

import random
from dataclasses import dataclass, field

import chess
from PIL import Image, ImageDraw

from . import render as R


@dataclass
class Case:
    id: str
    group: str
    scene: R.Scene | None          # None với ảnh âm tính không có GT ô
    image: Image.Image
    theme: str
    expect: str = "board"          # board | no_board
    tags: dict = field(default_factory=dict)


def random_placement(rng: random.Random, plies: int | None = None) -> dict:
    b = chess.Board()
    for _ in range(plies if plies is not None else rng.randint(0, 80)):
        m = list(b.legal_moves)
        if not m:
            break
        b.push(rng.choice(m))
    return {chess.square_name(s): ("w" if p.color else "b") + p.symbol().upper() for s, p in b.piece_map().items()}


SPECIAL = {
    "kings_only": {"e1": "wK", "e8": "bK"},
    "many_queens": {"e1": "wK", "e8": "bK", **{f"{f}2": "wQ" for f in "abcdefgh"}, **{f"{f}7": "bQ" for f in "abcdefgh"}},
    "dense_midgame": None,   # lấp ở dưới
    "rooks_row": {"e1": "wK", "e8": "bK", "a4": "wR", "c4": "wR", "f4": "bR", "h4": "bR"},
}


def _theme_profiles():
    return list(R.THEMES.values())


def make_cases(seed: int, n_standard: int, split: str) -> list[Case]:
    """split: 'dev' | 'test' (seed khác nhau; ngưỡng chỉ chọn trên dev)."""
    rng = random.Random(seed)
    cases: list[Case] = []

    def add(group, sc, theme, expect=None, **tags):
        # ảnh có quân đang kéo / popup / mũi tên / che: bàn cờ KHÔNG được chấp nhận (status != ok), dù các ô còn lại đọc đúng
        if expect is None:
            expect = "reject" if group.startswith(("drag_", "popup_", "occlusion_", "arrow", "limit_")) else "board"
        cases.append(Case(f"{split}-{group}-{len(cases):04d}", group, sc, sc.image, theme.name, expect, tags))

    def pl():
        return random_placement(rng)

    def hl(placement):
        sqs = list(placement) or ["e4", "e2"]
        return tuple(rng.sample(sqs, min(2, len(sqs))))

    themes = _theme_profiles()
    # --- chuẩn: ô 48..110, hai theme, hai hướng, nhãn bật
    for i in range(n_standard):
        th, ori = themes[i % 2], ("white_bottom", "black_bottom")[(i // 2) % 2]
        p = pl()
        sc = R.render_scene(p, th, ori, rng.choice([48, 56, 64, 80, 96, 110]), True, margins=(rng.randint(0, 60),) * 4, rng=rng)
        add("clean", sc, th, labels=True)
    # --- đặc biệt
    for name, p in SPECIAL.items():
        for th in themes:
            for ori in ("white_bottom", "black_bottom"):
                pp = p if p is not None else random_placement(rng, 120)
                add("special", R.render_scene(pp, th, ori, 72, True, rng=rng), th, special=name)
    # --- nhãn tắt / bật
    for i in range(n_standard // 2):
        th, ori = themes[i % 2], ("white_bottom", "black_bottom")[(i // 2) % 2]
        add("labels_off", R.render_scene(pl(), th, ori, rng.choice([56, 80]), False, rng=rng), th, labels=False)
    # --- highlight
    for i in range(n_standard // 2):
        th, ori = themes[i % 2], ("white_bottom", "black_bottom")[(i // 2) % 2]
        p = pl()
        add("highlight", R.render_scene(p, th, ori, 72, True, highlights=hl(p), rng=rng), th)
    # --- scale / jpeg / blur
    for sc_f in (0.5, 0.6, 0.75, 1.5, 2.0, 2.5):
        for i in range(4):
            th, ori = themes[i % 2], ("white_bottom", "black_bottom")[(i // 2) % 2]
            p = pl()
            sc = R.degrade(R.render_scene(p, th, ori, 80, True, highlights=hl(p), rng=rng), scale=sc_f)
            add("scale", sc, th, scale=sc_f)
    for q in (90, 75, 50, 30):
        for i in range(4):
            th, ori = themes[i % 2], ("white_bottom", "black_bottom")[(i // 2) % 2]
            sc = R.degrade(R.render_scene(pl(), th, ori, 80, True, rng=rng), jpeg=q)
            add("jpeg", sc, th, jpeg=q)
    for b in (0.6, 1.0, 1.5, 2.5):
        for i in range(4):
            th, ori = themes[i % 2], ("white_bottom", "black_bottom")[(i // 2) % 2]
            sc = R.degrade(R.render_scene(pl(), th, ori, 80, True, rng=rng), blur=b)
            add("blur", sc, th, blur=b)
    # --- kích thước ô nhỏ
    for cell in (16, 20, 24, 28, 32, 40):
        for i in range(2):
            th = themes[i]
            add("small_cell", R.render_scene(pl(), th, "white_bottom", cell, True, margins=(10,) * 4, rng=rng), th, cell=cell)
    # --- âm tính
    th = themes[0]
    for i in range(6):   # nhiễu / gradient / hộp chữ
        im = Image.new("RGB", (800, 600), (rng.randint(0, 255),) * 3)
        d = ImageDraw.Draw(im)
        for _ in range(60):
            x, y = rng.randint(0, 760), rng.randint(0, 560)
            d.rectangle((x, y, x + rng.randint(5, 120), y + rng.randint(5, 80)), fill=tuple(rng.randint(0, 255) for _ in range(3)))
        cases.append(Case(f"{split}-neg_nobar-{i}", "neg_nobar", None, im, th.name, "no_board"))
    # lưới 6x6 / 10x10 cùng màu ô (không phải 8x8)
    for n in (6, 10, 12):
        im = Image.new("RGB", (720, 720), (49, 46, 43))
        d = ImageDraw.Draw(im)
        cs = 600 // n
        for r in range(n):
            for c in range(n):
                d.rectangle((50 + c * cs, 50 + r * cs, 50 + (c + 1) * cs, 50 + (r + 1) * cs), fill=th.light if (r + c) % 2 == 0 else th.dark)
        cases.append(Case(f"{split}-neg_grid{n}", "neg_nobar", None, im, th.name, "no_board", dict(grid=n)))
    # che một phần
    for i in range(10):
        t = themes[i % 2]
        sc = R.render_scene(pl(), t, ("white_bottom", "black_bottom")[i % 2], 72, True, rng=rng)
        x0, y0, S = sc.box
        cs = S / 8
        w, h = rng.choice([1, 2, 3]) * cs * 0.9, rng.choice([1, 2]) * cs * 0.9
        rx, ry = x0 + rng.uniform(0, S - w), y0 + rng.uniform(0, S - h)
        R.occlude_rect(sc, (rx, ry, rx + w, ry + h), color=(40, 40, 40))
        add("occlusion_small", sc, t)
    # --- quân đang kéo (nhiều kiểu; GT: ô nguồn trống, quân kéo KHÔNG thuộc bàn cờ)
    def drag_case(group, i, fx_fy, scale, alpha=255, need_empty=False, need_piece=False, min_off=0.10, **tags):
        t_ = themes[i % 2]
        ori = ("white_bottom", "black_bottom")[(i // 2) % 2]
        for _ in range(50):
            p = random_placement(rng, rng.randint(20, 60))
            if len(p) < 3:
                continue
            sq = rng.choice(list(p))
            rest = {k: v for k, v in p.items() if k != sq}
            col, row = fx_fy(rng, rest, ori)
            if col is None:
                continue
            # phạm vi hỗ trợ: quân kéo lệch >= min_off ô so với tâm ô gần nhất (>= 2.4x dung sai trọng tâm 4.2% ô)
            # hoặc phóng >= 25%; ca đúng tâm/phóng nhỏ thuộc nhóm limit_* (báo riêng, ngoài gate)
            if min(abs((col % 1) - 0.5), 1) < min_off and min(abs((row % 1) - 0.5), 1) < min_off and scale < 1.2:
                continue
            if need_empty and R.square_at(int(row), int(col), ori) in rest:
                continue
            if need_piece and R.square_at(int(row), int(col), ori) not in rest:
                continue
            sc = R.render_scene(p, t_, ori, 72, True, drag=(p[sq], col, row), drop_square=sq, rng=rng,
                                drag_scale=scale, drag_alpha=alpha)
            add(group, sc, t_, dragged=sq, drag_pos=(round(col, 2), round(row, 2)), drag_scale=scale, **tags)
            return

    uni = lambda rg: (rg.uniform(0.6, 7.4), rg.uniform(0.6, 7.4))
    cen = lambda rg, rest, ori: (rg.randint(0, 7) + 0.5, rg.randint(0, 7) + 0.5)
    edge = lambda rg, rest, ori: (rg.choice([1, 2, 3, 4, 5, 6, 7]) + rg.uniform(-0.08, 0.08), rg.choice([1, 2, 3, 4, 5, 6, 7]) + rg.uniform(-0.08, 0.08))
    off = lambda rg, rest, ori: (rg.randint(0, 7) + 0.5 + rg.choice([-1, 1]) * rg.uniform(0.12, 0.45), rg.randint(0, 7) + 0.5 + rg.choice([-1, 1]) * rg.uniform(0.0, 0.45))
    for i in range(12):
        drag_case("drag_random", i, lambda rg, rest, ori: uni(rg), 1.1)
    for i in range(8):   # quân kéo phóng to rõ (x1.25), đúng tâm ô trống
        drag_case("drag_centre_enlarged_big", i, cen, 1.25, need_empty=True)
    for i in range(10):
        drag_case("drag_cell_edge", i, edge, (1.1, 1.0)[i % 2])
    for i in range(8):   # quân kéo phóng to rõ (x1.25) đúng tâm một ô đang có quân
        drag_case("drag_over_piece_big", i, cen, 1.25, need_piece=True)
    for i in range(10):  # GIỚI HẠN: phóng ~10% (dưới độ nhiễu đo cỡ ~7%) đúng tâm ô trống / ô có quân
        drag_case("limit_drag_centred_enlarge10", i, cen, 1.1, need_empty=bool(i % 2 == 0), need_piece=bool(i % 2), min_off=0.0)
    for i in range(10):
        drag_case("drag_offcentre_samescale", i, off, 1.0)
    vert = lambda rg, rest, ori: (rg.randint(1, 7) + rg.uniform(-0.04, 0.04), rg.randint(1, 7) + rg.uniform(-0.04, 0.04))
    for i in range(14):   # quân kéo nằm đúng đỉnh lưới (giữa 4 ô): hôm trước lọt vào khối góc ô
        drag_case("drag_at_vertex", i, vert, (1.0, 1.1)[i % 2])
    # quân kéo phần lớn nằm TRONG bàn cờ nhưng chạm vùng nhãn tọa độ (góc TL ô cột trái / góc BR ô hàng dưới)
    inl = lambda rg, rest, ori: ((rg.uniform(0.25, 0.55), rg.randint(1, 7) + rg.uniform(-0.1, 0.25)) if rg.random() < 0.5
                                 else (rg.randint(1, 7) + rg.uniform(0.7, 1.05), rg.uniform(7.45, 7.8)))
    for i in range(14):
        drag_case("drag_at_label_zone", i, inl, (1.0, 1.1)[i % 2])
    # GIỚI HẠN THÔNG TIN: tâm quân kéo nằm đúng mép bàn cờ -> hơn nửa quân nằm NGOÀI vùng bàn cờ mà bộ nhận diện phân tích
    outl = lambda rg, rest, ori: ((rg.uniform(-0.05, 0.12), rg.randint(1, 7) + rg.uniform(-0.4, 0.4)) if rg.random() < 0.5
                                  else (rg.randint(1, 7) + rg.uniform(-0.4, 0.4), rg.uniform(7.88, 8.05)))
    for i in range(10):
        drag_case("limit_drag_mostly_outside_board", i, outl, (1.0, 1.1)[i % 2])
    for i in range(6):
        drag_case("drag_translucent", i, lambda rg, rest, ori: uni(rg), 1.1, alpha=170)
    for i in range(6):   # GIỚI HẠN THÔNG TIN: cùng cỡ, đúng tâm ô trống == quân đặt trên ô
        drag_case("limit_drag_exact", i, cen, 1.0, need_empty=True, min_off=0.0)

    def arrows(i):
        t_ = themes[i % 2]
        sc = R.render_scene(pl(), t_, ("white_bottom", "black_bottom")[i % 2], 72, True, rng=rng)
        a, b = rng.sample(range(64), 2)
        R.draw_arrow(sc, a, b)
        add("arrow", sc, t_)
    for i in range(10):
        arrows(i)

    # --- popup / che khuất
    def popup(group, i, nw, nh, color_fn, alpha=255, aligned=True, **tags):
        t_ = themes[i % 2]
        sc = R.render_scene(pl(), t_, ("white_bottom", "black_bottom")[(i // 2) % 2], 72, True, rng=rng)
        x0, y0, S = sc.box
        cs = S / 8
        c, r = rng.randint(0, 8 - nw), rng.randint(0, 8 - nh)
        if aligned:
            rect = (x0 + c * cs, y0 + r * cs, x0 + (c + nw) * cs - 1, y0 + (r + nh) * cs - 1)
        else:
            dx, dy = rng.uniform(0.15, 0.45) * cs, rng.uniform(0.15, 0.45) * cs
            rect = (x0 + c * cs + dx, y0 + r * cs + dy, x0 + (c + nw) * cs + dx, y0 + (r + nh) * cs + dy)
        R.occlude_rect(sc, rect, color=color_fn(t_, r, c), alpha=alpha)
        add(group, sc, t_, **tags)

    light = lambda t_, r, c: t_.light
    dark = lambda t_, r, c: t_.dark
    own = lambda t_, r, c: t_.light if (r + c) % 2 == 0 else t_.dark
    for i in range(12):
        nw, nh = rng.choice([(2, 1), (1, 2), (2, 2), (3, 1), (3, 2)])
        popup("popup_nearcolor_aligned", i, nw, nh, rng.choice([light, dark, own]))
    for i in range(8):
        nw, nh = rng.choice([(2, 1), (2, 2), (3, 2)])
        popup("popup_nearcolor_free", i, nw, nh, rng.choice([light, dark, own]), aligned=False)
    for i in range(10):
        nw, nh = rng.choice([(2, 1), (2, 2), (3, 2), (4, 2)])
        grey = rng.choice([(40, 40, 40), (250, 250, 250), (128, 128, 128), (200, 60, 60)])
        popup("popup_semi", i, nw, nh, lambda t_, r, c, g=grey: g, alpha=rng.randint(90, 190), aligned=bool(i % 2))
    for i in range(6):   # popup đục khác màu, che nhiều ô
        t_ = themes[i % 2]
        sc = R.render_scene(pl(), t_, ("white_bottom", "black_bottom")[i % 2], 72, True, rng=rng)
        x0, y0, S = sc.box
        R.occlude_rect(sc, (x0 + S * 0.1, y0 + S * 0.25, x0 + S * 0.9, y0 + S * 0.7), color=(250, 250, 250))
        add("occlusion_popup", sc, t_)
    for i in range(6):   # nhiều ô cùng màu ô (che >= 16 ô): phải reject toàn ảnh
        popup("popup_many_nearcolor", i, 4, 4, rng.choice([light, dark]))
    for i in range(6):   # GIỚI HẠN THÔNG TIN: một ô bị phủ đúng màu ô của chính nó (ảnh y hệt ô trống)
        popup("limit_overlay_exact_cell", i, 1, 1, own)
    return cases


def cross_theme_cases(seed: int, n: int = 12) -> list[Case]:
    """Ảnh theme B nhưng sẽ chấm với profile theme A (và ngược lại)."""
    rng = random.Random(seed)
    out = []
    for i in range(n):
        th = R.THEME_BROWN if i % 2 == 0 else R.THEME_GREEN
        sc = R.render_scene(random_placement(rng), th, "white_bottom", 72, True, rng=rng)
        out.append(Case(f"cross-{i}", "cross_theme", sc, sc.image, th.name))
    return out
