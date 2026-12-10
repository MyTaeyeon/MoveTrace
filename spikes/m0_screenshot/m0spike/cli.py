"""CLI thử nghiệm cho PO:  python -m m0spike.cli calibrate start.png profile.npz
                           python -m m0spike.cli recognize img.png profile.npz [--box X Y S]"""
from __future__ import annotations

import argparse
import sys

from PIL import Image

from .profile import CalibrationError, Profile, calibrate
from .recognize import recognize

SYM = {"empty": " . ", "uncertain": " ? "}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="m0spike")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("calibrate")
    c.add_argument("image")
    c.add_argument("out")
    r = sub.add_parser("recognize")
    r.add_argument("image")
    r.add_argument("profile")
    r.add_argument("--box", nargs=3, type=float, metavar=("X", "Y", "S"), help="khung bàn cờ thủ công (px)")
    a = ap.parse_args(argv)
    if a.cmd == "calibrate":
        try:
            p = calibrate(Image.open(a.image))
        except CalibrationError as e:
            print(f"Hiệu chuẩn thất bại: {e}", file=sys.stderr)
            return 1
        p.save(a.out)
        print(f"Đã lưu {a.out}; nhãn tọa độ: {'có' if p.labels else 'KHÔNG'}; chẩn đoán: {p.diag}")
        return 0
    rd = recognize(Image.open(a.image), Profile.load(a.profile), box=tuple(a.box) if a.box else None)
    print(f"status={rd.status} reason={rd.reason!r} orientation={rd.orientation} {rd.orientation_info} thời gian={rd.seconds:.3f}s")
    if rd.grid:
        print(f"lưới: x0={rd.grid.x0:.1f} y0={rd.grid.y0:.1f} cạnh={rd.grid.size:.1f} ô={rd.grid.cell:.1f}px parity={rd.grid.parity_ok:.2f}")
    for row in range(8):
        print("".join(SYM.get(s["label"], f" {s['label']}") if s["label"] in SYM else f"{s['label']:>3}" for s in rd.squares[row * 8:row * 8 + 8]))
    for i in rd.uncertain:
        s = rd.squares[i]
        print(f"  uncertain ô ảnh (hàng {i // 8}, cột {i % 8}): {s['reason']} iou={s['iou']:.2f} margin={s['margin']:.2f} top1={s['top1']} top2={s['top2']}")
    return 0 if rd.status == "ok" else 2


if __name__ == "__main__":
    raise SystemExit(main())
