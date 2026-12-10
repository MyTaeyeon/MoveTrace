"""Hardening M0: quân kéo, popup/che khuất, không tạo placement khi còn ô chưa xác định, khóa holdout."""
import json
import random

import chess
import numpy as np
import pytest
from PIL import Image

from m0spike import bench
from m0spike import config as C
from m0spike import render as R
from m0spike.bench import make_profiles
from m0spike.dataset import make_cases, random_placement
from m0spike.placement import BoardNotAccepted, accept_reasons, placement_field
from m0spike.profile import CalibrationError, calibrate, calibrate_highlights
from m0spike.recognize import recognize

THEMES = list(R.THEMES.values())


@pytest.fixture(scope="module")
def profiles():
    return make_profiles(THEMES)


def _confident_wrong(r, sc):
    return [(i, sc.labels[i], s["label"]) for i, s in enumerate(r.squares) if s["label"] not in ("uncertain", sc.labels[i])]


def _assert_rejected(r, sc, label=""):
    """Ảnh không đủ bằng chứng: không ok, không ô sai-mà-tự-tin, không ô bị che mà vẫn tự tin, không tạo placement."""
    assert r.status != "ok", label
    assert not _confident_wrong(r, sc), label
    assert not [i for i in sc.occluded if r.squares and r.squares[i]["label"] != "uncertain"], label
    with pytest.raises(BoardNotAccepted):
        placement_field(r, "white_bottom")


def _pl(seed, plies=40):
    p = random_placement(random.Random(seed), plies)
    assert len(p) >= 4
    return p


# ---------------- A. quân đang kéo
def _drag_scene(th, pl, ori, drag_sq, fx, fy, scale, alpha=255):
    return R.render_scene(pl, th, ori, 72, True, drag=(pl[drag_sq], fx, fy), drop_square=drag_sq, drag_scale=scale, drag_alpha=alpha)


@pytest.mark.parametrize("th", THEMES, ids=lambda t: t.name)
def test_dragged_piece_positions_are_rejected(th, profiles):
    rng = random.Random(f"drag-{th.name}")
    pl = _pl(11)
    sqs = list(pl)
    drag_sq = sqs[0]
    rest = {k: v for k, v in pl.items() if k != drag_sq}
    ori = "white_bottom"
    empty_cells = [(c, r) for r in range(8) for c in range(8) if R.square_at(r, c, ori) not in rest]
    piece_cells = [(c, r) for r in range(8) for c in range(8) if R.square_at(r, c, ori) in rest]
    cases = []
    for (c, r) in rng.sample(empty_cells, 4):
        cases.append(("centre-empty-x1.25", c + .5, r + .5, 1.25))
        cases.append(("edge-x1.1", c + .02, r + .97, 1.1))
        cases.append(("edge-x1.0", c + .05, r + .5, 1.0))
        cases.append(("offcentre-x1.0", c + .5 + .3, r + .5 - .2, 1.0))
    for (c, r) in rng.sample(piece_cells, 4):
        cases.append(("over-piece-x1.25", c + .5, r + .5, 1.25))
        cases.append(("near-other-piece-x1.0", c + .5 + .35, r + .5, 1.0))
    for label, fx, fy, sc_ in cases:
        sc = _drag_scene(th, pl, ori, drag_sq, fx, fy, sc_)
        for box in (None, sc.box):
            r_ = recognize(sc.image, profiles[th.name], box=box)
            if r_.status == "no_board":
                continue
            _assert_rejected(r_, sc, f"{label} {fx:.2f},{fy:.2f} box={box is not None}")


@pytest.mark.parametrize("th", THEMES, ids=lambda t: t.name)
@pytest.mark.parametrize("scale", [1.0, 1.1])
def test_dragged_piece_at_grid_vertex_is_rejected(th, scale, profiles):
    """Hồi quy từ holdout1: quân kéo nằm đúng đỉnh lưới (giữa 4 ô) từng lọt vào khối góc ô và bị chấp nhận."""
    pl = _pl(14)
    drag_sq = list(pl)[1]
    for vc, vr, dx, dy in ((4, 3, 0.03, -0.08), (6, 5, 0.01, -0.08), (2, 2, -0.03, 0.02), (5, 6, 0.0, 0.0), (3, 4, 0.04, -0.04), (7, 1, 0.02, 0.03)):
        sc = _drag_scene(th, pl, "white_bottom", drag_sq, vc + dx, vr + dy, scale)
        for box in (None, sc.box):
            r = recognize(sc.image, profiles[th.name], box=box)
            if r.status == "no_board":
                continue
            _assert_rejected(r, sc, f"vertex {vc},{vr} {dx},{dy} s{scale} box={box is not None}")


@pytest.mark.parametrize("th", THEMES, ids=lambda t: t.name)
def test_dragged_piece_on_label_zones_is_rejected(th, profiles):
    """Vùng nhãn tọa độ không phải điểm mù: quân kéo chạm mép trái/mép dưới bàn cờ vẫn bị phát hiện."""
    pl = _pl(15)
    drag_sq = list(pl)[2]
    for fx, fy in ((0.05, 3.0), (0.1, 5.4), (0.0, 1.5), (2.0, 7.95), (4.6, 7.92), (6.0, 8.0)):
        for scale in (1.0, 1.1):
            sc = _drag_scene(th, pl, "white_bottom", drag_sq, fx, fy, scale)
            r = recognize(sc.image, profiles[th.name], box=sc.box)
            _assert_rejected(r, sc, f"label-zone {fx},{fy} s{scale}")


def test_label_zone_exclusion_is_only_the_glyph_footprint(profiles):
    from m0spike.classify import label_zone_mask
    z = label_zone_mask(profiles[THEMES[0].name].labels)
    block = C.CORNER * C.CORNER
    assert z[0].sum() > 0 and z[9].sum() == 0 and z[63].sum() > 0     # ô giữa bàn cờ: không có vùng nhãn
    assert all(z[i].sum() < 0.5 * block for i in (0, 8, 16, 57, 63))   # mỗi vùng chỉ là vết glyph, không phải cả khối góc
    assert z[56].sum() < 1.0 * block                                  # ô (7,0) có hai vùng


def test_translucent_dragged_piece_is_rejected(profiles):
    th = THEMES[0]
    pl = _pl(12)
    drag_sq = list(pl)[0]
    for fx, fy in ((3.4, 4.1), (2.5, 2.5), (6.2, 1.8)):
        sc = _drag_scene(th, pl, "white_bottom", drag_sq, fx, fy, 1.1, alpha=170)
        r = recognize(sc.image, profiles[th.name], box=sc.box)
        _assert_rejected(r, sc, f"translucent {fx},{fy}")


@pytest.mark.xfail(strict=True, reason="GIỚI HẠN THÔNG TIN: quân kéo cùng cỡ, đúng tâm ô trống, ảnh giống hệt quân đặt trên ô")
def test_limit_dragged_piece_exact_centre_same_scale(profiles):
    th = THEMES[0]
    pl = _pl(13)
    drag_sq = list(pl)[0]
    rest = {k: v for k, v in pl.items() if k != drag_sq}
    c, r = next((c, r) for r in range(8) for c in range(8) if R.square_at(r, c, "white_bottom") not in rest)
    sc = _drag_scene(th, pl, "white_bottom", drag_sq, c + .5, r + .5, 1.0)
    rd = recognize(sc.image, profiles[th.name], box=sc.box)
    _assert_rejected(rd, sc)


def test_dragged_piece_cases_in_dataset_are_all_flagged(profiles):
    cases = [c for c in make_cases(55, 2, "t") if c.group.startswith("drag_")]
    assert len(cases) >= 30
    for c in cases:
        r = recognize(c.image, profiles[c.theme], box=c.scene.box)
        _assert_rejected(r, c.scene, c.id)


# ---------------- B. popup / vùng che
def _popup(th, pl, rect_cells, color, alpha=255, ori="white_bottom", shift=(0, 0)):
    sc = R.render_scene(pl, th, ori, 72, True)
    x0, y0, S = sc.box
    cs = S / 8
    c, r, w, h = rect_cells
    R.occlude_rect(sc, (x0 + c * cs + shift[0], y0 + r * cs + shift[1], x0 + (c + w) * cs - 1 + shift[0], y0 + (r + h) * cs - 1 + shift[1]), color=color, alpha=alpha)
    return sc


@pytest.mark.parametrize("th", THEMES, ids=lambda t: t.name)
@pytest.mark.parametrize("which", ["light", "dark", "own"])
@pytest.mark.parametrize("rect", [(3, 4, 2, 1), (1, 1, 2, 2), (2, 5, 3, 1), (4, 2, 3, 2)])
def test_opaque_nearcolor_popups_over_multiple_cells(th, which, rect, profiles):
    pl = _pl(21)
    color = {"light": th.light, "dark": th.dark, "own": th.light if (rect[0] + rect[1]) % 2 == 0 else th.dark}[which]
    sc = _popup(th, pl, rect, color)
    assert sc.occluded
    r = recognize(sc.image, profiles[th.name], box=sc.box)
    _assert_rejected(r, sc, f"{which} {rect}")
    r2 = recognize(sc.image, profiles[th.name])
    if r2.status != "no_board":
        _assert_rejected(r2, sc, f"auto {which} {rect}")


@pytest.mark.parametrize("th", THEMES, ids=lambda t: t.name)
def test_misaligned_nearcolor_popup(th, profiles):
    pl = _pl(22)
    sc = _popup(th, pl, (2, 3, 3, 2), th.light, shift=(23, 17))
    r = recognize(sc.image, profiles[th.name], box=sc.box)
    _assert_rejected(r, sc)


@pytest.mark.parametrize("color,alpha", [((40, 40, 40), 120), ((250, 250, 250), 150), ((200, 60, 60), 100), ((128, 128, 128), 190)])
def test_translucent_popup_never_gives_confident_wrong(color, alpha, profiles):
    th = THEMES[1]
    pl = _pl(23)
    sc = _popup(th, pl, (2, 2, 4, 2), color, alpha=alpha)
    r = recognize(sc.image, profiles[th.name], box=sc.box)
    assert not _confident_wrong(r, sc)
    assert r.status != "ok"   # nền mọi ô bị phủ lệch màu -> không đủ bằng chứng
    with pytest.raises(BoardNotAccepted):
        placement_field(r, "white_bottom")


def test_popup_covering_many_cells_rejects_whole_image(profiles):
    th = THEMES[0]
    pl = _pl(24)
    sc = _popup(th, pl, (1, 1, 5, 5), th.light)
    r = recognize(sc.image, profiles[th.name], box=sc.box)
    assert r.status == "rejected" and len(r.uncertain) > C.MAX_FLAGGED
    _assert_rejected(r, sc)


def test_adjacent_empty_cells_are_not_trusted(profiles):
    """2 ô kề nhau (d4 tối, e4 sáng) bị phủ cùng màu ô sáng: d4 lộ sai màu -> e4 kề nó không được đọc 'empty'."""
    th = THEMES[0]
    pl = {"e1": "wK", "e8": "bK"}
    sc = _popup(th, pl, (3, 4, 2, 1), th.light)   # d4 (sáng) + e4 (tối)
    r = recognize(sc.image, profiles[th.name], box=sc.box)
    i_dark, i_light = 4 * 8 + 3, 4 * 8 + 4    # ảnh (hàng 4, cột 3)=d4 tối; (4,4)=e4 sáng
    assert r.squares[i_dark]["label"] == "uncertain" and r.squares[i_dark]["reason"] == "bg_mismatch"
    assert r.squares[i_light]["label"] == "uncertain" and r.squares[i_light]["reason"] == "adjacent_to_overlay"


@pytest.mark.xfail(strict=True, reason="GIỚI HẠN THÔNG TIN: một ô bị phủ đúng màu ô của chính nó giống hệt ô trống (không ô kề nào lộ dấu hiệu)")
def test_limit_single_cell_exact_colour_overlay(profiles):
    th = THEMES[0]
    pl = {"e1": "wK", "e8": "bK", "d4": "wQ"}
    sc = _popup(th, pl, (3, 4, 1, 1), th.dark)   # che d4 (ô TỐI) bằng đúng màu ô tối của chính nó
    r = recognize(sc.image, profiles[th.name], box=sc.box)
    _assert_rejected(r, sc)


# ---------------- highlight: chỉ chấp nhận màu đã học
def test_unlearned_highlight_is_fail_closed(profiles):
    th = THEMES[0]
    base = calibrate(R.render_scene(R.START, th, "white_bottom", 80, True, margins=(20, 30, 20, 30)).image)   # KHÔNG có tints
    pl = _pl(31)
    sc = R.render_scene(pl, th, "white_bottom", 72, True, highlights=("e2", "e4"))
    r0 = recognize(sc.image, base)
    assert r0.status != "ok" and any(r0.squares[i]["reason"] == "bg_mismatch" for i in r0.uncertain)
    assert not _confident_wrong(r0, sc)
    r1 = recognize(sc.image, profiles[th.name])
    assert r1.status == "ok" and r1.labels == sc.labels


def test_highlight_calibration_rejects_bad_images():
    th = THEMES[0]
    base = calibrate(R.render_scene(R.START, th, "white_bottom", 80, True, margins=(20, 30, 20, 30)).image)
    with pytest.raises(CalibrationError):   # không có highlight
        calibrate_highlights(base, R.render_scene(R.START, th, "white_bottom", 80, True, margins=(20, 30, 20, 30)).image)
    sc = R.render_scene(R.START, th, "white_bottom", 80, True, margins=(20, 30, 20, 30))
    x0, y0, S = sc.box
    R.occlude_rect(sc, (x0 + 100, y0 + 100, x0 + 400, y0 + 300), color=(250, 250, 250))
    with pytest.raises(CalibrationError):   # popup đục (3 ô, cả hai loại ô cùng màu): không phải lớp phủ trong suốt
        calibrate_highlights(base, sc.image)
    sc2 = R.render_scene(R.START, th, "white_bottom", 80, True, highlights=("e2",), margins=(20, 30, 20, 30))
    with pytest.raises(CalibrationError, match="sáng và một ô tối"):   # chỉ một loại ô: không kiểm chứng được
        calibrate_highlights(base, sc2.image)
    sc3 = R.render_scene(R.START, th, "white_bottom", 80, True, margins=(20, 30, 20, 30))
    R.occlude_rect(sc3, (x0 + 160, y0 + 240, x0 + 319, y0 + 319), color=(250, 250, 250))  # 2 ô liền kề (sáng+tối) cùng màu popup
    with pytest.raises(CalibrationError):
        calibrate_highlights(base, sc3.image)


# ---------------- C. quy tắc chấp nhận / không tạo placement khi chưa đủ
def _board_field(pl):
    b = chess.Board(None)
    for sq, p in pl.items():
        b.set_piece_at(chess.parse_square(sq), chess.Piece.from_symbol(p[1] if p[0] == "w" else p[1].lower()))
    return b.board_fen()


@pytest.mark.parametrize("ori", ["white_bottom", "black_bottom"])
@pytest.mark.parametrize("th", THEMES, ids=lambda t: t.name)
def test_placement_roundtrip_when_accepted(th, ori, profiles):
    rng = random.Random(f"pf-{th.name}-{ori}")
    for _ in range(3):
        pl = random_placement(rng)
        sc = R.render_scene(pl, th, ori, 72, True, highlights=("e2", "e4"))
        r = recognize(sc.image, profiles[th.name])
        assert placement_field(r) == _board_field(pl)             # hướng tự phát hiện
        assert placement_field(r, ori) == _board_field(pl)        # hướng người dùng trùng


def test_placement_requires_orientation_when_unknown(profiles):
    th = THEMES[0]
    pl = _pl(41)
    sc = R.render_scene(pl, th, "black_bottom", 72, False)
    r = recognize(sc.image, profiles[th.name])
    assert r.status == "ok" and r.orientation == "unknown"
    with pytest.raises(BoardNotAccepted, match="hướng"):
        placement_field(r)
    assert placement_field(r, "black_bottom") == _board_field(pl)
    assert placement_field(r, "white_bottom") != _board_field(pl)   # người dùng chọn sai hướng -> kết quả khác (lỗi của người dùng, không phải suy đoán)


def test_placement_rejects_conflicting_orientation(profiles):
    th = THEMES[1]
    sc = R.render_scene(_pl(42), th, "white_bottom", 72, True)
    r = recognize(sc.image, profiles[th.name])
    assert r.orientation == "white_bottom"
    with pytest.raises(BoardNotAccepted, match="mâu thuẫn"):
        placement_field(r, "black_bottom")
    with pytest.raises(BoardNotAccepted):
        placement_field(r, "sideways")


def test_no_placement_when_any_cell_uncertain(profiles):
    th = THEMES[0]
    pl = _pl(43)
    sc = R.render_scene(pl, th, "white_bottom", 72, True)
    x0, y0, S = sc.box
    R.occlude_rect(sc, (x0 + 5, y0 + 5, x0 + 40, y0 + 40), color=(10, 10, 10))
    r = recognize(sc.image, profiles[th.name], box=sc.box)
    assert r.uncertain
    assert any("uncertain" in w or "status" in w for w in accept_reasons(r, "white_bottom"))
    with pytest.raises(BoardNotAccepted):
        placement_field(r, "white_bottom")
    for status in ("no_board", "too_small"):
        from m0spike.recognize import Reading
        with pytest.raises(BoardNotAccepted):
            placement_field(Reading(status), "white_bottom")


# ---------------- ảnh âm tính / mờ / nhỏ / sai theme
def test_negative_images_are_never_accepted(profiles):
    th = THEMES[0]
    rng = random.Random(5)
    imgs = [Image.new("RGB", (800, 600), (30, 30, 30)), Image.new("RGB", (800, 600), th.light), Image.new("RGB", (800, 600), th.dark)]
    arr = np.random.default_rng(5).integers(0, 255, (600, 800, 3), dtype=np.uint8)
    imgs.append(Image.fromarray(arr))
    stripes = np.zeros((640, 640, 3), np.uint8)
    stripes[:] = th.light
    stripes[::2] = th.dark
    imgs.append(Image.fromarray(stripes))   # sọc cùng màu ô, không phải lưới 8x8
    for c in make_cases(3, 1, "n"):
        if c.group == "neg_nobar":
            imgs.append(c.image)
    for im in imgs:
        r = recognize(im, profiles[th.name])
        assert r.status != "ok"
        with pytest.raises(BoardNotAccepted):
            placement_field(r, "white_bottom")


@pytest.mark.parametrize("blur", [2.5, 3.5])
def test_blurred_images_are_not_confidently_wrong(blur, profiles):
    th = THEMES[0]
    sc = R.degrade(R.render_scene(_pl(51), th, "white_bottom", 80, True), blur=blur)
    r = recognize(sc.image, profiles[th.name])
    assert not _confident_wrong(r, sc)
    assert r.status != "ok"


@pytest.mark.parametrize("cell", [12, 16, 20, 23])
def test_low_resolution_is_rejected(cell, profiles):
    th = THEMES[1]
    sc = R.render_scene(_pl(52), th, "black_bottom", cell, True, margins=(8,) * 4)
    r = recognize(sc.image, profiles[th.name])
    assert r.status in ("too_small", "no_board", "rejected", "uncertain")
    assert not _confident_wrong(r, sc)
    with pytest.raises(BoardNotAccepted):
        placement_field(r, "black_bottom")


def test_wrong_theme_is_rejected(profiles):
    a, b = THEMES
    sc = R.render_scene(_pl(53), b, "white_bottom", 72, True, highlights=("e2", "e4"))
    r = recognize(sc.image, profiles[a.name])
    assert r.status != "ok" and not _confident_wrong(r, sc)


# ---------------- không từ chối nhầm ảnh hợp lệ trong phạm vi (ngưỡng hình học không quá chặt)
def test_in_scope_images_still_accepted(profiles):
    """Ngưỡng không được chặt đến mức từ chối phần lớn ảnh hợp lệ (nén JPEG q60 đôi khi sinh 'mực lạ' -> từ chối: cho phép <=1/6)."""
    rng = random.Random(61)
    n_ok = 0
    for k in range(6):
        th = THEMES[k % 2]
        sc = R.render_scene(random_placement(rng), th, ("white_bottom", "black_bottom")[k % 2], rng.choice([56, 72, 96]), True, highlights=("d2", "d4"))
        sc = R.degrade(sc, scale=rng.choice([0.7, 1.0, 1.5, 2.0]), jpeg=rng.choice([None, 80, 60]))
        r = recognize(sc.image, profiles[th.name])
        assert not _confident_wrong(r, sc)
        if r.status == "ok":
            assert r.labels == sc.labels
            n_ok += 1
    assert n_ok >= 5


def test_thresholds_are_pinned():
    """Đổi ngưỡng phải có chủ ý: sửa test này cùng THRESHOLDS_VERSION và giải thích trong REPORT."""
    assert C.THRESHOLDS_VERSION == "m0-0.3"
    assert (C.GEOM_CENTROID_PX, C.GEOM_SCALE_TOL, C.EXTENT_Q, C.MAX_FLAGGED) == (2.0, 0.075, 0.03, 16)
    assert (C.GLYPH_INK_MIN, C.GLYPH_FOOTPRINT_PX, C.EXTRA_INK_MAX) == (0.12, 2, 0.012)
    assert (C.TAU_IOU, C.TAU_MARGIN, C.TAU_COLOR, C.BG_TOL) == (0.80, 0.06, 0.50, 26)
    assert not hasattr(C, "TINT_MAX_DIST")   # không còn chấp nhận nền lệch màu theo khoảng cách


# ---------------- split / holdout
def test_splits_are_distinct_and_seeded():
    s = bench.SPLITS
    assert len({v["seed"] for v in s.values()}) == len(s)   # dev, holdout1 (đã dùng), holdout2: seed đôi một khác nhau
    assert bench.CURRENT_HOLDOUT in s and bench.CURRENT_HOLDOUT != "holdout1"
    a, b = make_cases(s["dev"]["seed"], 2, "dev"), make_cases(s[bench.CURRENT_HOLDOUT]["seed"], 2, "dev")
    assert len(a) == len(b)
    assert any(not np.array_equal(np.asarray(x.image), np.asarray(y.image)) for x, y in zip(a, b))
    c, d = make_cases(s["dev"]["seed"], 2, "dev"), make_cases(s["dev"]["seed"], 2, "dev")
    assert all(np.array_equal(np.asarray(x.image), np.asarray(y.image)) for x, y in zip(c[:25], d[:25]))


def test_holdout_requires_freeze_and_runs_once(tmp_path):
    with pytest.raises(SystemExit, match="freeze"):
        bench.main(["--holdout", "--out", str(tmp_path)])
    (tmp_path / "LOCK.json").write_text(json.dumps(dict(logic_sha256="0" * 64)))
    with pytest.raises(SystemExit, match="đã đổi"):
        bench.main(["--holdout", "--out", str(tmp_path)])
    (tmp_path / "LOCK.json").write_text(json.dumps(dict(logic_sha256=bench.logic_hash())))
    (tmp_path / f"{bench.CURRENT_HOLDOUT}_result.json").write_text("{}")
    with pytest.raises(SystemExit, match="một lần"):
        bench.main(["--holdout", "--out", str(tmp_path)])
    with pytest.raises(SystemExit):   # không được freeze lại sau khi holdout đã chạy
        bench.main(["--freeze", "--out", str(tmp_path)])


def test_logic_hash_changes_with_logic():
    h = bench.logic_hash()
    assert len(h) == 64 and h == bench.logic_hash()


def test_summary_counts_accepted_despite_overlay():
    rec = dict(id="x", group="drag_random", theme="t", tags={}, expect="reject", status="ok", reason="", seconds=0.1,
               orientation="white_bottom", gt_orientation="white_bottom", cells=[("empty", "empty", "", False)] * 64)
    s = bench.summarize([rec])
    assert s["boards"].get("ACCEPTED_DESPITE_OVERLAY") == 1 and s["confident_wrong"] == 0
    assert bench.summarize([dict(rec, status="uncertain")])["boards"].get("ACCEPTED_DESPITE_OVERLAY", 0) == 0


def test_real_manifest_without_enough_images_is_blocked_not_faked(tmp_path):
    """Không đủ ảnh thật -> báo BLOCKED ON PO DATA, không tạo dữ liệu giả."""
    from m0spike.real import run_manifest
    th = THEMES[0]
    R.render_scene(R.START, th, "white_bottom", 80, True, margins=(20, 30, 20, 30)).image.save(tmp_path / "cal.png")
    R.render_scene(R.START, th, "white_bottom", 80, True, highlights=("g1", "f3"), margins=(20, 30, 20, 30)).image.save(tmp_path / "hl.png")
    R.render_scene(R.START, th, "white_bottom", 72, True).image.save(tmp_path / "x.png")
    man = {"images": [
        {"image": "cal.png", "role": "calibration", "theme": "t"},
        {"image": "hl.png", "role": "highlight_calibration", "theme": "t"},
        {"image": "x.png", "role": "eval", "theme": "t", "placement": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR", "orientation": "white_bottom", "group": "g"}]}
    (tmp_path / "manifest.json").write_text(json.dumps(man))
    out = tmp_path / "out"
    out.mkdir()
    run_manifest(tmp_path / "manifest.json", out)
    rep = (out / "real_report.md").read_text(encoding="utf-8")
    assert "BLOCKED ON PO DATA" in rep and "REAL" in rep and "SYNTHETIC" not in rep.split("BLOCKED")[1][:400]
