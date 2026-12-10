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

    def add(group, sc, theme, expect="board", **tags):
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
    for i in range(6):   # popup lớn che nửa bàn cờ
        t = themes[i % 2]
        sc = R.render_scene(pl(), t, ("white_bottom", "black_bottom")[i % 2], 72, True, rng=rng)
        x0, y0, S = sc.box
        R.occlude_rect(sc, (x0 + S * 0.1, y0 + S * 0.25, x0 + S * 0.9, y0 + S * 0.7), color=(250, 250, 250))
        add("occlusion_popup", sc, t)
    for i in range(10):   # mũi tên
        t = themes[i % 2]
        sc = R.render_scene(pl(), t, ("white_bottom", "black_bottom")[i % 2], 72, True, rng=rng)
        a, b = rng.sample(range(64), 2)
        R.draw_arrow(sc, a, b)
        add("arrow", sc, t)
    for i in range(10):   # quân đang kéo
        t = themes[i % 2]
        ori = ("white_bottom", "black_bottom")[i % 2]
        p = random_placement(rng, 40)
        if not p:
            continue
        sq = rng.choice(list(p))
        fx, fy = rng.uniform(1.2, 6.8), rng.uniform(1.2, 6.8)
        sc = R.render_scene(p, t, ori, 72, True, drag=(p[sq], fx, fy), drop_square=sq, rng=rng)
        add("drag", sc, t, dragged=sq, drag_pos=(round(fx, 2), round(fy, 2)))
    # --- adversarial (NGOÀI tiêu chí gate; báo riêng): popup màu gần màu ô, che 2 ô
    for i in range(6):
        t = themes[i % 2]
        sc = R.render_scene(pl(), t, "white_bottom", 72, True, rng=rng)
        x0, y0, S = sc.box
        cs = S / 8
        c, r = rng.randint(0, 6), rng.randint(0, 7)
        R.occlude_rect(sc, (x0 + c * cs, y0 + r * cs, x0 + (c + 2) * cs, y0 + (r + 1) * cs), color=t.light if (r + c) % 2 == 0 else t.dark)
        add("stress_nearcolor_popup", sc, t)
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
