"""Registry asset mascot (Python thuần, không Qt).

Manifest JSON (``assets/manifest.json``)::

    {"manifest_version": 1, "default": "<id>", "mascots": [{
        "id", "display_name", "directory", "display_size", "frame_ms",
        "states": {"idle": [file, ...], "listening": [...], ...},   # idle BẮT BUỘC; trạng thái thiếu -> dùng idle
        "attribution", "license", "source",
        "rights_verified": bool, "redistributable": bool}]}

Chính sách:
  * Chỉ mục có ``rights_verified`` VÀ ``redistributable`` mới được nạp vào app và vào manifest phân phối
    (``distributable_manifest``, dùng khi đóng gói). Mục chưa kiểm quyền bị loại, có ghi lý do.
  * Mục hỏng (thiếu trường, thiếu file, sai kiểu) bị loại, có ghi lý do; không ném lỗi.
  * ``get(id)`` với id lạ/không dùng được -> mascot mặc định; không có mascot nào -> None (overlay vẽ placeholder).
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

STATES = ("idle", "listening", "processing", "success", "warning", "error")
MANIFEST_VERSION = 1
_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_REQUIRED_TEXT = ("id", "display_name", "directory", "attribution", "license", "source")


def builtin_assets_dir() -> Path:
    return Path(str(resources.files("movetrace.desktop.mascot").joinpath("assets")))


@dataclass(frozen=True)
class MascotAsset:
    id: str
    display_name: str
    directory: Path
    states: dict[str, tuple[Path, ...]]
    attribution: str
    license: str
    source: str
    display_size: int = 112
    frame_ms: int = 450
    rights_verified: bool = False
    redistributable: bool = False

    def frames(self, state: str) -> tuple[Path, ...]:
        return self.states.get(state) or self.states["idle"]


@dataclass
class MascotRegistry:
    mascots: dict[str, MascotAsset] = field(default_factory=dict)
    default_id: str | None = None
    rejected: dict[str, str] = field(default_factory=dict)  # id (hoặc #chỉ số) -> lý do
    errors: list[str] = field(default_factory=list)

    def ids(self) -> list[str]:
        return list(self.mascots)

    def get(self, mascot_id: str | None) -> MascotAsset | None:
        if isinstance(mascot_id, str) and mascot_id in self.mascots:
            return self.mascots[mascot_id]
        if self.default_id in self.mascots:
            return self.mascots[self.default_id]
        return next(iter(self.mascots.values()), None)

    def resolve_id(self, mascot_id: str | None) -> str | None:
        a = self.get(mascot_id)
        return a.id if a else None


def _parse_entry(e, base: Path, require_rights: bool = True) -> MascotAsset:
    if not isinstance(e, dict):
        raise ValueError("mục không phải object")
    for k in _REQUIRED_TEXT:
        if not isinstance(e.get(k), str) or not e[k].strip():
            raise ValueError(f"thiếu/sai trường '{k}'")
    if not _ID.match(e["id"]):
        raise ValueError("id không hợp lệ")
    if require_rights and (e.get("rights_verified") is not True or e.get("redistributable") is not True):
        raise PermissionError("chưa xác minh quyền sử dụng/phân phối lại")
    d = (base / e["directory"]).resolve()
    if base.resolve() not in d.parents:
        raise ValueError("directory nằm ngoài thư mục asset")
    states_raw = e.get("states")
    if not isinstance(states_raw, dict) or not states_raw.get("idle"):
        raise ValueError("thiếu trạng thái 'idle'")
    states: dict[str, tuple[Path, ...]] = {}
    for st, files in states_raw.items():
        if st not in STATES:
            raise ValueError(f"trạng thái lạ '{st}'")
        if not isinstance(files, list) or not files or not all(isinstance(f, str) for f in files):
            raise ValueError(f"danh sách khung của '{st}' không hợp lệ")
        paths = []
        for f in files:
            p = (d / f).resolve()
            if d not in p.parents or p.suffix.lower() != ".png":
                raise ValueError(f"khung không hợp lệ '{f}'")
            if not p.is_file():
                raise FileNotFoundError(f"thiếu file '{f}'")
            paths.append(p)
        states[st] = tuple(paths)
    size, fms = e.get("display_size", 112), e.get("frame_ms", 450)
    if not isinstance(size, int) or not 32 <= size <= 512 or not isinstance(fms, int) or not 50 <= fms <= 10000:
        raise ValueError("display_size/frame_ms ngoài khoảng cho phép")
    return MascotAsset(id=e["id"], display_name=e["display_name"].strip(), directory=d, states=states,
                       attribution=e["attribution"], license=e["license"], source=e["source"],
                       display_size=size, frame_ms=fms, rights_verified=e.get("rights_verified") is True,
                       redistributable=e.get("redistributable") is True)


def load_registry(manifest_path: Path | None = None, require_rights: bool = True) -> MascotRegistry:
    """Đọc manifest; không bao giờ ném lỗi (lỗi ghi vào ``errors``/``rejected``)."""
    path = Path(manifest_path) if manifest_path else builtin_assets_dir() / "manifest.json"
    reg = MascotRegistry()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as ex:
        reg.errors.append(f"Không đọc được manifest mascot: {type(ex).__name__}")
        return reg
    if not isinstance(data, dict) or data.get("manifest_version") != MANIFEST_VERSION or not isinstance(data.get("mascots"), list):
        reg.errors.append("Manifest mascot sai định dạng hoặc phiên bản không hỗ trợ.")
        return reg
    for i, e in enumerate(data["mascots"]):
        key = e.get("id") if isinstance(e, dict) and isinstance(e.get("id"), str) else f"#{i}"
        try:
            a = _parse_entry(e, path.parent, require_rights)
        except (ValueError, PermissionError, FileNotFoundError, OSError) as ex:
            reg.rejected[key] = str(ex)
            continue
        if a.id in reg.mascots:
            reg.rejected[f"{a.id}#{i}"] = "id trùng"
            continue
        reg.mascots[a.id] = a
    d = data.get("default")
    reg.default_id = d if d in reg.mascots else next(iter(reg.mascots), None)
    return reg


def load_app_registry(local_manifest: Path | None = None) -> MascotRegistry:
    """Mascot cho app đang chạy: asset đi kèm + mascot cá nhân trong ``local_assets/`` (nếu có).

    ``local_assets/`` bị git bỏ qua và không được đóng gói nên không đòi cờ quyền phân phối. Mascot mặc định
    của thư mục này được ưu tiên. ``MOVETRACE_LOCAL_MASCOT=0`` để bỏ qua (test dùng).
    """
    reg = load_registry()
    path = Path(local_manifest) if local_manifest else builtin_assets_dir().parent / "local_assets" / "manifest.json"
    if path.is_file() and os.environ.get("MOVETRACE_LOCAL_MASCOT") != "0":
        local = load_registry(path, require_rights=False)
        reg.mascots.update(local.mascots)
        reg.rejected.update(local.rejected)
        reg.errors.extend(local.errors)
        reg.default_id = local.default_id or reg.default_id
    return reg


def distributable_manifest(manifest_path: Path | None = None) -> dict:
    """Manifest chỉ gồm mascot đã xác minh quyền và hợp lệ — dùng để đóng gói (packaging/movetrace-desktop.spec)."""
    reg = load_registry(manifest_path)
    out = []
    for a in reg.mascots.values():
        out.append({"id": a.id, "display_name": a.display_name, "directory": a.directory.name,
                    "display_size": a.display_size, "frame_ms": a.frame_ms,
                    "states": {k: [p.name for p in v] for k, v in a.states.items()},
                    "attribution": a.attribution, "license": a.license, "source": a.source,
                    "rights_verified": True, "redistributable": True})
    return {"manifest_version": MANIFEST_VERSION, "default": reg.default_id, "mascots": out}
