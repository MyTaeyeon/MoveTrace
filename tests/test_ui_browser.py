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


# ---------------------------------------------------------------- ảnh -> nhận diện (backend GIẢ) -> FEN trong Chromium thật
@pytest.mark.skipif(_node_env() is None, reason="cần node + playwright (MOVETRACE_NODE_MODULES)")
def test_recognition_to_fen_browser_flows(tmp_path):
    requests = pytest.importorskip("requests")
    from movetrace.ui.recognition import ModelManager

    from .ui_fakes import FakeBackend

    node, modules = _node_env()
    fx = tmp_path / "fx"
    fx.mkdir()
    for w in range(300, 307):  # chiều rộng ảnh chọn kịch bản của backend giả
        Image.new("RGB", (w, w), (40 + w - 300, 90, 60)).save(fx / f"{w}.png")
    be = FakeBackend(cached=False, download_steps=8,
                     download_errors=[requests.exceptions.ConnectionError("offline")])
    srv = UIServer(0, model=ModelManager(be))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}/"
        env = {**os.environ, "NODE_PATH": modules}
        p = subprocess.run([node, str(RUN_JS.parent / "run_recognition.js"), url, str(fx)], capture_output=True, text=True,
                           env=env, timeout=300)
    finally:
        srv.shutdown()
        srv.server_close()
    assert p.returncode == 0, p.stdout + p.stderr
    assert "FAIL" not in p.stdout
    assert p.stdout.count("ok   ") >= 58
    assert be.download_calls == 2 and srv.model.prepare_count == 2
