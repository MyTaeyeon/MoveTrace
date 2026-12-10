"""Sprite quân cờ TỰ VẼ (không phải tài sản chess.com). Hai style khác nhau để mô phỏng hai theme."""
from __future__ import annotations

from dataclasses import dataclass

from PIL import Image, ImageDraw

SS = 4  # supersample


@dataclass(frozen=True)
class SpriteStyle:
    name: str
    white_fill: tuple
    white_line: tuple
    black_fill: tuple
    black_line: tuple
    wscale: float = 1.0   # co giãn ngang quanh x=50
    teeth: int = 3        # số răng của xe
    line: int = 3


STYLE_A = SpriteStyle("A", (250, 250, 250), (20, 20, 20), (60, 60, 60), (15, 15, 15))
STYLE_B = SpriteStyle("B", (235, 235, 225), (90, 70, 50), (70, 55, 40), (25, 15, 10), wscale=0.92, teeth=4, line=4)


def _geoms(kind: str, st: SpriteStyle):
    base = [("rect", (22, 80, 78, 90))]
    if kind == "P":
        return [("ellipse", (38, 18, 62, 42)), ("poly", [(40, 42), (60, 42), (68, 80), (32, 80)]), ("rect", (28, 80, 72, 90))]
    if kind == "R":
        g = [("rect", (30, 30, 70, 80)), ("rect", (24, 20, 76, 32))]
        n = st.teeth
        w = 52 / (2 * n - 1)
        for i in range(n):
            x = 24 + 2 * i * w
            g.append(("rect", (x, 10, x + w, 21)))
        return g + base
    if kind == "B":
        return [("ellipse", (32, 28, 68, 80)), ("ellipse", (44, 10, 56, 24)), ("line", (40, 46, 60, 32)), *base]
    if kind == "N":
        return [("poly", [(30, 80), (34, 55), (24, 45), (30, 30), (50, 14), (58, 22), (72, 36), (70, 80)]), ("ellipse", (46, 28, 52, 34)), *base]
    if kind == "Q":
        return [("poly", [(34, 80), (40, 40), (60, 40), (66, 80)]),
                ("poly", [(28, 40), (26, 14), (38, 28), (50, 10), (62, 28), (74, 14), (72, 40)]), *base]
    if kind == "K":
        return [("poly", [(34, 80), (40, 44), (60, 44), (66, 80)]), ("rect", (34, 34, 66, 46)),
                ("rect", (46, 6, 54, 34)), ("rect", (38, 14, 62, 22)), *base]
    raise ValueError(kind)


def make_sprite(piece: str, st: SpriteStyle, size: int) -> Image.Image:
    """piece như 'wK', 'bP'. Trả về RGBA size x size."""
    color, kind = piece[0], piece[1]
    fill, line = (st.white_fill, st.white_line) if color == "w" else (st.black_fill, st.black_line)
    big = Image.new("RGBA", (100 * SS, 100 * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    w = st.line * SS

    def tx(x):
        return (50 + (x - 50) * st.wscale) * SS

    def ty(y):
        return y * SS

    for kind_g, c in _geoms(kind, st):
        if kind_g == "poly":
            pts = [(tx(x), ty(y)) for x, y in c]
            d.polygon(pts, fill=fill)
            d.line(pts + [pts[0]], fill=line, width=w, joint="curve")
        elif kind_g == "rect":
            x0, y0, x1, y1 = c
            d.rectangle((tx(x0), ty(y0), tx(x1), ty(y1)), fill=fill, outline=line, width=w)
        elif kind_g == "ellipse":
            x0, y0, x1, y1 = c
            d.ellipse((tx(x0), ty(y0), tx(x1), ty(y1)), fill=fill, outline=line, width=w)
        elif kind_g == "line":
            x0, y0, x1, y1 = c
            d.line((tx(x0), ty(y0), tx(x1), ty(y1)), fill=line, width=w)
    return big.resize((size, size), Image.LANCZOS)
