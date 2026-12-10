"""Chế độ ảnh THẬT do PO cung cấp. Manifest JSON:

{ "images": [
   {"image": "cal_01.png", "role": "calibration", "theme": "t1"},          # thế cờ ban đầu, Trắng ở dưới
   {"image": "hl_01.png", "role": "highlight_calibration", "theme": "t1"}, # CÙNG theme, có highlight nước vừa đi; ô đi/ô đến phải
                                                                          # gồm một ô sáng và một ô tối (vd 1.Nf3: g1 tối, f3 sáng).
                                                                          # Không có ảnh này: mọi ô highlight bị coi là không đáng tin (uncertain)
   {"image": "g01.png", "role": "eval", "theme": "t1",
    "placement": "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R",   # trường 1 của FEN (nhãn chuẩn do PO xác nhận)
    "orientation": "white_bottom", "labels_visible": true, "group": "midgame"} ] }

Không có/không đủ ảnh -> báo "BLOCKED ON PO DATA", không tạo dữ liệu giả.
"""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

from . import render as R
from .bench import GATE_EXCLUDE, report_md, evaluate
from .dataset import Case
from .profile import calibrate, calibrate_highlights

MIN_REAL = 30


def fen_to_placement(field: str) -> dict:
    pl = {}
    for ri, row in enumerate(field.split("/")):
        f = 0
        for ch in row:
            if ch.isdigit():
                f += int(ch)
            else:
                pl[f"{'abcdefgh'[f]}{8 - ri}"] = ("w" if ch.isupper() else "b") + ch.upper()
                f += 1
    return pl


def run_manifest(path: Path, out: Path):
    base = path.parent
    man = json.loads(path.read_text(encoding="utf-8"))["images"]
    cal = [m for m in man if m.get("role") == "calibration"]
    ev = [m for m in man if m.get("role") == "eval"]
    lines = [f"# Benchmark ẢNH THẬT chess.com (manifest: {path})", ""]
    if len(ev) < MIN_REAL or not cal:
        lines += [f"**Trạng thái: BLOCKED ON PO DATA** — có {len(ev)} ảnh đánh giá (cần >= {MIN_REAL}) và {len(cal)} ảnh hiệu chuẩn (cần >= 1).", "",
                  "Chưa thể kết luận khả năng nhận diện screenshot chess.com thật. Kết quả dưới đây (nếu có) chỉ để thử harness."]
    profiles = {}
    for m in cal:
        profiles[m["theme"]] = calibrate(Image.open(base / m["image"]))
    for m in man:
        if m.get("role") == "highlight_calibration" and m["theme"] in profiles:
            profiles[m["theme"]] = calibrate_highlights(profiles[m["theme"]], Image.open(base / m["image"]))
    cases = []
    for m in ev:
        if m["theme"] not in profiles:
            lines.append(f"- BỎ QUA {m['image']}: chưa có ảnh hiệu chuẩn cho theme {m['theme']}")
            continue
        pl = fen_to_placement(m["placement"])
        ori = m["orientation"]
        scene = R.Scene(Image.open(base / m["image"]).convert("RGB"), R.grid_labels(pl, ori), ori, (0, 0, 0), 0.0)
        cases.append(Case(m["image"], m.get("group", "real"), scene, scene.image, m["theme"], tags=dict(labels=m.get("labels_visible"))))
    if cases:
        recs = evaluate(cases, profiles)
        for r in recs:
            r.pop("grid_err", None)   # không có khung GT cho ảnh thật (trừ khi PO cung cấp)
        lines.append(report_md("Ảnh thật", "REAL (PO cung cấp)", recs))
    (out / "real_report.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines)[:1500])
