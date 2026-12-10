"""Test UI trong Chromium thật (Playwright cho Node). Bỏ qua nếu thiếu node/playwright/chromium/Pillow."""
import io
import json
import os
import shutil
import subprocess
import threading
from pathlib import Path

import pytest

pytest.importorskip("PIL")
from PIL import Image  # noqa: E402

from movetrace.ui.server import UIServer  # noqa: E402

RUN_JS = Path(__file__).parent / "ui_browser" / "run.js"


def _node_env():
    node = shutil.which("node")
    if not node:
        return None
    for root in (os.environ.get("MOVETRACE_NODE_MODULES"), "/opt/node-tools/node_modules"):
        if root and (Path(root) / "playwright").is_dir():
            return node, root
    return None


@pytest.mark.skipif(_node_env() is None, reason="cần node + playwright (MOVETRACE_NODE_MODULES)")
def test_browser_flows(tmp_path):
    node, modules = _node_env()
    fx = tmp_path / "fx"
    fx.mkdir()
    Image.new("RGB", (400, 100), (30, 120, 200)).save(fx / "a.png")
    Image.new("RGB", (100, 400), (200, 120, 30)).save(fx / "b.jpg", "JPEG")
    Image.new("RGB", (100, 400), (10, 10, 10)).save(fx / "tall.png")
    (fx / "notimage.txt").write_text("không phải ảnh")
    good = io.BytesIO()
    Image.new("RGB", (300, 300), (1, 2, 3)).save(good, "PNG")
    (fx / "corrupt.png").write_bytes(good.getvalue()[:100])
    (fx / "huge.png").write_bytes(b"\x89PNG\r\n\x1a\n" + os.urandom(11 * 1024 * 1024))

    srv = UIServer(0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}/"
        env = {**os.environ, "NODE_PATH": modules}
        p = subprocess.run([node, str(RUN_JS), url, str(fx)], capture_output=True, text=True, env=env, timeout=180)
    finally:
        srv.shutdown()
        srv.server_close()
    assert p.returncode == 0, p.stdout + p.stderr
    assert "FAIL" not in p.stdout


# ---------------------------------------------------------------- Screenshot → FEN trong Chromium thật
def _build_fen_fixtures(fx: Path) -> dict:
    """Ảnh TỔNG HỢP (bộ dựng của spike M0) + giá trị kỳ vọng tính độc lập bằng python-chess."""
    import random

    import chess

    from .m0_helpers import cells_from_placement, expected_fen, require_m0

    render, dataset = require_m0()
    G, B = render.THEME_GREEN, render.THEME_BROWN
    HL = dict(margins=(20, 30, 20, 30))
    save = lambda name, img: img.save(fx / name)   # noqa: E731

    def usable(pl, side="w"):
        b = chess.Board(expected_fen(pl, side))
        return b.status() == chess.STATUS_VALID and any(b.legal_moves)

    def pick(seed0, **cond):
        for s in range(seed0, seed0 + 400):
            pl = dataset.random_placement(random.Random(s), 40)
            if pl.get("e1") == "wK" or pl.get("e8") == "bK" or "bK" not in pl.values() or "wK" not in pl.values():
                continue
            if not (usable(pl, "w") and usable(pl, "b")):
                continue
            if cond.get("need_no_ep") and chess.Board(expected_fen(pl, "b", "-", "e3")).status() == chess.STATUS_VALID:
                continue
            return pl
        raise AssertionError("không chọn được thế mẫu")

    save("start.png", render.render_scene(render.START, G, "white_bottom", 80, True, **HL).image)
    save("start_hl.png", render.render_scene(render.START, G, "white_bottom", 80, True, highlights=("e2", "e3"), **HL).image)
    save("not_start.png", render.render_scene(pick(1), G, "white_bottom", 80, True, **HL).image)
    sq_of = lambda i: chess.square_name(chess.square(i % 8, 7 - i // 8))  # noqa: E731  (white_bottom)

    # --- A: thế giữa ván, mặc định KQkq không hợp lệ
    pa = pick(100, need_no_ep=True)
    ca = cells_from_placement(pa, "white_bottom")
    save("board_a.png", render.render_scene(pa, G, "white_bottom", 72, True, rng=random.Random(1)).image)
    piece_idx = next(i for i, ch in enumerate(ca) if ch == "p")
    empty_idx = next(i for i, ch in enumerate(ca) if ch == "." and 8 <= i < 56)
    bk_idx = ca.index("k")
    pl_n = {**pa, sq_of(piece_idx): "bN"}
    pl_e = {k: v for k, v in pa.items() if k != sq_of(piece_idx)}
    pl_q = {**pl_e, sq_of(empty_idx): "wQ"}
    # các FEN kỳ vọng phải hợp lệ để nút Tạo FEN bật; nếu không, chọn thế khác (an toàn: assert)
    for pl in (pa, pl_n, pl_e, pl_q):
        assert usable(pl, "w") and usable(pl, "b"), "thế mẫu A không hợp lệ cho cả hai bên"
    a = dict(cells=ca, fen=expected_fen(pa), piece_idx=piece_idx, empty_idx=empty_idx, bk_idx=bk_idx,
             fen_piece_to_n=expected_fen(pl_n), fen_piece_to_empty=expected_fen(pl_e), fen_empty_to_Q=expected_fen(pl_q),
             edited_sq_names=", ".join(sq_of(i) for i in sorted((piece_idx, empty_idx))),
             fen_meta=expected_fen(pa, "b", "-", "-", 12, 37))

    # --- ô uncertain: vật che đục giữa ô (3,4)
    po = pick(300)
    sc = render.render_scene(po, G, "white_bottom", 72, True, rng=random.Random(2))
    x0, y0, S = sc.box
    cs = S / 8
    render.occlude_rect(sc, (x0 + 4 * cs + 8, y0 + 3 * cs + 8, x0 + 5 * cs - 8, y0 + 4 * cs - 8), color=(200, 40, 40))
    save("board_occl.png", sc.image)
    occl = dict(cell=3 * 8 + 4, truth=list(cells_from_placement(po, "white_bottom")), fen=expected_fen(po))

    # --- không có nhãn tọa độ => hướng không xác định (ảnh thật là Đen ở dưới)
    pn = pick(500)
    save("board_nolabels.png", render.render_scene(pn, G, "black_bottom", 72, False, rng=random.Random(3)).image)
    nolabels = dict(fen_black_bottom=expected_fen(pn))

    save("board_start.png", render.render_scene(render.START, G, "white_bottom", 72, True).image)
    start = dict(fen=chess.STARTING_FEN)

    # --- en passant
    ep_pl = {"e1": "wK", "e8": "bK", "e4": "wP", "d4": "bP"}
    save("board_ep.png", render.render_scene(ep_pl, G, "white_bottom", 72, True).image)
    ep = dict(pawn_idx=4 * 8 + 3, fen_kept=expected_fen(ep_pl, "b", "-", "e3"),
              fen_norm=expected_fen({k: v for k, v in ep_pl.items() if k != "d4"}, "b", "-", "-"))

    # --- ảnh không được chấp nhận: popup, theme sai, quân kéo, mũi tên, trơn, nhỏ
    pp = pick(700)
    sc = render.render_scene(pp, G, "white_bottom", 72, True, rng=random.Random(4))
    x0, y0, S = sc.box
    render.occlude_rect(sc, (x0 + S * .1, y0 + S * .25, x0 + S * .9, y0 + S * .7), color=(250, 250, 250))
    save("board_popup.png", sc.image)
    save("board_brown.png", render.render_scene(pp, B, "white_bottom", 72, True).image)
    sq = sorted(pp)[3]
    save("board_drag.png", render.render_scene(pp, G, "white_bottom", 72, True, drag=(pp[sq], 3.2, 4.3), drop_square=sq, rng=random.Random(5)).image)
    sc = render.render_scene(pp, G, "white_bottom", 72, True, rng=random.Random(6))
    render.draw_arrow(sc, 10, 45)
    save("board_arrow.png", sc.image)
    from PIL import Image
    Image.new("RGB", (600, 600), (10, 10, 10)).save(fx / "solid.png")
    Image.new("RGB", (50, 50), (10, 10, 10)).save(fx / "tiny.png")

    ph = pick(900)
    save("board_hl.png", render.render_scene(ph, G, "white_bottom", 72, True, highlights=("e4", "e5"), rng=random.Random(7)).image)
    hl = dict(cells=cells_from_placement(ph, "white_bottom"))
    manifest = dict(a=a, occl=occl, nolabels=nolabels, start=start, ep=ep, hl=hl)
    (fx / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return manifest


@pytest.mark.skipif(_node_env() is None, reason="cần node + playwright (MOVETRACE_NODE_MODULES)")
def test_screenshot_to_fen_browser_flows(tmp_path):
    pytest.importorskip("numpy")
    fx = tmp_path / "fx"
    fx.mkdir()
    _build_fen_fixtures(fx)
    node, modules = _node_env()
    srv = UIServer(0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}/"
        env = {**os.environ, "NODE_PATH": modules}
        p = subprocess.run([node, str(RUN_JS.parent / "run_fen.js"), url, str(fx)], capture_output=True, text=True, env=env, timeout=480)
    finally:
        srv.shutdown()
        srv.server_close()
    assert p.returncode == 0, p.stdout + p.stderr
    assert "FAIL" not in p.stdout
    assert p.stdout.count("ok   ") >= 90
