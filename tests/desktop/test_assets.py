"""Registry asset mascot."""
from __future__ import annotations

import json
import shutil

import pytest
from PIL import Image

from movetrace.desktop.mascot.assets import STATES, builtin_assets_dir, distributable_manifest, load_registry


def test_builtin_registry_loads_with_all_states():
    reg = load_registry()
    assert reg.errors == [] and reg.rejected == {}
    a = reg.get("movetrace-pawn")
    assert a is not None and a.rights_verified and a.redistributable
    assert a.attribution and a.license and a.source
    for st in STATES:
        frames = a.frames(st)
        assert frames
        for p in frames:
            with Image.open(p) as im:
                assert im.mode == "RGBA" and im.size == (256, 256)
                assert im.getextrema()[3][0] == 0  # có điểm ảnh trong suốt


@pytest.fixture
def tmp_assets(tmp_path):
    d = tmp_path / "assets"
    shutil.copytree(builtin_assets_dir(), d)
    return d


def _edit(d, fn):
    m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    fn(m)
    (d / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    return d / "manifest.json"


def _entry(m, **kw):
    e = dict(m["mascots"][0])
    e.update(kw)
    m["mascots"].append(e)


def test_unknown_id_falls_back_to_default():
    reg = load_registry()
    assert reg.get("không-tồn-tại").id == "movetrace-pawn"
    assert reg.get(None).id == "movetrace-pawn"
    assert reg.resolve_id(123) == "movetrace-pawn"


def test_missing_asset_file_is_rejected_gracefully(tmp_assets):
    (tmp_assets / "movetrace_pawn" / "error_1.png").unlink()
    reg = load_registry(tmp_assets / "manifest.json")
    assert reg.mascots == {} and "movetrace-pawn" in reg.rejected and "thiếu file" in reg.rejected["movetrace-pawn"]
    assert reg.get("movetrace-pawn") is None  # overlay sẽ vẽ placeholder


def test_missing_optional_state_uses_idle(tmp_assets):
    p = _edit(tmp_assets, lambda m: m["mascots"][0]["states"].pop("warning"))
    a = load_registry(p).get("movetrace-pawn")
    assert a.frames("warning") == a.frames("idle")


def test_unverified_asset_excluded_from_app_and_distributable_manifest(tmp_assets):
    p = _edit(tmp_assets, lambda m: (_entry(m, id="fanart", rights_verified=False),
                                     _entry(m, id="noredis", redistributable=False),
                                     _entry(m, id="nofield", rights_verified=None)))
    reg = load_registry(p)
    assert set(reg.ids()) == {"movetrace-pawn"}
    assert {"fanart", "noredis", "nofield"} <= set(reg.rejected)
    dist = distributable_manifest(p)
    assert [e["id"] for e in dist["mascots"]] == ["movetrace-pawn"]
    assert all(e["rights_verified"] and e["redistributable"] for e in dist["mascots"])


@pytest.mark.parametrize("bad", [
    {"directory": "../../etc"}, {"id": "Bad ID!"}, {"states": {"idle": []}}, {"states": {"dance": ["idle_1.png"]}},
    {"states": {"idle": ["../manifest.json"]}}, {"states": {"idle": ["idle_1.jpg"]}}, {"display_size": 4000},
    {"license": ""}, {"attribution": None},
])
def test_malformed_entries_rejected(tmp_assets, bad):
    p = _edit(tmp_assets, lambda m: _entry(m, id="extra", **{k: v for k, v in bad.items() if k != "id"})
              if "id" not in bad else _entry(m, **bad))
    reg = load_registry(p)
    assert set(reg.ids()) == {"movetrace-pawn"} and len(reg.rejected) == 1


@pytest.mark.parametrize("content", ["", "{not json", "[]", json.dumps({"manifest_version": 99, "mascots": []}),
                                     json.dumps({"manifest_version": 1})])
def test_malformed_manifest_gives_empty_registry(tmp_path, content):
    (tmp_path / "manifest.json").write_text(content, encoding="utf-8")
    reg = load_registry(tmp_path / "manifest.json")
    assert reg.mascots == {} and reg.errors and reg.get("x") is None


def test_missing_manifest(tmp_path):
    reg = load_registry(tmp_path / "nope.json")
    assert reg.mascots == {} and reg.errors


def test_duplicate_id_rejected(tmp_assets):
    p = _edit(tmp_assets, lambda m: _entry(m))
    reg = load_registry(p)
    assert reg.ids() == ["movetrace-pawn"] and any("trùng" in v for v in reg.rejected.values())


def test_builtin_manifest_is_exactly_distributable():
    """Manifest đóng gói = manifest trong repo (không có mục chưa xác minh nào được commit)."""
    raw = json.loads((builtin_assets_dir() / "manifest.json").read_text(encoding="utf-8"))
    dist = distributable_manifest()
    assert [e["id"] for e in raw["mascots"]] == [e["id"] for e in dist["mascots"]]
