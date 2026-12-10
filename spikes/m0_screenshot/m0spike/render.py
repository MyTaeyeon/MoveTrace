"""Bộ dựng screenshot TỔNG HỢP (sprite tự vẽ). Chỉ để kiểm thử; KHÔNG phải ảnh chess.com thật.

Ground truth đến từ `placement` đầu vào của bộ dựng, độc lập với bộ nhận diện.
Giả định bố cục nhãn tọa độ (CHƯA kiểm với chess.com): chữ số hạng ở góc trên-trái ô cột trái,
chữ cái cột ở góc dưới-phải ô hàng dưới.
"""
from __future__ import annotations

import io
import random
from dataclasses import dataclass, field

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .sprites import STYLE_A, STYLE_B, SpriteStyle, make_sprite

FILES = "abcdefgh"


@dataclass(frozen=True)
class Theme:
    name: str
    light: tuple
    dark: tuple
    sprites: SpriteStyle


THEME_GREEN = Theme("green_A", (238, 238, 210), (118, 150, 86), STYLE_A)
THEME_BROWN = Theme("brown_B", (240, 217, 181), (181, 136, 99), STYLE_B)
THEMES = {t.name: t for t in (THEME_GREEN, THEME_BROWN)}

START = {f"{FILES[i]}1": "w" + p for i, p in enumerate("RNBQKBNR")}
START |= {f"{FILES[i]}2": "wP" for i in range(8)}
START |= {f"{FILES[i]}8": "b" + p for i, p in enumerate("RNBQKBNR")}
START |= {f"{FILES[i]}7": "bP" for i in range(8)}


def square_at(row: int, col: int, orientation: str) -> str:
    """Ô cờ ở (hàng, cột) ảnh, 0-index từ trên-trái."""
    if orientation == "white_bottom":
        return f"{FILES[col]}{8 - row}"
    if orientation == "black_bottom":
        return f"{FILES[7 - col]}{row + 1}"
    raise ValueError(orientation)


def grid_labels(placement: dict, orientation: str) -> list[str]:
    return [placement.get(square_at(r, c, orientation), "empty") for r in range(8) for c in range(8)]


@dataclass
class Scene:
    image: Image.Image
    labels: list              # 64 nhãn GT theo hàng ảnh
    orientation: str
    box: tuple                # (x0, y0, S) trên ảnh cuối (xấp xỉ +-0.5px)
    cell: float
    occluded: set = field(default_factory=set)  # chỉ số ô (0..63) bị che >= 30%
    tags: dict = field(default_factory=dict)


def _font(px: int):
    return ImageFont.load_default(size=max(6, px))


def render_scene(placement: dict, theme: Theme, orientation: str = "white_bottom", cell: int = 80,
                 labels_on: bool = True, highlights: tuple = (), margins=(30, 40, 50, 60),
                 bg=(49, 46, 43), rng: random.Random | None = None, drag: tuple | None = None,
                 drop_square: str | None = None, drag_scale: float = 1.1, drag_alpha: int = 255) -> Scene:
    """drag=(piece, fx, fy): vẽ quân đang kéo tại toạ độ ô thực (fx, fy) (đơn vị ô, từ trên-trái bàn cờ);
    drop_square: ô nguồn bị bỏ trống."""
    rng = rng or random.Random(0)
    S = cell * 8
    ml, mt, mr, mb = margins
    W, H = ml + S + mr, mt + S + mb
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    # trang trí UI giả quanh bàn cờ (thanh tên người chơi)
    d.rectangle((ml, 4, ml + S // 2, max(5, mt - 8)), fill=(70, 66, 62))
    d.rectangle((ml, mt + S + 8, ml + S // 2, mt + S + max(9, mb - 6)), fill=(70, 66, 62))
    f = _font(int(cell * 0.2))
    cache: dict = {}
    for r in range(8):
        for c in range(8):
            sq = square_at(r, c, orientation)
            light = (r + c) % 2 == 0
            col = theme.light if light else theme.dark
            x, y = ml + c * cell, mt + r * cell
            d.rectangle((x, y, x + cell - 1, y + cell - 1), fill=col)
            if sq in highlights:
                ov = Image.new("RGBA", (cell, cell), (255, 255, 51, 120))
                img.paste(Image.alpha_composite(Image.new("RGBA", (cell, cell), col + (255,)), ov).convert("RGB"), (x, y))
            if labels_on:
                lc = theme.dark if light else theme.light
                if c == 0:
                    d.text((x + int(cell * 0.04), y + int(cell * 0.02)), sq[1], fill=lc, font=f)
                if r == 7:
                    d.text((x + cell - int(cell * 0.2), y + cell - int(cell * 0.28)), sq[0], fill=lc, font=f)
            p = placement.get(sq)
            if p and sq != drop_square:
                sp = cache.setdefault(p, make_sprite(p, theme.sprites, cell))
                img.paste(sp, (x, y), sp)
    occluded: set = set()
    if drag:
        p, fx, fy = drag
        sp = make_sprite(p, theme.sprites, int(round(cell * drag_scale)))
        if drag_alpha < 255:
            sp.putalpha(sp.getchannel("A").point(lambda v: v * drag_alpha // 255))
        px, py = int(round(ml + fx * cell - sp.width / 2)), int(round(mt + fy * cell - sp.height / 2))
        img.paste(sp, (px, py), sp)
        # ô bị quân kéo phủ >= 30% diện tích ô (theo hộp sprite 'phần quân' 22%..78% x 10%..90% y)
        bx0, bx1 = px + 0.22 * sp.width, px + 0.78 * sp.width
        by0, by1 = py + 0.10 * sp.height, py + 0.90 * sp.height
        for i in range(64):
            r, c = divmod(i, 8)
            cx0, cy0 = ml + c * cell, mt + r * cell
            ix = max(0, min(bx1, cx0 + cell) - max(bx0, cx0))
            iy = max(0, min(by1, cy0 + cell) - max(by0, cy0))
            if ix * iy >= 0.3 * cell * cell:
                occluded.add(i)
    lab = grid_labels({k: v for k, v in placement.items() if k != drop_square}, orientation)
    return Scene(img, lab, orientation, (ml, mt, S), float(cell), occluded)


def cell_index_at(scene: Scene, x: float, y: float):
    x0, y0, S = scene.box
    c, r = int((x - x0) // (S / 8)), int((y - y0) // (S / 8))
    return r * 8 + c if 0 <= r < 8 and 0 <= c < 8 else None


def occlude_rect(scene: Scene, rect: tuple, color=(40, 40, 40), alpha: int = 255) -> None:
    """Che hình chữ nhật (toạ độ ảnh). Ghi nhận các ô bị che >= 30% vào scene.occluded."""
    ov = Image.new("RGBA", scene.image.size, (0, 0, 0, 0))
    ImageDraw.Draw(ov).rectangle(rect, fill=color + (alpha,))
    scene.image = Image.alpha_composite(scene.image.convert("RGBA"), ov).convert("RGB")
    x0, y0, S = scene.box
    cs = S / 8
    for i in range(64):
        r, c = divmod(i, 8)
        cx0, cy0 = x0 + c * cs, y0 + r * cs
        ix = max(0, min(rect[2], cx0 + cs) - max(rect[0], cx0))
        iy = max(0, min(rect[3], cy0 + cs) - max(rect[1], cy0))
        if ix * iy >= 0.3 * cs * cs and alpha >= 230:   # chỉ lớp phủ (gần) đục mới che mất nội dung ô
            scene.occluded.add(i)


def draw_arrow(scene: Scene, a: int, b: int, color=(255, 170, 0), alpha=170) -> None:
    x0, y0, S = scene.box
    cs = S / 8

    def centre(i):
        r, c = divmod(i, 8)
        return x0 + (c + 0.5) * cs, y0 + (r + 0.5) * cs

    (ax, ay), (bx, by) = centre(a), centre(b)
    ov = Image.new("RGBA", scene.image.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    d.line((ax, ay, bx, by), fill=color + (alpha,), width=int(cs * 0.25))
    d.ellipse((bx - cs * 0.22, by - cs * 0.22, bx + cs * 0.22, by + cs * 0.22), fill=color + (alpha,))
    scene.image = Image.alpha_composite(scene.image.convert("RGBA"), ov).convert("RGB")
    # ô nằm dưới mũi tên (ở trên đường thẳng) coi là bị che
    for i in range(64):
        r, c = divmod(i, 8)
        px, py = x0 + (c + 0.5) * cs, y0 + (r + 0.5) * cs
        # khoảng cách điểm-đoạn
        vx, vy = bx - ax, by - ay
        t = max(0, min(1, ((px - ax) * vx + (py - ay) * vy) / (vx * vx + vy * vy or 1)))
        dist = ((px - ax - t * vx) ** 2 + (py - ay - t * vy) ** 2) ** 0.5
        if dist < cs * 0.2 and alpha >= 230:
            scene.occluded.add(i)


def degrade(scene: Scene, scale: float = 1.0, jpeg: int | None = None, blur: float = 0.0) -> Scene:
    img = scene.image
    if blur:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    x0, y0, S = scene.box
    if scale != 1.0:
        img = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.LANCZOS)
        x0, y0, S = x0 * scale, y0 * scale, S * scale
    if jpeg:
        b = io.BytesIO()
        img.save(b, "JPEG", quality=jpeg)
        img = Image.open(io.BytesIO(b.getvalue())).convert("RGB")
    return Scene(img, scene.labels, scene.orientation, (x0, y0, S), S / 8, scene.occluded, scene.tags)
