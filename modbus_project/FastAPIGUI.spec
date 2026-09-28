# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules


project_root = Path(SPECPATH).resolve()
fastapi_dir = project_root / "Fastapi"

datas = []
for name in (
    "db_query_config.json",
    "report_config.json",
    "report_config_backup.json",
    "data_analysis_config.json",
):
    path = fastapi_dir / name
    if path.exists():
        datas.append((str(path), "."))

threshold_dir = fastapi_dir / "threshold_configs"
if threshold_dir.exists():
    for file_path in threshold_dir.rglob("*"):
        if file_path.is_file():
            target_dir = Path("threshold_configs") / file_path.relative_to(threshold_dir).parent
            datas.append((str(file_path), str(target_dir)))

hiddenimports = [
    # PyQt6
    "PyQt6",
    "PyQt6.QtWidgets",
    "PyQt6.QtCore",
    "PyQt6.QtGui",
    # FastAPI & related
    "fastapi",
    "uvicorn",
    "starlette",
    "pydantic",
    # HTTP & requests
    "requests",
    # Database
    "taos",
    # PDF generation
    "reportlab",
    "fpdf2",
    "PIL",
    # Data processing
    "pandas",
    "numpy",
    "openpyxl",
    # Scheduling
    "apscheduler",
    # Async
    "anyio",
    # Timezone
    "pytz",
    "tzlocal",
    "dateutil",
    # Auth
    "jwt",
    # Local modules
    "run_fastapi",
    "fastapi_process",
]

for package in ("api", "models", "services", "config_tool", "report_config_tool"):
    hiddenimports.extend(collect_submodules(package))

hiddenimports = sorted(set(hiddenimports))


a = Analysis(
    [str(fastapi_dir / "fastapi_gui.py")],
    pathex=[str(fastapi_dir.resolve())],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="FastAPIGUI",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=[str(fastapi_dir / "f_icon.ico")],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="FastAPIGUI",
)
