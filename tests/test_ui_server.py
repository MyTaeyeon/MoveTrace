"""Test API của movetrace-ui (http.client, cổng ngẫu nhiên). Cần Pillow (extra [vision])."""
import http.client
import io
import json
import os
import threading

import pytest

pytest.importorskip("PIL")
from PIL import Image  # noqa: E402

from movetrace.ui.image_input import MAX_BYTES, MAX_PIXELS  # noqa: E402
from movetrace.ui.server import UIServer  # noqa: E402


@pytest.fixture(scope="module")
def srv():
    s = UIServer(0)
    t = threading.Thread(target=s.serve_forever, daemon=True)
    t.start()
    yield s
    s.shutdown()
    s.server_close()


def img_bytes(fmt="PNG", size=(64, 48), color=(200, 30, 30)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, fmt)
    return buf.getvalue()


def req(srv, method, path, body=None, headers=None, host=None):
    port = srv.server_address[1]
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    h = {"Host": host or f"127.0.0.1:{port}"}
    h.update(headers or {})
    c.request(method, path, body=body, headers=h)
    r = c.getresponse()
    raw = r.read()
    c.close()
    try:
        return r.status, json.loads(raw), r
    except ValueError:
        return r.status, raw, r


def post(srv, data, ctype="image/png", **extra):
    return req(srv, "POST", "/api/image", data, {"Content-Type": ctype, **extra})


def test_binds_loopback_only(srv):
    assert srv.server_address[0] == "127.0.0.1"


def test_index_and_static_served_with_security_headers(srv):
    st, body, r = req(srv, "GET", "/")
    assert st == 200 and b"MoveTrace" in body
    assert "Content-Security-Policy" in r.headers and r.headers["X-Content-Type-Options"] == "nosniff"
    for p in ("/app.js", "/app.css"):
        assert req(srv, "GET", p)[0] == 200
    assert req(srv, "GET", "/nope")[0] == 404
    assert req(srv, "GET", "/../pyproject.toml")[0] == 404


def test_config(srv):
    st, d, _ = req(srv, "GET", "/api/config")
    assert st == 200 and d["max_bytes"] == MAX_BYTES


@pytest.mark.parametrize("fmt,ctype", [("PNG", "image/png"), ("JPEG", "image/jpeg"), ("WEBP", "image/webp"),
                                       ("BMP", "image/bmp"), ("GIF", "image/gif")])
def test_valid_formats(srv, fmt, ctype):
    st, d, _ = post(srv, img_bytes(fmt, (80, 30)), ctype, **{"X-MoveTrace-Source": "drop",
                                                             "X-MoveTrace-Filename": "b%C3%A0n%20c%E1%BB%9D.png"})
    assert st == 200 and d["ok"]
    assert d["image"]["format"] == fmt and (d["image"]["width"], d["image"]["height"]) == (80, 30)
    assert d["image"]["source"] == "drop" and d["image"]["name"] == "bàn cờ.png"
    assert d["recognition"]["status"] == "not_run"  # không tuyên bố nhận diện


def test_filename_is_sanitized(srv):
    st, d, _ = post(srv, img_bytes(), **{"X-MoveTrace-Filename": "..%2F..%2Fetc%2Fpasswd"})
    assert d["image"]["name"] == "passwd"
    st, d, _ = post(srv, img_bytes(), **{"X-MoveTrace-Source": "evil"})
    assert d["image"]["source"] == "file"


def test_paste_many_times_is_stateless(srv):
    for i in range(5):
        st, d, _ = post(srv, img_bytes(size=(10 + i, 10)), **{"X-MoveTrace-Source": "clipboard"})
        assert st == 200 and d["image"]["width"] == 10 + i


def test_content_type_lies_are_ignored(srv):
    st, d, _ = post(srv, img_bytes("JPEG"), "image/png")  # nội dung thật quyết định
    assert st == 200 and d["image"]["format"] == "JPEG"


@pytest.mark.parametrize("data,code", [(b"hello, not an image", "not_an_image"), (b"<svg xmlns='http://www.w3.org/2000/svg'/>", "not_an_image"),
                                       (b"", "empty")])
def test_not_images(srv, data, code):
    st, d, _ = post(srv, data)
    assert st in (400, 415) and d["error"]["code"] == code


def test_truncated_image_is_decode_error(srv):
    good = img_bytes("PNG", (200, 200))
    st, d, _ = post(srv, good[: len(good) // 2])
    assert st == 422 and d["error"]["code"] == "decode_failed"


def test_too_large_rejected_before_reading(srv):
    port = srv.server_address[1]
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.putrequest("POST", "/api/image", skip_host=True)
    c.putheader("Host", f"127.0.0.1:{port}")
    c.putheader("Content-Type", "image/png")
    c.putheader("Content-Length", str(MAX_BYTES + 1))
    c.endheaders()  # không gửi body
    r = c.getresponse()
    assert r.status == 413 and json.loads(r.read())["error"]["code"] == "too_large"
    c.close()


def test_too_many_pixels(srv):
    big = io.BytesIO()
    Image.new("1", (6000, 6000)).save(big, "PNG")  # 36M px, nén nhỏ
    assert len(big.getvalue()) < MAX_BYTES and 6000 * 6000 > MAX_PIXELS
    st, d, _ = post(srv, big.getvalue())
    assert st == 413 and d["error"]["code"] == "too_many_pixels"


def test_requires_image_content_type_and_length(srv):
    assert post(srv, img_bytes(), "text/plain")[0] == 415
    assert post(srv, img_bytes(), "application/json")[0] == 415


def test_rejects_foreign_host_dns_rebinding(srv):
    assert req(srv, "GET", "/", host="evil.example:80")[0] == 403
    st, _, _ = req(srv, "POST", "/api/image", img_bytes(), {"Content-Type": "image/png"}, host="evil.example")
    assert st == 403


def test_rejects_foreign_origin_csrf(srv):
    port = srv.server_address[1]
    for origin in ("http://evil.example", "null", f"http://127.0.0.1:{port + 1}"):
        st, _, _ = post(srv, img_bytes(), Origin=origin)
        assert st == 403
    assert post(srv, img_bytes(), Origin=f"http://127.0.0.1:{port}")[0] == 200
    assert post(srv, img_bytes(), **{"Sec-Fetch-Site": "cross-site"})[0] == 403


def test_no_cors_headers(srv):
    _, _, r = post(srv, img_bytes())
    assert r.headers.get("Access-Control-Allow-Origin") is None
    st, _, r = req(srv, "OPTIONS", "/api/image")
    assert st in (501, 405) and r.headers.get("Access-Control-Allow-Origin") is None


def test_server_survives_bad_requests(srv):
    post(srv, b"garbage")
    assert post(srv, img_bytes())[0] == 200


def test_unknown_post_path(srv):
    assert req(srv, "POST", "/api/analyze", b"{}", {"Content-Type": "image/png", "Content-Length": "2"})[0] == 404


# ================================================================== nhận diện (chessimg2pos qua backend giả)
from movetrace.ui.recognition import ModelManager  # noqa: E402

from .ui_fakes import MID, START, FakeBackend  # noqa: E402


def _server(backend):
    s = UIServer(0, model=ModelManager(backend))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


@pytest.fixture
def fake_srv():
    made = []

    def make(**kw):
        be = FakeBackend(**kw)
        s = _server(be)
        made.append(s)
        return s, be
    yield make
    for s in made:
        s.shutdown()
        s.server_close()


def recog(s, data, **h):
    return req(s, "POST", "/api/recognize", data, {"Content-Type": "image/png", **h})


def wait_ready(s):
    s.model.wait(10)
    return s.model.status()["state"]


def test_opening_ui_and_upload_do_not_touch_model(fake_srv):
    s, be = fake_srv(cached=False)
    for p in ("/", "/app.js", "/api/config", "/api/model"):
        assert req(s, "GET", p)[0] == 200
    assert post(s, img_bytes())[0] == 200
    st, d, _ = req(s, "GET", "/api/model")
    assert d["model"]["state"] == "idle" and d["model"]["cached"] is False
    assert be.download_calls == 0 and be.predict_calls == [] and s.model.prepare_count == 0


def test_model_status_reports_recognizer(fake_srv):
    s, _ = fake_srv()
    rz = req(s, "GET", "/api/model")[1]["model"]["recognizer"]
    assert rz["name"] == "chessimg2pos" and rz["pinned_version"] == "0.2.1" and rz["legality_correction"] is False
    assert rz["third_party"] is True and rz["license"] == "MIT" and rz["backend"] == "onnxruntime"


def test_upload_recognize_flow_model_not_cached(fake_srv):
    s, be = fake_srv(cached=False, download_steps=2)
    st, d, _ = recog(s, img_bytes(size=(300, 300)))
    assert st == 202 and d["ok"] and d["status"] == "model_preparing" and "recognition" not in d
    assert d["model"]["state"] in ("preparing", "downloading", "loading")
    assert wait_ready(s) == "ready" and be.download_calls == 1
    st, d, _ = recog(s, img_bytes(size=(300, 300)))
    assert st == 200 and d["status"] == "done"
    r = d["recognition"]
    assert r["status"] == "ok" and r["placement"] == START and len(r["cells"]) == 64
    assert r["orientation"] == "white_bottom" and r["is_complete_fen"] is False
    assert "fen" not in r and "legality_changes" not in r
    assert not any(k in json.dumps(d) for k in (" w KQkq", " b KQkq"))  # chưa có FEN hoàn chỉnh


def test_recognize_black_orientation_and_low_confidence(fake_srv):
    s, _ = fake_srv()
    recog(s, img_bytes(size=(301, 301)))
    wait_ready(s)
    r = recog(s, img_bytes(size=(301, 301)))[1]["recognition"]
    assert r["orientation"] == "black_bottom" and r["placement"] == MID
    r = recog(s, img_bytes(size=(302, 302)))[1]["recognition"]
    assert r["status"] == "uncertain" and r["warnings"][0]["code"] == "low_confidence"


def test_recognize_no_board(fake_srv):
    s, _ = fake_srv()
    recog(s, img_bytes(size=(303, 303)))
    wait_ready(s)
    st, d, _ = recog(s, img_bytes(size=(303, 303)))
    assert st == 200 and d["recognition"]["status"] == "no_board" and d["recognition"]["cells"] is None


def test_recognize_model_exception_no_stack_trace(fake_srv):
    s, _ = fake_srv()
    recog(s, img_bytes(size=(304, 304)))
    wait_ready(s)
    st, d, _ = recog(s, img_bytes(size=(304, 304)))
    assert st == 422 and d["ok"] is False and d["error"]["code"] == "model_error"
    text = json.dumps(d)
    assert "Traceback" not in text and "/secret" not in text and "boom" not in text


def test_download_failure_then_retry(fake_srv):
    requests = pytest.importorskip("requests")
    s, be = fake_srv(cached=False, download_errors=[requests.exceptions.ConnectionError("x")])
    assert recog(s, img_bytes())[0] == 202
    assert wait_ready(s) == "error"
    d = req(s, "GET", "/api/model")[1]["model"]
    assert d["state"] == "error" and d["error"]["code"] == "network_error"
    st, d, _ = recog(s, img_bytes())          # thử lại: bắt đầu chuẩn bị lại, chưa có kết quả
    assert st == 202 and "recognition" not in d
    assert wait_ready(s) == "ready" and be.download_calls == 2


def test_load_failure_never_reports_success(fake_srv):
    s, _ = fake_srv(load_error=RuntimeError("corrupt"))
    recog(s, img_bytes())
    assert wait_ready(s) == "error"
    st, d, _ = recog(s, img_bytes())
    assert st == 202 and "recognition" not in d


def test_recognize_validates_image_like_upload(fake_srv):
    s, be = fake_srv()
    assert recog(s, b"not an image")[0] == 415
    assert recog(s, img_bytes(), **{"Content-Type": "text/plain"})[0] == 415
    st, d, _ = req(s, "POST", "/api/recognize", b"x", {"Content-Type": "image/png", "Content-Length": str(MAX_BYTES + 1)})
    assert st == 413
    assert s.model.prepare_count == 0  # ảnh lỗi không kích hoạt tải model


def test_recognize_rejects_foreign_origin_and_host(fake_srv):
    s, be = fake_srv()
    assert recog(s, img_bytes(), Origin="http://evil.example")[0] == 403
    assert recog(s, img_bytes(), **{"Sec-Fetch-Site": "cross-site"})[0] == 403
    assert req(s, "POST", "/api/recognize", img_bytes(), {"Content-Type": "image/png"}, host="evil.example:80")[0] == 403
    assert s.model.prepare_count == 0


def test_no_cors_headers_on_recognize(fake_srv):
    s, _ = fake_srv()
    _, _, r = recog(s, img_bytes())
    assert "Access-Control-Allow-Origin" not in r.headers


def test_concurrent_recognize_prepares_once(fake_srv):
    s, be = fake_srv(cached=False, download_steps=2)
    res = []
    ts = [threading.Thread(target=lambda: res.append(recog(s, img_bytes(size=(300, 300)))[0])) for _ in range(8)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert set(res) <= {202, 200} and wait_ready(s) == "ready"
    assert s.model.prepare_count == 1 and be.download_calls == 1
    res = []
    ts = [threading.Thread(target=lambda: res.append(recog(s, img_bytes(size=(300, 300)))[0])) for _ in range(8)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert res == [200] * 8 and be.max_active == 1


def test_recognize_does_not_write_files(fake_srv, tmp_path, monkeypatch):
    import tempfile
    monkeypatch.chdir(tmp_path)
    before = set(os.listdir(tempfile.gettempdir()))
    s, _ = fake_srv()
    recog(s, img_bytes(size=(300, 300)))
    wait_ready(s)
    assert recog(s, img_bytes(size=(300, 300)))[0] == 200
    assert list(tmp_path.iterdir()) == []
    assert set(os.listdir(tempfile.gettempdir())) - before == set()


# ---------------------------------------------------------------- /api/check, /api/fen
def _cells(placement):
    import re
    return "".join(re.sub(r"[1-8]", lambda m: "." * int(m.group()), r) for r in placement.split("/"))


def fen_req(s, path, payload, ctype="application/json"):
    return req(s, "POST", path, json.dumps(payload).encode(), {"Content-Type": ctype})


BASE = dict(cells=_cells(START), orientation="white_bottom", side="w", castling="KQkq", en_passant="-", halfmove="0",
            fullmove="1")
ALL_CONFIRMED = {k: "user_confirmed" for k in ("side", "castling", "en_passant", "halfmove", "fullmove")}


def test_fen_not_generated_with_default_unconfirmed_metadata(srv):
    sources = {k: "default_assumption" for k in ALL_CONFIRMED}
    st, d, _ = fen_req(srv, "/api/fen", {**BASE, "sources": sources, "board_reviewed": True})
    assert st == 200 and d["result"]["fen"] is None and d["result"]["ok"] is False
    assert "metadata_unconfirmed" in [p["code"] for p in d["result"]["problems"]]
    assert d["result"]["assumed_fields"] == list(ALL_CONFIRMED)


def test_fen_not_generated_without_board_review(srv):
    st, d, _ = fen_req(srv, "/api/fen", {**BASE, "sources": ALL_CONFIRMED})
    assert d["result"]["fen"] is None and "board_not_reviewed" in [p["code"] for p in d["result"]["problems"]]


def test_fen_generated_after_confirmation_and_validated(srv):
    from movetrace.validator import validate_fen
    st, d, _ = fen_req(srv, "/api/fen", {**BASE, "sources": ALL_CONFIRMED, "board_reviewed": True})
    fen = d["result"]["fen"]
    assert st == 200 and fen == "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    assert validate_fen(fen).fen() == fen
    # /api/check không bao giờ trả FEN
    assert fen_req(srv, "/api/check", {**BASE, "sources": ALL_CONFIRMED, "board_reviewed": True})[1]["result"]["fen"] is None


def test_fen_rejected_position_has_no_fen(srv):
    cells = _cells("8/8/8/8/8/8/8/4K3")
    d = fen_req(srv, "/api/fen", {**BASE, "cells": cells, "castling": "-", "sources": ALL_CONFIRMED, "board_reviewed": True})[1]
    assert d["result"]["fen"] is None and d["result"]["checks"]["consistent"] is False


def test_fen_endpoints_validate_json(srv):
    assert fen_req(srv, "/api/fen", {}, ctype="text/plain")[0] == 415
    assert req(srv, "POST", "/api/fen", b"{bad", {"Content-Type": "application/json"})[0] == 400
    big = b"{" + b" " * (70 * 1024) + b"}"
    assert req(srv, "POST", "/api/fen", big, {"Content-Type": "application/json"})[0] == 413
    assert fen_req(srv, "/api/fen", [1, 2])[1]["result"]["fen"] is None


def test_image_flow_never_loads_engine_or_explanation():
    """Luồng ảnh -> nhận diện -> FEN chạy trong process mới: không import Engine/Evidence/Explanation, không có route phân tích."""
    import subprocess
    import sys
    code = r'''
import io, json, sys, threading, http.client
from PIL import Image
from movetrace.ui.recognition import ModelManager
from movetrace.ui.server import UIServer
from tests.ui_fakes import FakeBackend
s = UIServer(0, model=ModelManager(FakeBackend()))
threading.Thread(target=s.serve_forever, daemon=True).start()
port = s.server_address[1]
def req(m, p, body=None, ct=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request(m, p, body=body, headers={"Host": f"127.0.0.1:{port}", **({"Content-Type": ct} if ct else {})})
    r = c.getresponse(); d = r.read(); c.close(); return r.status, d
b = io.BytesIO(); Image.new("RGB", (300, 300)).save(b, "PNG")
req("GET", "/"); req("GET", "/app.js"); req("POST", "/api/image", b.getvalue(), "image/png")
req("POST", "/api/recognize", b.getvalue(), "image/png"); s.model.wait(10)
st, d = req("POST", "/api/recognize", b.getvalue(), "image/png"); assert st == 200, d
cells = json.loads(d)["recognition"]["cells"]
pl = {"cells": cells, "orientation": "white_bottom", "side": "w", "castling": "KQkq", "en_passant": "-",
      "halfmove": "0", "fullmove": "1", "board_reviewed": True,
      "sources": {k: "user_confirmed" for k in ("side", "castling", "en_passant", "halfmove", "fullmove")}}
st, d = req("POST", "/api/fen", json.dumps(pl).encode(), "application/json")
assert json.loads(d)["result"]["fen"], d
for p in ("/api/analyze", "/api/explain", "/api/engine"):
    assert req("POST", p, b"{}", "application/json")[0] == 404
bad = [m for m in ("movetrace.engine", "movetrace.evidence", "movetrace.app", "movetrace.narrator", "movetrace.claims",
                   "movetrace.explain_sources", "movetrace.features") if m in sys.modules]
print("LOADED:" + ",".join(bad))
'''
    p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60,
                       cwd=str(__import__("pathlib").Path(__file__).resolve().parents[1]))
    assert p.returncode == 0, p.stderr
    assert p.stdout.strip() == "LOADED:", p.stdout
    from importlib import resources
    app_js = resources.files("movetrace.ui").joinpath("static", "app.js").read_text(encoding="utf-8")
    assert "/api/analy" not in app_js and "/api/explain" not in app_js and "stockfish" not in app_js.lower()
