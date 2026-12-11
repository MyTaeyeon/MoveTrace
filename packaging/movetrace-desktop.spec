# PyInstaller spec — MoveTrace Desktop (onedir, windowed).
#
#   pip install -e .[desktop,vision] pyinstaller
#   pyinstaller --noconfirm --clean packaging/movetrace-desktop.spec
#   -> dist/MoveTrace/MoveTrace(.exe)
#
# Chỉ đóng gói mascot đã xác minh quyền (distributable_manifest); manifest gốc KHÔNG được chép nguyên.
# Không đóng gói model chessimg2pos (vẫn do thư viện tải từ GitHub release upstream, kiểm SHA-256, ở lần nhận diện đầu)
# và không đóng gói Stockfish (Web UI không gọi engine).
import json
import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).resolve().parent
import sys
sys.path.insert(0, str(ROOT))
from movetrace.desktop.mascot.assets import builtin_assets_dir, distributable_manifest  # noqa: E402

build_dir = Path(workpath) / "mascot_manifest"
build_dir.mkdir(parents=True, exist_ok=True)
manifest = distributable_manifest()
(build_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
ASSETS_DEST = "movetrace/desktop/mascot/assets"
datas = [(str(build_dir / "manifest.json"), ASSETS_DEST)]
for m in manifest["mascots"]:
    src = builtin_assets_dir() / m["directory"]
    names = sorted({f for frames in m["states"].values() for f in frames})
    datas += [(str(src / n), f"{ASSETS_DEST}/{m['directory']}") for n in names]

datas += [(str(p), "movetrace/ui/static") for p in sorted((ROOT / "movetrace/ui/static").iterdir()) if p.is_file()]
datas += [(str(p), "movetrace/desktop/resources") for p in sorted((ROOT / "movetrace/desktop/resources").iterdir())]
datas += collect_data_files("chessimg2pos")
datas += [(str(ROOT / "THIRD_PARTY_NOTICES.md"), ".")]

hiddenimports = collect_submodules("chessimg2pos") + ["movetrace.ui.recognition", "PIL.Image"]
# Mô-đun Qt không dùng: loại để giảm kích thước
excludes = ["PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.QtQuick3D", "PySide6.QtCharts", "PySide6.QtDataVisualization",
            "PySide6.QtMultimedia", "PySide6.QtBluetooth", "PySide6.QtSql", "PySide6.QtDesigner", "tkinter", "torch"]

a = Analysis([str(ROOT / "packaging" / "movetrace_desktop_launcher.py")], pathex=[str(ROOT)], datas=datas,
             hiddenimports=hiddenimports, excludes=excludes, noarchive=False)
pyz = PYZ(a.pure)
icon = str(ROOT / "movetrace/desktop/resources/app.ico")
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="MoveTrace", console=False, icon=icon,
          disable_windowed_traceback=False, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="MoveTrace", upx=False)
