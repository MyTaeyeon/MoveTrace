import random
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from m0spike import render as R
from m0spike.bench import GATE_EXCLUDE, evaluate, evaluate_manual_box, md_confusion, report_md, summarize
from m0spike.dataset import make_cases, random_placement, cross_theme_cases
from m0spike.geometry import locate, map_to_square
from m0spike.profile import CalibrationError, Profile, calibrate
from m0spike.real import fen_to_placement
from m0spike.recognize import recognize

THEMES = list(R.THEMES.values())


@pytest.fixture(scope="module")
def profiles():
    return {t.name: calibrate(R.render_scene(R.START, t, "white_bottom", 80, True, margins=(20, 30, 20, 30)).image) for t in THEMES}


def _wrong(r, sc):
    return [(i, sc.labels[i], s["label"]) for i, s in enumerate(r.squares) if s["label"] not in ("uncertain", sc.labels[i])]


# ---------- hình học
def test_map_to_square_tables():
    for ori in ("white_bottom", "black_bottom"):
        sq = {map_to_square(r, c, ori) for r in range(8) for c in range(8)}
        assert len(sq) == 64
    assert map_to_square(0, 0, "white_bottom") == "a8" and map_to_square(7, 7, "white_bottom") == "h1"
    assert map_to_square(0, 0, "black_bottom") == "h1" and map_to_square(7, 7, "black_bottom") == "a8"
    assert map_to_square(7, 0, "white_bottom") == "a1" and map_to_square(7, 0, "black_bottom") == "h8"
    with pytest.raises(ValueError):
        map_to_square(0, 0, "unknown")
    # khớp bộ dựng độc lập
    for ori in ("white_bottom", "black_bottom"):
        assert all(map_to_square(r, c, ori) == R.square_at(r, c, ori) for r in range(8) for c in range(8))


def test_square_colors_do_not_identify_orientation():
    """Ô trái-dưới luôn tối ở cả hai hướng (lý do cần glyph/xác nhận người dùng)."""
    for ori in ("white_bottom", "black_bottom"):
        sq = R.square_at(7, 0, ori)
        f, rk = "abcdefgh".index(sq[0]), int(sq[1]) - 1
        assert (f + rk) % 2 == 0   # ô tối


@pytest.mark.parametrize("th", THEMES, ids=lambda t: t.name)
def test_locate_within_one_pixel(th):
    for cell, margins in ((48, (13, 7, 29, 31)), (80, (30, 40, 50, 60)), (100, (0, 0, 0, 0))):
        sc = R.render_scene(R.START, th, "white_bottom", cell, True, margins=margins)
        g, why = locate(np.asarray(sc.image), None)
        assert g is not None, why
        x0, y0, S = sc.box
        assert abs(g.x0 - x0) <= 1 and abs(g.y0 - y0) <= 1 and abs(g.size - S) <= 2


def test_locate_rejects_non_boards():
    rng = random.Random(1)
    noise = Image.fromarray(np.array([[rng.randint(0, 255) for _ in range(3)] for _ in range(600 * 800)], np.uint8).reshape(600, 800, 3))
    assert locate(np.asarray(noise), None)[0] is None
    for n in (6, 10):
        cases = [c for c in make_cases(5, 2, "t") if c.id.endswith(f"grid{n}")]
        assert cases and locate(np.asarray(cases[0].image), None)[0] is None


# ---------- hiệu chuẩn / profile
def test_calibration_rejects_wrong_inputs():
    th = THEMES[0]
    rng = random.Random(3)
    with pytest.raises(CalibrationError):
        calibrate(R.render_scene(random_placement(rng, 30), th, "white_bottom", 80).image)
    with pytest.raises(CalibrationError):   # thế ban đầu nhưng Đen ở dưới: không được hiệu chuẩn nhầm
        calibrate(R.render_scene(R.START, th, "black_bottom", 80).image)
    with pytest.raises(CalibrationError):
        calibrate(Image.new("RGB", (640, 640), (120, 120, 120)))


def test_profile_save_load_roundtrip(tmp_path, profiles):
    th = THEMES[1]
    p = profiles[th.name]
    p.save(str(tmp_path / "p.npz"))
    q = Profile.load(str(tmp_path / "p.npz"))
    sc = R.render_scene(random_placement(random.Random(4)), th, "black_bottom", 64)
    a, b = recognize(sc.image, p), recognize(sc.image, q)
    assert a.labels == b.labels and a.orientation == b.orientation


@pytest.mark.parametrize("cal_cell", [48, 120])
def test_profile_reuse_across_cell_sizes(cal_cell):
    th = THEMES[0]
    p = calibrate(R.render_scene(R.START, th, "white_bottom", cal_cell, True, margins=(20,) * 4).image)
    rng = random.Random(9)
    for k in range(4):
        sc = R.render_scene(random_placement(rng), th, ("white_bottom", "black_bottom")[k % 2], rng.choice([56, 80, 100]), True)
        r = recognize(sc.image, p)
        assert not _wrong(r, sc)
        assert len(r.uncertain) <= 3


# ---------- nhận diện
@pytest.mark.parametrize("th", THEMES, ids=lambda t: t.name)
@pytest.mark.parametrize("ori", ["white_bottom", "black_bottom"])
def test_roundtrip_exact(th, ori, profiles):
    rng = random.Random(f"{th.name}-{ori}")
    for _ in range(4):
        pl = random_placement(rng)
        sc = R.render_scene(pl, th, ori, rng.choice([56, 72, 96]), True, highlights=("e2", "e4"), rng=rng)
        r = recognize(sc.image, profiles[th.name])
        assert r.status == "ok" and r.labels == sc.labels, _wrong(r, sc)
        assert r.orientation == ori


def test_orientation_unknown_when_labels_off(profiles):
    for th in THEMES:
        for ori in ("white_bottom", "black_bottom"):
            sc = R.render_scene(random_placement(random.Random(2)), th, ori, 72, False)
            r = recognize(sc.image, profiles[th.name])
            assert r.status == "ok" and r.orientation == "unknown"


def test_special_positions(profiles):
    from m0spike.dataset import SPECIAL
    for name, pl in SPECIAL.items():
        if pl is None:
            continue
        for th in THEMES:
            sc = R.render_scene(pl, th, "white_bottom", 72, True)
            r = recognize(sc.image, profiles[th.name])
            assert r.status == "ok" and r.labels == sc.labels, name


def test_cross_theme_never_confidently_wrong(profiles):
    for c in cross_theme_cases(11, 8):
        other = [t for t in profiles if t != c.theme][0]
        r = recognize(c.image, profiles[other])
        assert r.status != "ok"
        assert not _wrong(r, c.scene)


def test_too_small_and_negative(profiles):
    th = THEMES[0]
    sc = R.render_scene(random_placement(random.Random(6)), th, "white_bottom", 16, True, margins=(10,) * 4)
    assert recognize(sc.image, profiles[th.name]).status in ("too_small", "no_board")
    r = recognize(Image.new("RGB", (800, 600), (30, 30, 30)), profiles[th.name])
    assert r.status == "no_board"


def test_occluders_are_rejected_not_guessed(profiles):
    th = THEMES[0]
    rng = random.Random(8)
    for kind in ("rect", "arrow", "drag"):
        pl = random_placement(rng, 40) or {"e1": "wK", "e8": "bK"}
        if kind == "drag":
            sq = next(iter(pl))
            sc = R.render_scene(pl, th, "white_bottom", 72, True, drag=(pl[sq], 3.3, 4.2), drop_square=sq)
        else:
            sc = R.render_scene(pl, th, "white_bottom", 72, True)
            x0, y0, S = sc.box
            if kind == "rect":
                R.occlude_rect(sc, (x0 + 100, y0 + 100, x0 + 190, y0 + 170), (40, 40, 40))
            else:
                R.draw_arrow(sc, 52, 20)
        r = recognize(sc.image, profiles[th.name], box=sc.box)
        assert r.status == "uncertain"
        assert not [w for w in _wrong(r, sc)]
        assert not [i for i in sc.occluded if r.squares[i]["label"] != "uncertain"]


@pytest.mark.xfail(strict=True, reason="GIỚI HẠN ĐÃ BIẾT: popup đục có màu trùng màu ô che 2 ô bị đọc thành 'empty' tự tin")
def test_known_limitation_near_color_popup(profiles):
    th = THEMES[0]
    pl = {"e1": "wK", "e8": "bK", "d4": "wQ", "e4": "bN"}
    sc = R.render_scene(pl, th, "white_bottom", 72, True)
    x0, y0, S = sc.box
    cs = S / 8
    R.occlude_rect(sc, (x0 + 3 * cs, y0 + 4 * cs, x0 + 5 * cs, y0 + 5 * cs), color=th.light)   # che d4,e4
    r = recognize(sc.image, profiles[th.name])
    assert not _wrong(r, sc)


# ---------- harness
def test_bench_gate_small_set(profiles):
    cases = make_cases(31, 4, "t")
    recs = evaluate(cases, profiles)
    recs += evaluate_manual_box(cases, recs, profiles)
    gate = [r for r in recs if r["group"] not in GATE_EXCLUDE]
    s = summarize(gate)
    assert s["confident_wrong"] == 0
    assert s["boards"].get("ok_WRONG", 0) == 0 and s["boards"].get("neg_FALSE_ACCEPT", 0) == 0
    md = report_md("t", "SYNTHETIC", recs)
    assert "Confusion matrix" in md and "SYNTHETIC" in md and "wK" in md_confusion(s["confusion"])


def test_dataset_is_deterministic():
    a, b = make_cases(7, 2, "x"), make_cases(7, 2, "x")
    assert [c.id for c in a] == [c.id for c in b]
    assert all(np.array_equal(np.asarray(x.image), np.asarray(y.image)) for x, y in zip(a[:20], b[:20]))


def test_fen_to_placement():
    pl = fen_to_placement("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR")
    assert pl == R.START


# ---------- cô lập khỏi codebase
def test_spike_is_isolated():
    root = Path(__file__).resolve().parents[3]
    src = "\n".join(p.read_text(encoding="utf-8") for p in (Path(__file__).resolve().parents[1] / "m0spike").glob("*.py"))
    assert "import movetrace" not in src and "from movetrace" not in src
    if (root / ".git").exists():
        out = subprocess.run(["git", "status", "--porcelain", "--", "movetrace", "tests", "pyproject.toml", "README.md"],
                             cwd=root, capture_output=True, text=True).stdout
        assert out.strip() == "", out
