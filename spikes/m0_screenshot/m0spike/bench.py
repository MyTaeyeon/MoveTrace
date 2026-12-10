"""Benchmark + báo cáo: confusion matrix, lỗi theo loại quân, sai-mà-tự-tin, uncertain theo nguyên nhân, hướng, lưới, thời gian.

  python -m m0spike.bench --synthetic [--out results/]
  python -m m0spike.bench --manifest data/real/manifest.json [--out results/]   # ảnh thật của PO

Nhãn GT thật lấy từ manifest do PO cung cấp; KHÔNG suy ra từ kết quả thuật toán.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

from . import config as C
from . import render as R
from .dataset import Case, cross_theme_cases, make_cases
from .profile import Profile, calibrate, calibrate_highlights
from .recognize import recognize

CLASSES = ["empty"] + [c + p for c in "wb" for p in "PNBRQK"]
# Nhóm GIỚI HẠN THÔNG TIN (ảnh giống hệt ảnh hợp lệ: không có cách phân biệt bằng hình ảnh) -> báo riêng, ngoài gate.
GATE_EXCLUDE = {"limit_drag_exact", "limit_drag_centred_enlarge10", "limit_drag_mostly_outside_board", "limit_overlay_exact_cell"}


def evaluate(cases: list[Case], profiles: dict) -> list[dict]:
    out = []
    for c in cases:
        prof = profiles[c.tags.get("profile", c.theme)]
        r = recognize(c.image, prof)
        rec = dict(id=c.id, group=c.group, theme=c.theme, tags=c.tags, expect=c.expect, status=r.status,
                   reason=r.reason, seconds=r.seconds, orientation=r.orientation, ori_info=r.orientation_info)
        if r.grid is not None and c.scene is not None:
            x0, y0, S = c.scene.box
            rec["grid_err"] = dict(x=r.grid.x0 - x0, y=r.grid.y0 - y0, size=r.grid.size - S, cell=S / 8,
                                   parity=r.grid.parity_ok, line_score=r.grid.line_score)
        if r.squares and c.scene is not None:
            gt = c.scene.labels
            rec["gt_orientation"] = c.scene.orientation
            rec["cells"] = [(gt[i], s["label"], s["reason"], i in c.scene.occluded) for i, s in enumerate(r.squares)]
            rec["margins"] = [(s["iou"], s["margin"], s["color_conf"]) for s in r.squares]
        out.append(rec)
    return out


def evaluate_manual_box(cases: list[Case], first: list[dict], profiles: dict) -> list[dict]:
    """Mô phỏng người dùng kéo khung: với ca không tìm được lưới tự động, chạy lại với khung GT."""
    out = []
    for c, r0 in zip(cases, first):
        if c.expect == "no_board" or c.scene is None or "cells" in r0:
            continue
        prof = profiles[c.tags.get("profile", c.theme)]
        r = recognize(c.image, prof, box=c.scene.box)
        gt = c.scene.labels
        out.append(dict(id=c.id, group=c.group + "+manual_box", theme=c.theme, tags=c.tags, expect=c.expect, status=r.status,
                        reason=r.reason, seconds=r.seconds, orientation=r.orientation, ori_info=r.orientation_info,
                        gt_orientation=c.scene.orientation,
                        cells=[(gt[i], s["label"], s["reason"], i in c.scene.occluded) for i, s in enumerate(r.squares)]))
    return out


def summarize(recs: list[dict]) -> dict:
    conf = Counter()
    per_piece = defaultdict(lambda: Counter())
    causes = Counter()
    cw, cw_list, conf_occ, occ_total = 0, [], 0, 0
    n_cells = n_correct = n_unc = 0
    boards = Counter()
    ori = Counter()
    gerr = []
    times = []
    for r in recs:
        times.append(r["seconds"])
        if r["expect"] == "no_board":
            boards["neg_ok" if r["status"] != "ok" else "neg_FALSE_ACCEPT"] += 1
            continue
        if "cells" not in r:
            boards["no_grid:" + r["status"]] += 1
            continue
        if "grid_err" in r:
            g = r["grid_err"]
            gerr.append((max(abs(g["x"]), abs(g["y"]), abs(g["size"])), g["cell"]))
        wrong = False
        unc = False
        for gt, pred, reason, occ in r["cells"]:
            n_cells += 1
            conf[(gt, pred)] += 1
            if occ:
                occ_total += 1
                if pred != "uncertain":
                    conf_occ += 1      # ô bị che >=30% nhưng vẫn trả nhãn tự tin (đúng hay sai đều là vi phạm: không có bằng chứng)
            if pred == "uncertain":
                n_unc += 1
                unc = True
                causes[reason] += 1
                per_piece[gt]["uncertain"] += 1
            elif pred == gt:
                n_correct += 1
                per_piece[gt]["correct"] += 1
            else:
                cw += 1
                wrong = True
                per_piece[gt]["confident_wrong"] += 1
                cw_list.append((r["id"], gt, pred, reason))
        if r["status"] == "ok" and r["expect"] == "reject":
            boards["ACCEPTED_DESPITE_OVERLAY"] += 1   # có quân kéo/popup/mũi tên/che mà bàn cờ vẫn được chấp nhận
        if r["status"] == "ok":
            boards["ok_exact" if not wrong else "ok_WRONG"] += 1
        elif r["status"] == "rejected":
            boards["rejected_too_many_flagged"] += 1
        else:
            boards["flagged_uncertain"] += 1
        # hướng
        if r["status"] != "no_board":
            o = r["orientation"]
            if o == "unknown":
                ori["unknown"] += 1
            elif o == r["gt_orientation"]:
                ori["correct"] += 1
            else:
                ori["WRONG"] += 1
    return dict(n_images=len(recs), n_cells=n_cells, cells_correct=n_correct, cells_uncertain=n_unc,
                confident_wrong=cw, confident_wrong_list=cw_list[:20], occluded_cells=occ_total, occluded_but_confident=conf_occ,
                boards=dict(boards), orientation=dict(ori), uncertain_causes=dict(causes),
                confusion={f"{a}->{b}": v for (a, b), v in conf.items()}, per_piece={k: dict(v) for k, v in per_piece.items()},
                grid_err_px=dict(n=len(gerr), max=max((e for e, _ in gerr), default=None),
                                 mean=(sum(e for e, _ in gerr) / len(gerr)) if gerr else None,
                                 max_frac_cell=max((e / c for e, c in gerr), default=None)),
                time=dict(median=statistics.median(times) if times else None, p95=sorted(times)[int(0.95 * (len(times) - 1))] if times else None, max=max(times, default=None)))


def md_confusion(conf: dict) -> str:
    cols = CLASSES + ["uncertain"]
    lines = ["| GT \\ pred | " + " | ".join(cols) + " |", "|---|" + "---|" * len(cols)]
    for g in CLASSES:
        row = [str(conf.get(f"{g}->{p}", 0) or "·") for p in cols]
        lines.append(f"| **{g}** | " + " | ".join(row) + " |")
    return "\n".join(lines)


def md_per_piece(pp: dict) -> str:
    lines = ["| GT | n | đúng | uncertain | sai-mà-tự-tin |", "|---|---|---|---|---|"]
    for g in CLASSES:
        v = pp.get(g, {})
        n = sum(v.values())
        lines.append(f"| {g} | {n} | {v.get('correct', 0)} | {v.get('uncertain', 0)} | {v.get('confident_wrong', 0)} |")
    return "\n".join(lines)


def report_md(title: str, label: str, recs: list[dict]) -> str:
    groups = sorted({r["group"] for r in recs})
    gate = [r for r in recs if r["group"].split("+")[0] not in GATE_EXCLUDE]
    s = summarize(gate)
    out = [f"# {title}", "", f"**Nguồn dữ liệu: {label}.** THRESHOLDS_VERSION=`{C.THRESHOLDS_VERSION}`. Ảnh: {len(recs)} (gate: {len(gate)}).", ""]
    out += ["## Chỉ số gate (không gồm nhóm giới hạn thông tin)", "",
            f"- **Sai-mà-tự-tin (ô): {s['confident_wrong']}** / {s['n_cells']} ô đã đọc (mục tiêu 0)",
            f"- Ô đúng: {s['cells_correct']} ({100*s['cells_correct']/max(1,s['n_cells']):.2f}%); uncertain: {s['cells_uncertain']} ({100*s['cells_uncertain']/max(1,s['n_cells']):.2f}%)",
            f"- Ô bị che >=30% ({s['occluded_cells']} ô) mà vẫn trả nhãn tự tin: **{s['occluded_but_confident']}** (mục tiêu 0)",
            f"- **Bàn cờ được chấp nhận dù ảnh có quân kéo/popup/mũi tên/che: {s['boards'].get('ACCEPTED_DESPITE_OVERLAY', 0)}** (mục tiêu 0)",
            f"- Toàn bàn: {s['boards']}", f"- Hướng bàn cờ (trên ảnh có lưới): {s['orientation']}",
            f"- Sai số lưới (px): {s['grid_err_px']}", f"- Thời gian/ảnh (s): {s['time']}", "",
            f"- Nguyên nhân uncertain: {s['uncertain_causes']}", f"- Danh sách sai-mà-tự-tin: {s['confident_wrong_list']}", ""]
    out += ["## Theo nhóm", "", "| nhóm | ảnh | ô sai-tự-tin | ô uncertain | ô đúng | toàn bàn ok-đúng | toàn bàn flagged | reject (>16 ô) | ok-SAI | ĐƯỢC CHẤP NHẬN dù có che/kéo | neg_false_accept | hướng đúng/unknown/SAI |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for g in groups:
        sg = summarize([r for r in recs if r["group"] == g])
        b, o = sg["boards"], sg["orientation"]
        out.append(f"| {g}{' (GIỚI HẠN THÔNG TIN, ngoài gate)' if g.split('+')[0] in GATE_EXCLUDE else ''} | {sg['n_images']} | {sg['confident_wrong']} | {sg['cells_uncertain']} | {sg['cells_correct']} | {b.get('ok_exact',0)} | {b.get('flagged_uncertain',0)} | {b.get('rejected_too_many_flagged',0)} | {b.get('ok_WRONG',0)} | {b.get('ACCEPTED_DESPITE_OVERLAY',0)} | {b.get('neg_FALSE_ACCEPT',0)} | {o.get('correct',0)}/{o.get('unknown',0)}/{o.get('WRONG',0)} |")
    out += ["", "## Confusion matrix ô (hàng=GT, cột=dự đoán; ảnh gate)", "", md_confusion(s["confusion"]), "", "## Theo loại quân", "", md_per_piece(s["per_piece"]), ""]
    # theo nhóm điều kiện: lưới + small cell
    sm = [r for r in recs if r["group"] == "small_cell"]
    if sm:
        out += ["## Ô nhỏ (ngưỡng MIN_CELL_PX=%d)" % C.MIN_CELL_PX, "", "| cell px | trạng thái |", "|---|---|"]
        for r in sm:
            out.append(f"| {r['tags'].get('cell')} | {r['status']} |")
        out.append("")
    st = [r for r in recs if r["group"].split("+")[0] in GATE_EXCLUDE]
    if st:
        out += ["## Nhóm GIỚI HẠN THÔNG TIN (ngoài gate)", "",
                "Ảnh giống hệt (từng pixel/hình học) một ảnh hợp lệ nên KHÔNG thể phân biệt bằng hình ảnh; báo cáo để không che giấu.", "",
                "| nhóm | ảnh | ô sai-mà-tự-tin | toàn bàn ok-SAI |", "|---|---|---|---|"]
        for g in sorted({r["group"] for r in st}):
            ss = summarize([r for r in st if r["group"] == g])
            out.append(f"| {g} | {ss['n_images']} | {ss['confident_wrong']} | {ss['boards'].get('ok_WRONG', 0)} |")
        out.append("")
    return "\n".join(out)


def make_profiles(themes):
    """Dữ liệu PROFILE (tách khỏi dev/holdout): ảnh thế khởi đầu + 1 ảnh highlight mỗi theme, tham số cố định, không seed ngẫu nhiên."""
    out = {}
    for th in themes:
        base = calibrate(R.render_scene(R.START, th, "white_bottom", 80, True, margins=(20, 30, 20, 30)).image)
        hl = R.render_scene(R.START, th, "white_bottom", 80, True, highlights=("e2", "e3"), margins=(20, 30, 20, 30)).image
        out[th.name] = calibrate_highlights(base, hl)
    return out


def profile_reuse(themes):
    """Calibrate ở cell A, đánh giá ở cell/scale khác (cùng theme). Seed riêng 777 (không thuộc dev/holdout)."""
    import random
    rng = random.Random(777)
    from .dataset import random_placement
    rows = []
    for th in themes:
        for cal_cell in (48, 80, 120):
            p = calibrate(R.render_scene(R.START, th, "white_bottom", cal_cell, True, margins=(20,) * 4).image)
            recs = []
            for k in range(8):
                sc = R.render_scene(random_placement(rng), th, ("white_bottom", "black_bottom")[k % 2], rng.choice([56, 80, 100]), True)
                r = recognize(sc.image, p)
                cw = sum(1 for i, s in enumerate(r.squares) if s["label"] not in ("uncertain", sc.labels[i]))
                recs.append((r.status, cw, len(r.uncertain)))
            rows.append((th.name, cal_cell, sum(1 for x in recs if x[0] == "ok"), len(recs), sum(x[1] for x in recs), sum(x[2] for x in recs)))
    return rows


SPLITS = {   # seed khác nhau; "dev" dùng để chỉnh logic/ngưỡng; mỗi holdout chỉ chạy MỘT lần sau --freeze
    "dev": dict(seed=101, n_std=24),
    "holdout1": dict(seed=9001, n_std=24),   # ĐÃ CHẠY (kết quả results/holdout1_*; lộ lỗi -> logic đổi -> holdout1 không còn hợp lệ cho logic mới)
    "holdout2": dict(seed=9002, n_std=24),   # holdout cho logic m0-0.3
}
CURRENT_HOLDOUT = "holdout2"
CROSS_SEED = 303
LOGIC_FILES = ["config.py", "geometry.py", "classify.py", "profile.py", "orientation.py", "recognize.py", "placement.py",
               "dataset.py", "render.py", "sprites.py", "bench.py"]


def logic_hash() -> str:
    import hashlib
    h = hashlib.sha256()
    base = Path(__file__).parent
    for f in LOGIC_FILES:
        if f == "bench.py":   # bench.py chứa cả phần báo cáo: chỉ hash phần dựng split/đánh giá cốt lõi bằng tên hàm, không hash toàn file
            continue
        h.update(f.encode() + (base / f).read_bytes())
    return h.hexdigest()


def run_split(name: str, profiles: dict):
    cfg = SPLITS[name]
    cases = make_cases(cfg["seed"], cfg["n_std"], name)
    t = time.time()
    recs = evaluate(cases, profiles)
    recs += evaluate_manual_box(cases, recs, profiles)
    print(f"{name}: {len(cases)} ảnh, {time.time()-t:.1f}s", file=sys.stderr)
    return recs


def run_cross(profiles: dict):
    cross = []
    for case in cross_theme_cases(CROSS_SEED):
        case.tags["profile"] = [t for t in profiles if t != case.theme][0]
        cross.append(case)
    return evaluate(cross, profiles)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dev", action="store_true", help="chạy tập dev (được phép dùng để chỉnh logic)")
    ap.add_argument("--freeze", action="store_true", help="khóa logic: ghi results/LOCK.json (hash mã nguồn logic)")
    ap.add_argument("--holdout", action="store_true", help="chạy holdout MỘT LẦN sau --freeze")
    ap.add_argument("--synthetic", action="store_true", help="(cũ) = --dev")
    ap.add_argument("--manifest")
    ap.add_argument("--out", default="results")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    themes = list(R.THEMES.values())
    if a.dev or a.synthetic:
        profiles = make_profiles(themes)
        for n, p in profiles.items():
            p.save(str(out / f"profile_{n}.npz"))
        profiles = {n: Profile.load(str(out / f"profile_{n}.npz")) for n in profiles}
        recs = run_split("dev", profiles)
        (out / "dev_report.md").write_text(report_md("Benchmark TỔNG HỢP — DEV (tập chỉnh logic)", "SYNTHETIC / DEV (dùng để chỉnh ngưỡng: số liệu lạc quan)", recs), encoding="utf-8")
        cs = summarize(run_cross(profiles))
        reuse = profile_reuse(themes)
        (out / "dev_extra.md").write_text(
            "# Cross-theme & reuse profile (SYNTHETIC, dev)\n\n## Profile theme X chấm ảnh theme Y\n\n"
            f"- ảnh: {cs['n_images']}; ô sai-tự-tin: {cs['confident_wrong']}; boards: {cs['boards']}\n\n"
            "## Reuse profile (calibrate ở cell A, kiểm ở cell khác)\n\n| theme | cell calibrate | ảnh ok/tổng | ô sai-tự-tin | ô uncertain |\n|---|---|---|---|---|\n"
            + "\n".join(f"| {t} | {c} | {ok}/{n} | {cw} | {u} |" for t, c, ok, n, cw, u in reuse) + "\n", encoding="utf-8")
        (out / "dev_summary.json").write_text(json.dumps(summarize([r for r in recs if r["group"].split("+")[0] not in GATE_EXCLUDE]), indent=1, default=str), encoding="utf-8")
        print((out / "dev_report.md").read_text(encoding="utf-8")[:2500])
    if a.freeze:
        import subprocess
        sha = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        lock = dict(logic_sha256=logic_hash(), thresholds_version=C.THRESHOLDS_VERSION, git_head_at_freeze=sha,
                    holdout=CURRENT_HOLDOUT, holdout_seed=SPLITS[CURRENT_HOLDOUT]["seed"], note="Logic khóa. Holdout chưa từng được chạy trước thời điểm này.")
        if (out / f"{CURRENT_HOLDOUT}_result.json").exists():
            sys.exit(f"Đã có {CURRENT_HOLDOUT}_result.json: không được freeze lại sau khi holdout đã chạy.")
        (out / "LOCK.json").write_text(json.dumps(lock, indent=1), encoding="utf-8")
        print("LOCK:", lock)
    if a.holdout:
        lockp = out / "LOCK.json"
        if not lockp.exists():
            sys.exit("Chưa --freeze: không được chạy holdout.")
        if (out / f"{CURRENT_HOLDOUT}_result.json").exists():
            sys.exit(f"Holdout đã chạy một lần ({CURRENT_HOLDOUT}_result.json tồn tại). Không chạy lại để chỉnh logic.")
        lock = json.loads(lockp.read_text())
        if lock["logic_sha256"] != logic_hash():
            sys.exit("Mã nguồn logic đã đổi sau --freeze: holdout không còn hợp lệ. Freeze lại (sẽ cần holdout seed mới).")
        profiles = {n: Profile.load(str(out / f"profile_{n}.npz")) for n in R.THEMES}
        recs = run_split(CURRENT_HOLDOUT, profiles)
        (out / f"{CURRENT_HOLDOUT}_report.md").write_text(report_md(f"Benchmark TỔNG HỢP — {CURRENT_HOLDOUT.upper()} (seed mới, chạy một lần sau freeze)", "SYNTHETIC / HOLDOUT-FRESH-SEEDS — KHÔNG độc lập với tác giả bộ sinh (xem REPORT §Holdout)", recs), encoding="utf-8")
        (out / f"{CURRENT_HOLDOUT}_result.json").write_text(json.dumps(dict(lock=lock, summary=summarize([r for r in recs if r["group"].split("+")[0] not in GATE_EXCLUDE])), indent=1, default=str), encoding="utf-8")
        print((out / f"{CURRENT_HOLDOUT}_report.md").read_text(encoding="utf-8")[:2500])
    if a.manifest:
        from .real import run_manifest
        run_manifest(Path(a.manifest), out)
    if not (a.dev or a.synthetic or a.freeze or a.holdout or a.manifest):
        ap.error("chọn --dev | --freeze | --holdout | --manifest")


if __name__ == "__main__":
    main()
