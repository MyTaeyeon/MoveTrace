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
from .profile import Profile, calibrate
from .recognize import recognize

CLASSES = ["empty"] + [c + p for c in "wb" for p in "PNBRQK"]
GATE_EXCLUDE = {"stress_nearcolor_popup"}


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
        if c.expect != "board" or c.scene is None or "cells" in r0:
            continue
        prof = profiles[c.tags.get("profile", c.theme)]
        r = recognize(c.image, prof, box=c.scene.box)
        gt = c.scene.labels
        out.append(dict(id=c.id, group=c.group + "+manual_box", theme=c.theme, tags=c.tags, expect="board", status=r.status,
                        reason=r.reason, seconds=r.seconds, orientation=r.orientation, ori_info=r.orientation_info,
                        gt_orientation=c.scene.orientation,
                        cells=[(gt[i], s["label"], s["reason"], i in c.scene.occluded) for i, s in enumerate(r.squares)]))
    return out


def summarize(recs: list[dict]) -> dict:
    conf = Counter()
    per_piece = defaultdict(lambda: Counter())
    causes = Counter()
    cw, cw_list, conf_occ = 0, [], 0
    n_cells = n_correct = n_unc = 0
    boards = Counter()
    ori = Counter()
    gerr = []
    times = []
    for r in recs:
        times.append(r["seconds"])
        if r["expect"] == "no_board":
            boards["neg_ok" if r["status"] in ("no_board", "too_small") else "neg_FALSE_ACCEPT"] += 1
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
            if pred == "uncertain":
                n_unc += 1
                unc = True
                causes[reason] += 1
                per_piece[gt]["uncertain"] += 1
            elif pred == gt:
                n_correct += 1
                per_piece[gt]["correct"] += 1
                if occ:
                    conf_occ += 1
            else:
                cw += 1
                wrong = True
                per_piece[gt]["confident_wrong"] += 1
                cw_list.append((r["id"], gt, pred, reason))
        if r["status"] == "ok":
            boards["ok_exact" if not wrong else "ok_WRONG"] += 1
        else:
            boards["uncertain"] += 1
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
                confident_wrong=cw, confident_wrong_list=cw_list[:20], confident_correct_on_occluded=conf_occ,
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
    gate = [r for r in recs if r["group"] not in GATE_EXCLUDE]
    s = summarize(gate)
    out = [f"# {title}", "", f"**Nguồn dữ liệu: {label}.** THRESHOLDS_VERSION=`{C.THRESHOLDS_VERSION}`. Ảnh: {len(recs)} (gate: {len(gate)}).", ""]
    out += ["## Chỉ số gate (không gồm nhóm stress)", "",
            f"- **Sai-mà-tự-tin (ô): {s['confident_wrong']}** / {s['n_cells']} ô đã đọc (mục tiêu 0)",
            f"- Ô đúng: {s['cells_correct']} ({100*s['cells_correct']/max(1,s['n_cells']):.2f}%); uncertain: {s['cells_uncertain']} ({100*s['cells_uncertain']/max(1,s['n_cells']):.2f}%)",
            f"- Ô bị che >=30% mà vẫn trả nhãn đúng-tự-tin (trùng hợp, không có bằng chứng): {s['confident_correct_on_occluded']}",
            f"- Toàn bàn: {s['boards']}", f"- Hướng bàn cờ (trên ảnh có lưới): {s['orientation']}",
            f"- Sai số lưới (px): {s['grid_err_px']}", f"- Thời gian/ảnh (s): {s['time']}", "",
            f"- Nguyên nhân uncertain: {s['uncertain_causes']}", f"- Danh sách sai-mà-tự-tin: {s['confident_wrong_list']}", ""]
    out += ["## Theo nhóm", "", "| nhóm | ảnh | ô sai-tự-tin | ô uncertain | ô đúng | toàn bàn ok-đúng | toàn bàn uncertain | ok-SAI | neg_false_accept | hướng đúng/unknown/SAI |", "|---|---|---|---|---|---|---|---|---|---|"]
    for g in groups:
        sg = summarize([r for r in recs if r["group"] == g])
        b, o = sg["boards"], sg["orientation"]
        out.append(f"| {g}{' (stress, ngoài gate)' if g in GATE_EXCLUDE else ''} | {sg['n_images']} | {sg['confident_wrong']} | {sg['cells_uncertain']} | {sg['cells_correct']} | {b.get('ok_exact',0)} | {b.get('uncertain',0)} | {b.get('ok_WRONG',0)} | {b.get('neg_FALSE_ACCEPT',0)} | {o.get('correct',0)}/{o.get('unknown',0)}/{o.get('WRONG',0)} |")
    out += ["", "## Confusion matrix ô (hàng=GT, cột=dự đoán; ảnh gate)", "", md_confusion(s["confusion"]), "", "## Theo loại quân", "", md_per_piece(s["per_piece"]), ""]
    # theo nhóm điều kiện: lưới + small cell
    sm = [r for r in recs if r["group"] == "small_cell"]
    if sm:
        out += ["## Ô nhỏ (ngưỡng MIN_CELL_PX=%d)" % C.MIN_CELL_PX, "", "| cell px | trạng thái |", "|---|---|"]
        for r in sm:
            out.append(f"| {r['tags'].get('cell')} | {r['status']} |")
        out.append("")
    st = [r for r in recs if r["group"] in GATE_EXCLUDE]
    if st:
        ss = summarize(st)
        out += ["## Stress (ngoài gate): popup màu gần màu ô", "",
                f"- ô sai-mà-tự-tin: **{ss['confident_wrong']}**, toàn bàn ok-SAI: {ss['boards'].get('ok_WRONG', 0)} / {ss['n_images']} ảnh; chi tiết: {ss['confident_wrong_list']}", ""]
    return "\n".join(out)


def profile_reuse(profiles, themes):
    """Calibrate ở cell A, đánh giá ở cell B/scale khác (cùng theme)."""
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


def run_synthetic(out_dir: Path, seed_dev=101, seed_test=202, n_std=24):
    themes = list(R.THEMES.values())
    profiles = {th.name: calibrate(R.render_scene(R.START, th, "white_bottom", 80, True, margins=(20, 30, 20, 30)).image) for th in themes}
    for n, p in profiles.items():
        p.save(str(out_dir / f"profile_{n}.npz"))
    # kiểm round-trip profile
    reload = {n: Profile.load(str(out_dir / f"profile_{n}.npz")) for n in profiles}
    res = {}
    for split, seed in (("dev", seed_dev), ("test", seed_test)):
        cases = make_cases(seed, n_std, split)
        t = time.time()
        recs = evaluate(cases, reload)
        recs += evaluate_manual_box(cases, recs, reload)
        res[split] = recs
        print(f"{split}: {len(cases)} ảnh, {time.time()-t:.1f}s", file=sys.stderr)
    cross = []
    for case in cross_theme_cases(303):
        other = [t for t in profiles if t != case.theme][0]
        case.tags["profile"] = other
        cross.append(case)
    res["cross"] = evaluate(cross, reload)
    return res, profiles


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--manifest")
    ap.add_argument("--out", default="results")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    if a.synthetic:
        res, profiles = run_synthetic(out)
        for split in ("dev", "test"):
            (out / f"synthetic_{split}.md").write_text(report_md(f"Benchmark TỔNG HỢP — {split}", "SYNTHETIC (sprite tự vẽ, KHÔNG phải chess.com)", res[split]), encoding="utf-8")
        cs = summarize(res["cross"])
        reuse = profile_reuse(profiles, list(R.THEMES.values()))
        (out / "synthetic_extra.md").write_text(
            "# Cross-theme & reuse profile (SYNTHETIC)\n\n## Profile theme X chấm ảnh theme Y (không được sai-mà-tự-tin)\n\n"
            f"- ảnh: {cs['n_images']}; ô sai-tự-tin: {cs['confident_wrong']}; boards: {cs['boards']}; trạng thái: {Counter(r['status'] for r in res['cross'])}\n\n"
            "## Reuse profile: calibrate ở cell A, kiểm ở cell khác (cùng theme)\n\n| theme | cell calibrate | ảnh ok/tổng | ô sai-tự-tin | ô uncertain |\n|---|---|---|---|---|\n"
            + "\n".join(f"| {t} | {c} | {ok}/{n} | {cw} | {u} |" for t, c, ok, n, cw, u in reuse) + "\n", encoding="utf-8")
        (out / "synthetic_summary.json").write_text(json.dumps({k: summarize([r for r in v if r["group"] not in GATE_EXCLUDE]) for k, v in res.items()}, indent=1, default=str), encoding="utf-8")
        print((out / "synthetic_test.md").read_text(encoding="utf-8")[:3000])
    if a.manifest:
        from .real import run_manifest
        run_manifest(Path(a.manifest), out)
    if not a.synthetic and not a.manifest:
        ap.error("chọn --synthetic và/hoặc --manifest")


if __name__ == "__main__":
    main()
