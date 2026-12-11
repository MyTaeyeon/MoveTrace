"""Sinh asset mascot gốc của dự án ("Tốt MoveTrace") bằng Pillow — vẽ hình học, không dùng ảnh nguồn nào khác.

Chạy lại (tất định): python tools/make_mascot_assets.py
Kết quả: movetrace/desktop/mascot/assets/movetrace_pawn/*.png (256×256 RGBA, ~2× kích thước hiển thị cho DPI cao)
và biểu tượng ứng dụng movetrace/desktop/resources/app.{png,ico}.
Quy ước khung hình tham khảo Shimeji (khung vuông RGBA trong suốt, đánh số theo trạng thái), KHÔNG sao chép ảnh Shimeji.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "movetrace" / "desktop" / "mascot" / "assets" / "movetrace_pawn"
ICON_DIR = OUT.parents[2] / "resources"
SIZE, SS = 256, 4  # kích thước đích, hệ số siêu lấy mẫu (khử răng cưa)
BODY, EDGE, CHEEK = (246, 241, 228, 255), (52, 47, 60, 255), (240, 160, 150, 255)
BADGE = {"success": (46, 160, 90, 255), "warning": (232, 170, 30, 255), "error": (210, 60, 60, 255),
         "listening": (70, 120, 210, 255), "processing": (110, 110, 130, 255)}


def _s(v):  # toạ độ 256 -> canvas siêu lấy mẫu
    return [x * SS for x in v] if isinstance(v, (list, tuple)) else v * SS


def pawn(state: str, frame: int) -> Image.Image:
    im = Image.new("RGBA", (SIZE * SS, SIZE * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w = 5 * SS
    dy = -4 if (state == "success" and frame == 1) else 0
    # bóng
    d.ellipse(_s((70, 226, 186, 242)), fill=(0, 0, 0, 50))
    # đế, thân, cổ, đầu (dáng quân tốt)
    d.rounded_rectangle(_s((64, 196 + dy, 192, 228 + dy)), radius=_s(12), fill=BODY, outline=EDGE, width=w)
    d.polygon(_s((88, 200 + dy, 168, 200 + dy, 150, 130 + dy, 106, 130 + dy)), fill=BODY, outline=EDGE, width=w)
    d.rounded_rectangle(_s((92, 120 + dy, 164, 140 + dy)), radius=_s(10), fill=BODY, outline=EDGE, width=w)
    d.ellipse(_s((82, 40 + dy, 174, 132 + dy)), fill=BODY, outline=EDGE, width=w)
    # mặt
    blink = state == "idle" and frame == 1
    for ex in (110, 146):
        if blink:
            d.line(_s((ex - 7, 84 + dy, ex + 7, 84 + dy)), fill=EDGE, width=w)
        elif state == "error":
            d.line(_s((ex - 6, 78 + dy, ex + 6, 90 + dy)), fill=EDGE, width=w)
            d.line(_s((ex - 6, 90 + dy, ex + 6, 78 + dy)), fill=EDGE, width=w)
        else:
            d.ellipse(_s((ex - 6, 77 + dy, ex + 6, 91 + dy)), fill=EDGE)
    for cx in (100, 156):
        d.ellipse(_s((cx - 8, 96 + dy, cx + 8, 104 + dy)), fill=CHEEK)
    if state in ("success", "listening"):
        d.arc(_s((114, 92 + dy, 142, 114 + dy)), 20, 160, fill=EDGE, width=w)
    elif state in ("warning", "error"):
        d.arc(_s((116, 104 + dy, 140, 120 + dy)), 200, 340, fill=EDGE, width=w)
    else:
        d.line(_s((120, 106 + dy, 136, 106 + dy)), fill=EDGE, width=w)
    # huy hiệu trạng thái (góc trên phải)
    col = BADGE.get(state)
    if col:
        d.ellipse(_s((176, 20, 236, 80)), fill=col, outline=EDGE, width=w)
        if state == "success":
            d.line(_s((190, 50, 202, 62, 222, 36)), fill=(255, 255, 255, 255), width=8 * SS, joint="curve")
        elif state == "warning":
            d.line(_s((206, 32, 206, 56)), fill=(255, 255, 255, 255), width=8 * SS)
            d.ellipse(_s((201, 62, 211, 72)), fill=(255, 255, 255, 255))
        elif state == "error":
            d.line(_s((194, 38, 218, 62)), fill=(255, 255, 255, 255), width=8 * SS)
            d.line(_s((194, 62, 218, 38)), fill=(255, 255, 255, 255), width=8 * SS)
        elif state == "listening":
            d.arc(_s((192, 30, 220, 58)), 180, 360, fill=(255, 255, 255, 255), width=6 * SS)
            d.line(_s((220, 44, 206, 56, 206, 62)), fill=(255, 255, 255, 255), width=6 * SS)
            d.ellipse(_s((202, 66, 210, 74)), fill=(255, 255, 255, 255))
        elif state == "processing":
            for k, x in enumerate((192, 206, 220)):
                r = 7 if k == frame % 3 else 4
                d.ellipse(_s((x - r, 50 - r, x + r, 50 + r)), fill=(255, 255, 255, 255))
    return im.resize((SIZE, SIZE), Image.LANCZOS)


FRAMES = {"idle": 2, "listening": 1, "processing": 3, "success": 2, "warning": 1, "error": 1}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for state, n in FRAMES.items():
        for f in range(n):
            pawn(state, f).save(OUT / f"{state}_{f + 1}.png", optimize=True)
    icon = pawn("idle", 0)
    ICON_DIR.mkdir(parents=True, exist_ok=True)
    icon.save(ICON_DIR / "app.png", optimize=True)
    icon.save(ICON_DIR / "app.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print(f"Đã ghi {sum(FRAMES.values())} khung vào {OUT} và biểu tượng vào {ICON_DIR}")


if __name__ == "__main__":
    main()
