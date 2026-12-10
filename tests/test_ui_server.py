"""Test API của movetrace-ui (http.client, cổng ngẫu nhiên). Cần Pillow (extra [vision])."""
import http.client
import io
import json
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
