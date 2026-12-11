"""Adapter sự kiện: quan sát của UIServer -> AppEvent; và hook observer của UIServer (không đổi phản hồi)."""
from __future__ import annotations

import io
import json
import urllib.request

import pytest
from PIL import Image

from movetrace.desktop.mascot.events import AppEvent, Operation, Outcome, from_server_event
from movetrace.ui.recognition import ModelManager
from movetrace.ui.server import UIServer
from tests.ui_fakes import FakeBackend


def end(path, status, body, method="POST"):
    return {"phase": "end", "method": method, "path": path, "status": status, "body": body}


REC_OK = {"ok": True, "status": "done", "recognition": {"status": "ok", "warnings": []}}
REC_WARN = {"ok": True, "status": "done", "recognition": {"status": "uncertain", "warnings": [{"code": "a"}, {"code": "b"}]}}
REC_NOBOARD = {"ok": True, "status": "done", "recognition": {"status": "no_board", "warnings": []}}


@pytest.mark.parametrize("raw,op,outcome", [
    ({"phase": "start", "method": "POST", "path": "/api/recognize"}, Operation.RECOGNITION, Outcome.STARTED),
    (end("/api/recognize", 202, {"ok": True, "status": "model_preparing"}), Operation.MODEL, Outcome.STARTED),
    (end("/api/recognize", 200, REC_OK), Operation.RECOGNITION, Outcome.SUCCEEDED),
    (end("/api/recognize", 200, REC_WARN), Operation.RECOGNITION, Outcome.WARNING),
    (end("/api/recognize", 200, REC_NOBOARD), Operation.RECOGNITION, Outcome.WARNING),
    (end("/api/recognize", 422, {"ok": False, "error": {"code": "bad_output"}}), Operation.RECOGNITION, Outcome.FAILED),
    (end("/api/recognize", 500, {"ok": False, "error": {"code": "recognition_failed"}}), Operation.RECOGNITION, Outcome.FAILED),
    (end("/api/image", 415, {"ok": False, "error": {"code": "bad_content_type"}}), Operation.IMAGE, Outcome.FAILED),
    (end("/api/model", 200, {"ok": True, "model": {"state": "error"}}, "GET"), Operation.MODEL, Outcome.FAILED),
    (end("/api/fen", 200, {"ok": True, "result": {"ok": True, "fen": "8/8/8/8/8/8/8/K6k w - - 0 1", "problems": []}}),
     Operation.FEN, Outcome.SUCCEEDED),
    (end("/api/fen", 200, {"ok": True, "result": {"ok": False, "fen": None, "problems": [{"code": "x"}]}}),
     Operation.FEN, Outcome.WARNING),
    (end("/api/fen", 400, {"ok": False, "error": {"code": "bad_json"}}), Operation.FEN, Outcome.FAILED),
])
def test_mapping(raw, op, outcome):
    ev = from_server_event(raw)
    assert isinstance(ev, AppEvent) and ev.operation is op and ev.outcome is outcome
    assert ev.message


@pytest.mark.parametrize("raw", [
    None, 42, {}, {"phase": "end"},
    end("/api/check", 200, {"ok": True, "result": {"ok": False, "problems": [{"code": "x"}]}}),  # chẩn đoán nền
    end("/api/image", 200, {"ok": True}),
    end("/api/config", 200, {"ok": True}, "GET"),
    end("/api/model", 200, {"ok": True, "model": {"state": "downloading"}}, "GET"),
    end("/api/recognize", 403, {"ok": False, "error": {"code": "forbidden_origin"}}),  # không phải thao tác của app
    {"phase": "start", "method": "POST", "path": "/api/fen"},
    end("/api/recognize", "200", REC_OK),
])
def test_ignored(raw):
    assert from_server_event(raw) is None


def test_warning_and_error_never_success():
    """fen=None, ok=True (mâu thuẫn) hoặc recognition có cảnh báo không bao giờ thành SUCCEEDED."""
    assert from_server_event(end("/api/fen", 200, {"ok": True, "result": {"ok": True, "fen": None}})).outcome is Outcome.WARNING
    assert from_server_event(end("/api/fen", 200, {"ok": True, "result": {"ok": False, "fen": "x"}})).outcome is Outcome.WARNING
    for st in (400, 403, 404, 413, 415, 422, 500):
        ev = from_server_event(end("/api/recognize", st, {"ok": False, "error": {"code": "x"}}))
        assert ev.outcome is Outcome.FAILED


def test_messages_only_use_counts_from_payload():
    ev = from_server_event(end("/api/recognize", 200, REC_WARN))
    assert "2 cảnh báo" in ev.message and ev.data == {"warnings": 2}
    ev = from_server_event(end("/api/fen", 200, {"ok": True, "result": {"ok": False, "fen": None, "problems": [1, 2, 3]}}))
    assert "3 vấn đề" in ev.message
    # Không có nhận xét về nước đi/thế cờ trong mọi thông điệp
    for raw in [end("/api/recognize", 200, REC_OK), end("/api/recognize", 200, REC_WARN),
                end("/api/fen", 200, {"ok": True, "result": {"ok": True, "fen": "k7/8/8/8/8/8/8/K7 w - - 0 1"}})]:
        msg = from_server_event(raw).message.lower()
        for word in ("nước đi tốt", "thắng", "ưu thế", "chiếu hết", "best", "stockfish", "đánh giá"):
            assert word not in msg


# ---------------------------------------------------------------- hook observer của UIServer
def _png(w=300, h=300) -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (w, h), (200, 200, 200)).save(b, "PNG")
    return b.getvalue()


def _serve(observer):
    import threading
    srv = UIServer(0, model=ModelManager(FakeBackend()), observer=observer)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, t


def _post(srv, path, data, ctype):
    port = srv.server_address[1]
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, method="POST",
                                 headers={"Content-Type": ctype, "Host": f"127.0.0.1:{port}"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _recognize_ready(srv):
    st, body = _post(srv, "/api/recognize", _png(), "image/png")
    if st == 202:
        srv.model.wait(5)
        st, body = _post(srv, "/api/recognize", _png(), "image/png")
    return st, body


def test_observer_sees_real_requests_and_does_not_change_responses():
    seen = []
    srv, _ = _serve(seen.append)
    plain, _ = _serve(None)
    try:
        st, body = _recognize_ready(srv)
        st2, body2 = _recognize_ready(plain)
        assert (st, body) == (st2, body2) and st == 200
        kinds = [(e["phase"], e["path"], e["status"]) for e in seen]
        assert ("start", "/api/recognize", None) in kinds and ("end", "/api/recognize", 200) in kinds
        last = [e for e in seen if e["phase"] == "end" and e["path"] == "/api/recognize"][-1]
        assert last["body"] == body
        events = [from_server_event(e) for e in seen]
        assert [e.outcome for e in events if e][-1] is Outcome.SUCCEEDED
    finally:
        for s in (srv, plain):
            s.shutdown(); s.server_close()


def test_observer_exception_is_swallowed():
    def boom(_ev):
        raise RuntimeError("observer lỗi")
    srv, _ = _serve(boom)
    try:
        st, body = _post(srv, "/api/check", b"{}", "application/json")
        assert st == 200 and body["ok"] is True
    finally:
        srv.shutdown(); srv.server_close()
