"""Test adapter chessimg2pos (movetrace.ui.recognition): chuẩn hóa output, gọi API đúng tham số, quản lý model.

Không cần model thật/mạng: dùng backend giả, hoặc monkeypatch API upstream. Test với model thật: ``pytest -m model``.
"""
import errno
import hashlib
import http.server
import io
import os
import threading
import zipfile

import pytest

pytest.importorskip("PIL")
from PIL import Image  # noqa: E402

from movetrace.ui import fen_builder as fb  # noqa: E402
from movetrace.ui import recognition as rc  # noqa: E402

from .ui_fakes import DROP, MID, START, FakeBackend, flip, raw  # noqa: E402

INFO = {"name": "chessimg2pos", "version": "0.2.1"}


def png(size=(400, 400), color=(120, 90, 60)) -> bytes:
    b = io.BytesIO()
    Image.new("RGB", size, color).save(b, "PNG")
    return b.getvalue()


def ready_manager(**kw) -> tuple[rc.ModelManager, FakeBackend]:
    be = FakeBackend(**kw)
    m = rc.ModelManager(be)
    m.ensure_started()
    assert m.wait(10) == "ready", m.status()
    return m, be


# ------------------------------------------------------------------ normalize
def test_full_output_normalised_white():
    r = rc.normalize(raw(MID), (400, 400), INFO)
    assert r["status"] == "ok" and r["warnings"] == []
    assert r["placement"] == MID and r["fen_as_drawn"] == MID and r["fen_as_drawn_from_model"] is True
    assert r["orientation"] == "white_bottom" and r["orientation_certain"] is True
    assert len(r["cells"]) == 64 and r["cells"][:8] == "r.bqkb.r"
    assert r["confidence"] == 0.995 and "KHÔNG phải xác suất" in r["confidence_meaning"]
    assert r["board_corners"] == [[10.0, 10.0], [390.0, 10.0], [390.0, 390.0], [10.0, 390.0]]
    assert r["is_complete_fen"] is False and r["legality_correction"] is False
    assert r["recognizer"] == INFO
    # cấu trúc ổn định: không đưa trường upstream không kiểm soát ra ngoài
    assert "legality_changes" not in r and "fen" not in r


def test_black_orientation_cells_map_to_same_placement():
    r = rc.normalize(raw(MID, "black"), (400, 400), INFO)
    assert r["orientation"] == "black_bottom" and r["placement"] == MID
    assert r["fen_as_drawn"] == flip(MID)
    # cells theo thứ tự ảnh + hướng -> đúng placement (cùng quy ước với bộ dựng FEN)
    assert fb.placement_from_cells(r["cells"], "black_bottom") == MID
    assert fb.placement_from_cells(r["cells"], "white_bottom") == flip(MID)


def test_placement_never_corrected():
    two_kings = "4k3/8/8/8/8/8/8/K3K3"
    r = rc.normalize(raw(two_kings), (400, 400), INFO)
    assert r["placement"] == two_kings and r["status"] == "uncertain"
    assert "king_count" in [w["code"] for w in r["warnings"]]


def test_fen_as_drawn_absent_is_derived_deterministically():
    r = rc.normalize(raw(MID, "black", fen_as_drawn=DROP), (400, 400), INFO)
    assert r["fen_as_drawn"] == flip(MID) and r["fen_as_drawn_from_model"] is False


@pytest.mark.parametrize("conf,code", [(0.5, "low_confidence"), (0.9699, "low_confidence"), (DROP, "confidence_missing"),
                                       (None, "confidence_missing")])
def test_low_or_missing_confidence_is_uncertain(conf, code):
    r = rc.normalize(raw(MID, confidence=conf), (400, 400), INFO)
    assert r["status"] == "uncertain" and code in [w["code"] for w in r["warnings"]]
    assert r["placement"] == MID  # vẫn giữ nguyên placement để người dùng kiểm tra


def test_confidence_at_threshold_is_ok():
    assert rc.normalize(raw(MID, confidence=0.97), (400, 400), INFO)["status"] == "ok"


@pytest.mark.parametrize("oc,code", [(0.6, "orientation_uncertain"), (DROP, "orientation_confidence_missing")])
def test_orientation_unclear(oc, code):
    r = rc.normalize(raw(MID, "black", orientation_confidence=oc), (400, 400), INFO)
    assert r["status"] == "uncertain" and r["orientation_certain"] is False
    assert code in [w["code"] for w in r["warnings"]]


@pytest.mark.parametrize("fen,code", [("8/8/8/8/8/8/8/8", "empty_board"), ("4k3/8/8/8/8/8/8/8", "king_count"),
                                      ("4k3/8/8/8/8/8/8/P3K3", "pawn_on_back_rank"),
                                      ("4k3/8/8/8/8/QQQQQQQQ/QQQQQQQQ/QQQQK3", "too_many_pieces")])
def test_implausible_boards_warn_not_fix(fen, code):
    r = rc.normalize(raw(fen), (400, 400), INFO)
    assert r["status"] == "uncertain" and code in [w["code"] for w in r["warnings"]] and r["placement"] == fen


@pytest.mark.parametrize("corners", [
    [[150, 150], [160, 150], [160, 160], [150, 160]],          # quá nhỏ
    [[0, 0], [390, 0], [390, 70], [0, 70]],                    # méo
    [[-100, -100], [300, 0], [300, 300], [0, 300]],            # ra ngoài ảnh
    [[10, 10], [390, 390], [390, 10], [10, 390]],              # không lồi (tự cắt)
])
def test_no_board_detected_from_geometry(corners):
    r = rc.normalize(raw(START, board_corners=corners), (400, 400), INFO)
    assert r["status"] == "no_board" and r["cells"] is None and r["placement"] is None and r["reason"]


@pytest.mark.parametrize("mut,code", [
    (dict(fen=DROP), "upstream_api_changed"), (dict(orientation=DROP), "upstream_api_changed"),
    (dict(board_corners=DROP), "upstream_api_changed"),
    (dict(fen="8/8/8"), "bad_output"), (dict(fen="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBN"), "bad_output"),
    (dict(fen="xnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR"), "bad_output"), (dict(fen=123), "bad_output"),
    (dict(orientation="up"), "bad_output"), (dict(confidence=1.5), "bad_output"), (dict(confidence=float("nan")), "bad_output"),
    (dict(confidence="0.9"), "bad_output"), (dict(orientation_confidence=-0.1), "bad_output"),
    (dict(board_corners=[[0, 0], [1, 1]]), "bad_output"), (dict(board_corners=[[0, 0], [1, 1], [2, 2], ["a", 3]]), "bad_output"),
    (dict(fen_as_drawn=MID), "bad_output"),   # hướng đen nhưng fen_as_drawn không phải bản lật
    (dict(legality_changes=2), "upstream_contract_violation"),
])
def test_contract_violations_raise_not_guess(mut, code):
    d = {**raw(START, "black"), **mut}
    d = {k: v for k, v in d.items() if v is not DROP}
    with pytest.raises(rc.RecognitionError) as ei:
        rc.normalize(d, (400, 400), INFO)
    assert ei.value.code == code


@pytest.mark.parametrize("bad", [None, "fen", ["x"], 3])
def test_non_dict_output_rejected(bad):
    with pytest.raises(rc.RecognitionError) as ei:
        rc.normalize(bad, (400, 400), INFO)
    assert ei.value.code == "upstream_api_changed"


# ------------------------------------------------------------------ backend thật: đúng API upstream
def test_backend_calls_predict_fen_with_legality_false(monkeypatch, tmp_path):
    chessimg2pos = pytest.importorskip("chessimg2pos")
    calls = []

    def fake_predict_fen(image, **kw):
        calls.append((image, kw))
        return raw(START)

    monkeypatch.setattr(chessimg2pos, "predict_fen", fake_predict_fen)
    d = tmp_path / "w"
    d.mkdir()
    for f in ("board.onnx", "locator.onnx"):
        (d / f).write_bytes(b"x")
    img = Image.new("RGB", (10, 10))
    out = rc.Chessimg2posBackend().predict(img, str(d))
    assert out == raw(START)
    assert calls == [(img, {"output_type": "full", "legality": False, "weights": str(d)})]


def test_backend_refuses_pt_and_non_onnx_weights(monkeypatch, tmp_path):
    pytest.importorskip("chessimg2pos")
    pt = tmp_path / "model.pt"
    pt.write_bytes(b"x")
    be = rc.Chessimg2posBackend()
    with pytest.raises(rc.RecognitionError):
        be.predict(Image.new("RGB", (4, 4)), str(pt))
    monkeypatch.setenv(rc.WEIGHTS_ENV, str(pt))
    with pytest.raises(rc.RecognitionError) as ei:
        be.local_weights()
    assert ei.value.code == "weights_override_invalid" and ".pt" in str(ei.value)
    m = rc.ModelManager(be)
    m.ensure_started()
    assert m.wait(10) == "error" and m.status()["error"]["code"] == "weights_override_invalid"


def test_backend_accepts_onnx_dir_override(monkeypatch, tmp_path):
    pytest.importorskip("chessimg2pos")
    for f in ("board.onnx", "locator.onnx"):
        (tmp_path / f).write_bytes(b"x")
    monkeypatch.setenv(rc.WEIGHTS_ENV, str(tmp_path))
    assert rc.Chessimg2posBackend().local_weights() == str(tmp_path)


def test_upstream_pinned_version_and_hash_kept():
    chessimg2pos = pytest.importorskip("chessimg2pos")
    from chessimg2pos.v2 import weights
    assert chessimg2pos.__version__ == rc.PINNED_VERSION == "0.2.1"
    assert weights.V2_ONNX_SHA256 == "920df90f3192cdcb8cd2e167ae1c54124d8cf54263ddf4b894b43534420fdb05"
    assert weights.V2_ONNX_URL.startswith("https://github.com/mdicio/chessimg2pos/releases/download/")


def test_no_torch_needed():
    pytest.importorskip("chessimg2pos")
    import importlib.util
    import sys
    assert importlib.util.find_spec("torch") is None or "torch" not in sys.modules


# --- tải model bằng hàm upstream thật, máy chủ HTTP local (không ra mạng) ---
class _ZipHandler(http.server.BaseHTTPRequestHandler):
    payload = b""
    status = 200

    def do_GET(self):
        self.send_response(self.status)
        self.send_header("Content-Length", str(len(self.payload)))
        self.end_headers()
        self.wfile.write(self.payload)

    def log_message(self, *a):
        pass


@pytest.fixture
def upstream_local(monkeypatch, tmp_path):
    pytest.importorskip("chessimg2pos")
    pytest.importorskip("requests")
    from chessimg2pos.v2 import weights
    srv = http.server.HTTPServer(("127.0.0.1", 0), _ZipHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    cache = tmp_path / "cache" / "0.2.0" / "v2"
    monkeypatch.setattr(weights, "CACHE", str(cache))
    monkeypatch.setattr(weights, "V2_ONNX_URL", f"http://127.0.0.1:{srv.server_address[1]}/m.zip")
    monkeypatch.delenv(rc.WEIGHTS_ENV, raising=False)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    yield weights, cache, srv
    srv.shutdown()
    srv.server_close()


def _zip(files):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for k, v in files.items():
            z.writestr(k, v)
    return b.getvalue()


def _prepare_with(weights_mod):
    m = rc.ModelManager(rc.Chessimg2posBackend())
    m.ensure_started()
    m.wait(30)
    return m


def test_upstream_download_hash_mismatch_rejected(upstream_local):
    weights, cache, _ = upstream_local
    _ZipHandler.payload, _ZipHandler.status = _zip({"board.onnx": b"a", "locator.onnx": b"b"}), 200
    m = _prepare_with(weights)
    assert m.state == "error" and m.status()["error"]["code"] == "hash_mismatch"
    assert not cache.exists() or not any(cache.iterdir())  # không có model hỏng trong cache


def test_upstream_download_http_error(upstream_local):
    weights, cache, _ = upstream_local
    _ZipHandler.payload, _ZipHandler.status = b"nope", 404
    m = _prepare_with(weights)
    assert m.state == "error" and m.status()["error"] == {"code": "http_error", "message": "Máy chủ tải model trả lỗi HTTP 404."}


def test_upstream_download_network_error(upstream_local, monkeypatch):
    weights, cache, srv = upstream_local
    monkeypatch.setattr(weights, "V2_ONNX_URL", "http://127.0.0.1:9/none.zip")  # cổng đóng
    m = _prepare_with(weights)
    assert m.state == "error" and m.status()["error"]["code"] == "network_error"


def test_upstream_download_ok_then_load_failure_on_fake_onnx(upstream_local, monkeypatch):
    """Hash khớp (ghim lại cho payload test) -> giải nén vào cache -> nạp ONNX giả thất bại rõ ràng, không 'ready'."""
    pytest.importorskip("onnxruntime")
    weights, cache, _ = upstream_local
    payload = _zip({"board.onnx": b"not onnx", "locator.onnx": b"not onnx"})
    _ZipHandler.payload, _ZipHandler.status = payload, 200
    monkeypatch.setattr(weights, "V2_ONNX_SHA256", hashlib.sha256(payload).hexdigest())
    m = _prepare_with(weights)
    assert (cache / "board.onnx").exists() and m.state == "error"
    assert m.status()["error"]["code"] == "model_load_failed"


# ------------------------------------------------------------------ ModelManager
def test_no_download_until_started():
    be = FakeBackend(cached=False)
    m = rc.ModelManager(be)
    st = m.status()
    assert st["state"] == "idle" and st["cached"] is False and be.download_calls == 0 and be.predict_calls == []
    with pytest.raises(rc.ModelNotReady):
        m.recognize(png())


def test_download_load_ready_then_recognize():
    be = FakeBackend(cached=False, download_steps=3)
    be.release.clear()
    m = rc.ModelManager(be)
    m.ensure_started()
    for _ in range(100):
        if m.status()["state"] == "downloading" and m.status()["downloaded_bytes"]:
            break
        threading.Event().wait(0.05)
    st = m.status()
    assert st["state"] == "downloading" and st["downloaded_bytes"] and st["approx_total_bytes"] > 0
    with pytest.raises(rc.ModelNotReady):     # không có kết quả khi model chưa sẵn sàng
        m.recognize(png())
    be.release.set()
    assert m.wait(10) == "ready" and be.download_calls == 1
    r = m.recognize(png((300, 300)))
    assert r["status"] == "ok" and r["placement"] == START


def test_cached_model_skips_download():
    m, be = ready_manager(cached=True)
    assert be.download_calls == 0 and m.status()["cached"] is True


@pytest.mark.parametrize("exc,code", [
    (OSError(errno.ENOSPC, "No space left on device"), "disk_full"),
    (RuntimeError("Downloaded v2 weights do not match the expected SHA-256, so they were not used: x"), "hash_mismatch"),
    (RuntimeError("Failed to download v2 weights (HTTP 503): x"), "http_error"),
    (RuntimeError("board.onnx not found at the root of x"), "bad_archive"),
    (zipfile.BadZipFile("bad"), "bad_archive"),
    (RuntimeError("weird"), "download_failed"),
    (ValueError("weird"), "model_prepare_failed"),
])
def test_download_errors_classified(exc, code):
    be = FakeBackend(cached=False, download_errors=[exc])
    m = rc.ModelManager(be)
    m.ensure_started()
    assert m.wait(10) == "error"
    err = m.status()["error"]
    assert err["code"] == code and "Traceback" not in err["message"] and "/secret" not in err["message"]
    with pytest.raises(rc.ModelNotReady):
        m.recognize(png())


def test_requests_timeout_and_connection_errors():
    requests = pytest.importorskip("requests")
    for exc, code in ((requests.exceptions.ReadTimeout("t"), "download_timeout"),
                      (requests.exceptions.ConnectionError("c"), "network_error")):
        m = rc.ModelManager(FakeBackend(cached=False, download_errors=[exc]))
        m.ensure_started()
        assert m.wait(10) == "error" and m.status()["error"]["code"] == code


def test_retry_after_error():
    be = FakeBackend(cached=False, download_errors=[OSError(errno.ENOSPC, "full")])
    m = rc.ModelManager(be)
    m.ensure_started()
    assert m.wait(10) == "error"
    m.ensure_started()
    assert m.wait(10) == "ready" and be.download_calls == 2 and m.prepare_count == 2


def test_disk_space_checked_before_download(monkeypatch):
    import shutil
    monkeypatch.setattr(shutil, "disk_usage", lambda p: shutil._ntuple_diskusage(10**9, 10**9 - 10, 10))
    be = FakeBackend(cached=False)
    m = rc.ModelManager(be)
    m.ensure_started()
    assert m.wait(10) == "error" and m.status()["error"]["code"] == "disk_full" and be.download_calls == 0


@pytest.mark.parametrize("exc,code", [(RuntimeError("bad onnx"), "model_load_failed"), (ImportError("onnxruntime"), "runtime_missing")])
def test_load_failure_is_error_not_ready(exc, code):
    be = FakeBackend(load_error=exc)
    m = rc.ModelManager(be)
    m.ensure_started()
    assert m.wait(10) == "error" and m.status()["error"]["code"] == code
    with pytest.raises(rc.ModelNotReady):
        m.recognize(png())


@pytest.mark.parametrize("version,code", [("0.2.2", "recognizer_version_mismatch"), ("0.1.6", "recognizer_version_mismatch")])
def test_version_pin_enforced(version, code):
    m = rc.ModelManager(FakeBackend(version=version))
    m.ensure_started()
    assert m.wait(10) == "error" and m.status()["error"]["code"] == code


def test_missing_library_reported():
    class NoLib(FakeBackend):
        def version(self):
            raise ImportError("No module named chessimg2pos")
    m = rc.ModelManager(NoLib())
    m.ensure_started()
    assert m.wait(10) == "error" and m.status()["error"]["code"] == "recognizer_missing"


def test_model_error_during_recognition():
    m, _ = ready_manager()
    with pytest.raises(rc.RecognitionError) as ei:
        m.recognize(png((304, 304)))
    assert ei.value.code == "model_error" and "/secret" not in str(ei.value)
    assert m.state == "ready"  # lỗi trên một ảnh không làm hỏng model


def test_bad_bytes_rejected():
    m, _ = ready_manager()
    with pytest.raises(rc.RecognitionError) as ei:
        m.recognize(b"not an image")
    assert ei.value.code == "decode_failed"


def test_model_reused_and_prepared_once_under_concurrency():
    be = FakeBackend(cached=False, download_steps=2)
    m = rc.ModelManager(be)
    ts = [threading.Thread(target=m.ensure_started) for _ in range(20)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert m.wait(10) == "ready"
    assert m.prepare_count == 1 and be.download_calls == 1
    warmups = [c for c in be.predict_calls if c[0] == (256, 256)]
    assert len(warmups) == 1
    m.ensure_started()   # đã ready: không chuẩn bị lại
    assert m.prepare_count == 1


def test_concurrent_recognitions_are_serialised_and_reuse_model():
    m, be = ready_manager(predict_delay=0.02)
    out, errs = [], []

    def go(w):
        try:
            out.append(m.recognize(png((w, w)))["status"])
        except Exception as e:  # pragma: no cover
            errs.append(e)
    ts = [threading.Thread(target=go, args=(300 + i % 3,)) for i in range(12)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert not errs and len(out) == 12 and be.max_active == 1
    assert {c[1] for c in be.predict_calls} == {"FAKE_ONNX_DIR"}


def test_exif_orientation_applied_in_memory():
    im = Image.new("RGB", (300, 200), (1, 2, 3))
    exif = im.getexif()
    exif[0x0112] = 6   # xoay 90°
    b = io.BytesIO()
    im.save(b, "JPEG", exif=exif.tobytes())
    assert rc.open_image(b.getvalue()).size == (200, 300)


def test_open_image_does_not_write_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    m, _ = ready_manager()
    m.recognize(png((300, 300)))
    assert list(tmp_path.iterdir()) == []


# ------------------------------------------------------------------ model thật (tùy chọn)
@pytest.mark.model
def test_real_model_start_position_rendered():
    """Chạy model thật trên ảnh tổng hợp (không phải ảnh thật; KHÔNG dùng để kết luận độ chính xác)."""
    pytest.importorskip("chessimg2pos")
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "spikes" / "m0_screenshot"))
    render = pytest.importorskip("m0spike.render")
    m = rc.ModelManager()
    m.ensure_started()
    assert m.wait(600) == "ready", m.status()
    for ori in ("white_bottom", "black_bottom"):
        b = io.BytesIO()
        render.render_scene(render.START, render.THEME_GREEN, ori, 72, True).image.save(b, "PNG")
        r = m.recognize(b.getvalue())
        # Chỉ kiểm hợp đồng + hướng; KHÔNG khẳng định placement đúng (ảnh tổng hợp, không phải bằng chứng độ chính xác).
        assert r["status"] in ("ok", "uncertain") and len(r["cells"]) == 64
        assert r["orientation"] == ori and r["recognizer"]["version"] == "0.2.1" and r["legality_correction"] is False
    blank = m.recognize(png((600, 600), (10, 10, 10)))
    assert blank["status"] == "no_board"


def test_first_import_race_does_not_deadlock(tmp_path):
    """Smoke test (KHÔNG tái hiện được ổn định): lỗi _DeadlockError thật đã gặp khi chạy movetrace-ui với model thật
    (status() và luồng chuẩn bị cùng import chessimg2pos lần đầu). Bản sửa = import có khóa trong Chessimg2posBackend;
    test này chỉ bảo đảm đường đó chạy được trong process mới, không chứng minh hết race."""
    pytest.importorskip("chessimg2pos")
    import subprocess
    import sys
    for f in ("board.onnx", "locator.onnx"):
        (tmp_path / f).write_bytes(b"not onnx")
    code = (
        "import threading\n"
        "from movetrace.ui import recognition as rc\n"
        "m = rc.ModelManager()\n"
        "bar = threading.Barrier(17)\n"
        "def st():\n"
        "    bar.wait(); m.status()\n"
        "def go():\n"
        "    bar.wait(); m.ensure_started()\n"
        "ts = [threading.Thread(target=st) for _ in range(16)] + [threading.Thread(target=go)]\n"
        "[t.start() for t in ts]; [t.join() for t in ts]\n"
        "m.wait(60)\n"
        "print(m.status()['error']['code'])\n")
    for _ in range(6):
        p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120,
                           env={**os.environ, rc.WEIGHTS_ENV: str(tmp_path)})
        assert p.stdout.strip() == "model_load_failed", p.stdout + p.stderr  # không phải model_prepare_failed
        assert "Deadlock" not in p.stderr
