"""Test API Screenshot → FEN (nhận diện M0 + dựng FEN) bằng ảnh TỔNG HỢP. M0 vẫn experimental: các test này KHÔNG chứng minh
độ chính xác trên ảnh chess.com thật."""
import http.client
import json
import random
import threading

import chess
import pytest

pytest.importorskip("PIL")
pytest.importorskip("numpy")

from movetrace.ui.server import UIServer  # noqa: E402

from .m0_helpers import cells_from_placement, expected_fen, png, random_pl, require_m0  # noqa: E402

render, dataset = require_m0()
HL_BOARD = dict(margins=(20, 30, 20, 30))


@pytest.fixture()
def srv():
    s = UIServer(0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s
    s.shutdown()
    s.server_close()


def call(srv, method, path, body=None, ctype=None, **headers):
    port = srv.server_address[1]
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    h = {"Host": f"127.0.0.1:{port}", **headers}
    if ctype:
        h["Content-Type"] = ctype
    c.request(method, path, body=body, headers=h)
    r = c.getresponse()
    raw = r.read()
    c.close()
    return r.status, json.loads(raw)


def calibrate(srv, theme, highlights=False, ori="white_bottom"):
    st, d = call(srv, "POST", "/api/profile", png(render.render_scene(render.START, theme, ori, 80, True, **HL_BOARD).image),
                 "image/png", **{"X-MoveTrace-Kind": "start"})
    assert st == 200 and d["profile"]["calibrated"], d
    if highlights:
        hl = render.render_scene(render.START, theme, "white_bottom", 80, True, highlights=("e2", "e3"), **HL_BOARD).image
        st, d = call(srv, "POST", "/api/profile", png(hl), "image/png", **{"X-MoveTrace-Kind": "highlight"})
        assert st == 200 and d["profile"]["highlights_calibrated"], d
    return d["profile"]


def recognize(srv, img):
    st, d = call(srv, "POST", "/api/recognize", png(img), "image/png")
    assert st == 200, d
    return d["recognition"]


def fen_req(rec, **kw):
    body = dict(cells=rec["cells"], orientation=rec["orientation"], side="w", castling="-", en_passant="-", halfmove="0", fullmove="1")
    body.update(kw)
    return body


def gen(srv, body, path="/api/fen"):
    st, d = call(srv, "POST", path, json.dumps(body).encode(), "application/json")
    assert st == 200, d
    return d["result"]


# ------------------------------------------------------------------ hiệu chuẩn / lỗi
def test_recognize_requires_calibration(srv):
    img = render.render_scene(render.START, render.THEME_GREEN, "white_bottom", 72, True).image
    st, d = call(srv, "POST", "/api/recognize", png(img), "image/png")
    assert st == 409 and d["error"]["code"] == "not_calibrated"
    assert call(srv, "GET", "/api/profile")[1]["profile"]["calibrated"] is False


def test_profile_endpoints_and_errors(srv):
    th = render.THEME_GREEN
    # highlight trước khi có hồ sơ gốc
    hl = render.render_scene(render.START, th, "white_bottom", 80, True, highlights=("e2", "e3"), **HL_BOARD).image
    st, d = call(srv, "POST", "/api/profile", png(hl), "image/png", **{"X-MoveTrace-Kind": "highlight"})
    assert st == 422 and d["error"]["code"] == "calibration_failed"
    # kind sai
    st, d = call(srv, "POST", "/api/profile", png(hl), "image/png", **{"X-MoveTrace-Kind": "x"})
    assert st == 400 and d["error"]["code"] == "bad_kind"
    # ảnh không phải thế cờ ban đầu
    mid = render.render_scene(random_pl(1), th, "white_bottom", 80, True, **HL_BOARD).image
    st, d = call(srv, "POST", "/api/profile", png(mid), "image/png", **{"X-MoveTrace-Kind": "start"})
    assert st == 422 and d["error"]["code"] == "calibration_failed" and d["error"]["message"].startswith("Hiệu chuẩn thất bại")
    assert call(srv, "GET", "/api/profile")[1]["profile"]["calibrated"] is False
    # ảnh rác
    st, d = call(srv, "POST", "/api/profile", b"not an image", "image/png", **{"X-MoveTrace-Kind": "start"})
    assert st == 415
    p = calibrate(srv, th, highlights=True)
    assert p["labels_found"] and p["highlights_calibrated"]
    st, d = call(srv, "POST", "/api/profile/reset", b"")
    assert st == 200 and d["profile"]["calibrated"] is False


def test_unsupported_and_empty_images(srv):
    calibrate(srv, render.THEME_GREEN)
    assert call(srv, "POST", "/api/recognize", b"hello", "image/png")[0] == 415
    assert call(srv, "POST", "/api/recognize", b"<svg/>", "image/png")[1]["error"]["code"] == "not_an_image"
    from PIL import Image
    solid = Image.new("RGB", (600, 600), (10, 10, 10))
    r = recognize(srv, solid)
    assert r["status"] == "no_board" and r["cells"] is None and r["board_found"] is False
    r = recognize(srv, Image.new("RGB", (50, 50), (10, 10, 10)))
    assert r["status"] == "too_small" and r["cells"] is None


# ------------------------------------------------------------------ nhận diện thành công + FEN so với python-chess
@pytest.mark.parametrize("theme", [render.THEME_GREEN, render.THEME_BROWN], ids=lambda t: t.name)
@pytest.mark.parametrize("ori", ["white_bottom", "black_bottom"])
def test_recognition_success_and_fen_matches_python_chess(srv, theme, ori):
    calibrate(srv, theme)
    for seed in (2, 3, 4):
        pl = random_pl(seed, 30 + seed)
        sc = render.render_scene(pl, theme, ori, 72, True, rng=random.Random(seed))
        r = recognize(srv, sc.image)
        assert r["status"] == "ok" and r["orientation"] == ori and r["uncertain_count"] == 0
        assert r["algorithm"]["experimental"] is True and r["algorithm"]["validated_on"] == "synthetic_only"
        assert r["cells"] == cells_from_placement(pl, ori)
        res = gen(srv, fen_req(r))
        assert res["ok"], res["problems"]
        assert res["fen"] == expected_fen(pl)
        assert chess.Board(res["fen"]).board_fen() == expected_fen(pl).split()[0]


def test_check_endpoint_never_returns_fen(srv):
    calibrate(srv, render.THEME_GREEN)
    r = recognize(srv, render.render_scene(random_pl(2), render.THEME_GREEN, "white_bottom", 72, True).image)
    res = gen(srv, fen_req(r), "/api/check")
    assert res["ok"] and res["fen"] is None


# ------------------------------------------------------------------ ô uncertain
def test_uncertain_cells_are_marked_not_empty_and_block_fen(srv):
    th = render.THEME_GREEN
    calibrate(srv, th)
    pl = random_pl(7, 40)
    sc = render.render_scene(pl, th, "white_bottom", 72, True, rng=random.Random(7))
    x0, y0, S = sc.box
    cs = S / 8
    # một vật che đục nhỏ, màu khác ô, phủ đúng giữa ô (3,4)
    render.occlude_rect(sc, (x0 + 4 * cs + 8, y0 + 3 * cs + 8, x0 + 5 * cs - 8, y0 + 4 * cs - 8), color=(200, 40, 40))
    r = recognize(srv, sc.image)
    assert r["status"] == "uncertain" and r["uncertain_count"] >= 1
    idx = 3 * 8 + 4
    assert r["cells"][idx] == "?" and str(idx) in r["uncertain"]
    assert r["cells"].count("?") == r["uncertain_count"]
    res = gen(srv, fen_req(r))
    assert not res["ok"] and res["fen"] is None and "uncertain_cells" in [p["code"] for p in res["problems"]]
    # người dùng sửa ô uncertain -> FEN phản ánh thay đổi
    true_cell = cells_from_placement(pl, "white_bottom")[idx]
    fixed = list(r["cells"])
    for i, ch in enumerate(fixed):
        if ch == "?":
            fixed[i] = cells_from_placement(pl, "white_bottom")[i]
    res = gen(srv, fen_req(r, cells="".join(fixed), edited=[i for i, ch in enumerate(r["cells"]) if ch == "?"]))
    assert res["ok"] and res["fen"] == expected_fen(pl) and true_cell == fixed[idx]
    assert res["edited_squares"]


def test_without_highlight_calibration_highlights_are_uncertain_with_it_they_are_read(srv):
    th = render.THEME_GREEN
    pl = random_pl(9, 40)
    sc = render.render_scene(pl, th, "white_bottom", 72, True, highlights=("e4", "e5"), rng=random.Random(9))
    calibrate(srv, th)
    r = recognize(srv, sc.image)
    assert r["status"] == "uncertain" and r["uncertain_count"] >= 1   # fail-closed
    calibrate(srv, th, highlights=True)
    r = recognize(srv, sc.image)
    assert r["status"] == "ok" and r["cells"] == cells_from_placement(pl, "white_bottom")


# ------------------------------------------------------------------ hướng bàn cờ không xác định
def test_orientation_unknown_requires_user_choice(srv):
    th = render.THEME_BROWN
    calibrate(srv, th)
    pl = random_pl(12, 35)
    for ori in ("white_bottom", "black_bottom"):
        sc = render.render_scene(pl, th, ori, 72, False, rng=random.Random(12))   # không có nhãn tọa độ
        r = recognize(srv, sc.image)
        assert r["status"] == "ok" and r["orientation"] == "unknown" and r["board_found"]
        res = gen(srv, fen_req(r))
        assert not res["ok"] and "orientation_unknown" in [p["code"] for p in res["problems"]]
        # người dùng chọn đúng hướng -> FEN đúng; chọn ngược lại -> FEN khác (không đoán hộ)
        good = gen(srv, fen_req(r, orientation=ori))
        assert good["ok"] and good["fen"] == expected_fen(pl)
        other = "black_bottom" if ori == "white_bottom" else "white_bottom"
        flipped = gen(srv, fen_req(r, orientation=other))
        assert flipped["fen"] != good["fen"]


# ------------------------------------------------------------------ quân kéo, popup/vật che, mũi tên, theme sai
def _status_gate(srv, scene):
    """Ảnh phải KHÔNG đi tắt tới FEN: hoặc không có bàn cờ, hoặc có ô '?', và FEN bị chặn nếu chưa sửa."""
    r = recognize(srv, scene.image)
    assert r["status"] != "ok", r
    if r["board_found"]:
        assert "?" in r["cells"]
        res = gen(srv, fen_req(r))
        assert not res["ok"] and res["fen"] is None
    else:
        assert r["cells"] is None
    return r


def test_dragged_piece_popup_arrow_are_not_accepted_as_ok(srv):
    th = render.THEME_GREEN
    calibrate(srv, th)
    rng = random.Random(21)
    pl = random_pl(21, 40)
    sq = sorted(pl)[3]
    # quân đang kéo (ô nguồn trống), ô giữa
    sc = render.render_scene(pl, th, "white_bottom", 72, True, drag=(pl[sq], 3.2, 4.3), drop_square=sq, rng=rng)
    _status_gate(srv, sc)
    # quân kéo mờ
    sc = render.render_scene(pl, th, "black_bottom", 72, True, drag=(pl[sq], 5.3, 2.2), drop_square=sq, rng=rng, drag_alpha=170)
    _status_gate(srv, sc)
    # popup đục lớn che nhiều ô
    sc = render.render_scene(pl, th, "white_bottom", 72, True, rng=rng)
    x0, y0, S = sc.box
    render.occlude_rect(sc, (x0 + S * .1, y0 + S * .25, x0 + S * .9, y0 + S * .7), color=(250, 250, 250))
    _status_gate(srv, sc)
    # mũi tên bán trong suốt
    sc = render.render_scene(pl, th, "white_bottom", 72, True, rng=rng)
    render.draw_arrow(sc, 10, 45)
    _status_gate(srv, sc)


def test_synthetic_hardening_groups_have_no_confident_wrong_cell(srv):
    """Mẫu từ bộ ca của spike (nhóm kỳ vọng 'reject': quân kéo, popup, mũi tên, che). Tiêu chí của spike là 0 ô
    'sai-mà-tự-tin': mọi ô không phải '?' phải đúng nhãn chuẩn của bộ dựng. (Một ca drag_over_piece_big có thể vẫn đạt
    status=ok khi quân kéo cùng loại quân ở ô đó: đọc đúng nên không phải lỗi.) Chỉ ảnh tổng hợp."""
    th_by = {t.name: t for t in (render.THEME_GREEN, render.THEME_BROWN)}
    cases = [c for c in dataset.make_cases(4242, 1, "test") if c.group.startswith(("drag_", "popup_", "occlusion_", "arrow"))
             and not c.group.startswith("limit_") and c.expect == "reject"]
    assert len(cases) > 40
    by_theme = {}
    for c in cases:
        by_theme.setdefault(c.theme, []).append(c)
    checked = ok_count = 0
    for name, group in by_theme.items():
        calibrate(srv, th_by[name], highlights=True)
        for c in group[::3]:
            r = recognize(srv, c.image)
            checked += 1
            ok_count += r["status"] == "ok"
            if r["board_found"]:
                gt = ["." if l == "empty" else (l[1] if l[0] == "w" else l[1].lower()) for l in c.scene.labels]
                wrong = [i for i, (a, b) in enumerate(zip(r["cells"], gt)) if a != "?" and a != b]
                assert not wrong, (c.id, wrong)
                if r["status"] == "ok":
                    assert r["cells"] == "".join(gt), c.id
    assert checked >= 40 and ok_count <= 2   # gần như mọi ca bị chặn ở bước nhận diện


def test_theme_mismatch_is_not_accepted(srv):
    calibrate(srv, render.THEME_GREEN)
    img = render.render_scene(random_pl(5), render.THEME_BROWN, "white_bottom", 72, True).image
    r = recognize(srv, img)
    assert r["status"] != "ok"
    if r["board_found"]:
        assert "?" in r["cells"]
    else:
        assert r["cells"] is None


# ------------------------------------------------------------------ sửa tay -> FEN
def test_manual_corrections_are_reflected_in_fen(srv):
    th = render.THEME_GREEN
    calibrate(srv, th)
    pl = random_pl(30, 40)
    r = recognize(srv, render.render_scene(pl, th, "white_bottom", 72, True).image)
    base = gen(srv, fen_req(r))["fen"]
    assert base == expected_fen(pl)
    cells = list(r["cells"])
    i_piece = next(i for i, ch in enumerate(cells) if ch == "p")       # một tốt đen
    i_empty = next(i for i, ch in enumerate(cells) if ch == "." and 8 <= i < 56)
    sq = lambda i: chess.square_name(chess.square(i % 8, 7 - i // 8))
    # quân -> quân khác
    c2 = cells.copy(); c2[i_piece] = "n"
    pl2 = {**pl, sq(i_piece): "bN"}
    assert gen(srv, fen_req(r, cells="".join(c2)))["fen"] == expected_fen(pl2)
    # quân -> trống
    c3 = cells.copy(); c3[i_piece] = "."
    pl3 = {k: v for k, v in pl.items() if k != sq(i_piece)}
    assert gen(srv, fen_req(r, cells="".join(c3)))["fen"] == expected_fen(pl3)
    # trống -> quân
    c4 = cells.copy(); c4[i_empty] = "Q"
    res = gen(srv, fen_req(r, cells="".join(c4), edited=[i_empty]))
    assert res["fen"] == expected_fen({**pl, sq(i_empty): "wQ"}) and res["edited_squares"] == [sq(i_empty)]


def test_invalid_manual_edit_gives_specific_error_and_no_fen(srv):
    th = render.THEME_GREEN
    calibrate(srv, th)
    r = recognize(srv, render.render_scene(random_pl(30, 40), th, "white_bottom", 72, True).image)
    cells = list(r["cells"])
    cells[cells.index("k")] = "."          # xóa vua đen
    res = gen(srv, fen_req(r, cells="".join(cells)))
    assert not res["ok"] and res["fen"] is None
    assert any("thiếu vua đen" in p["message"] for p in res["problems"])


# ------------------------------------------------------------------ giao thức /api/fen, /api/check
def test_fen_endpoint_protocol_checks(srv):
    port = srv.server_address[1]
    body = json.dumps(fen_req({"cells": "." * 64, "orientation": None})).encode()
    assert call(srv, "POST", "/api/fen", body, "text/plain")[0] == 415
    assert call(srv, "POST", "/api/fen", b"{not json", "application/json")[1]["error"]["code"] == "bad_json"
    assert call(srv, "POST", "/api/fen", b"x" * (70 * 1024), "application/json")[0] == 413
    assert call(srv, "POST", "/api/fen", body, "application/json", Origin="http://evil.example")[0] == 403
    assert call(srv, "POST", "/api/fen", body, "application/json", Origin=f"http://127.0.0.1:{port}")[0] == 200
    st, d = call(srv, "POST", "/api/fen", b"[1,2]", "application/json")
    assert st == 200 and d["result"]["ok"] is False and d["result"]["problems"][0]["code"] == "bad_request"
    # Host lạ (DNS rebinding)
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request("POST", "/api/fen", body=body, headers={"Host": "evil.example", "Content-Type": "application/json"})
    assert c.getresponse().status == 403
    c.close()


def test_image_endpoint_unchanged_and_does_not_recognize(srv):
    img = render.render_scene(random_pl(1), render.THEME_GREEN, "white_bottom", 72, True).image
    st, d = call(srv, "POST", "/api/image", png(img), "image/png")
    assert st == 200 and d["recognition"]["status"] == "not_run"
