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
