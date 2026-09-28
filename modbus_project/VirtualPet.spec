# -*- mode: python ; coding: utf-8 -*-
"""运维宠物（ops_pet）打包规格。"""

from pathlib import Path

project_root = Path(SPECPATH).resolve()
ops_dir = project_root / "ops_pet"
assets_dir = ops_dir / "assets" / "pixel_cat"

a = Analysis(
    [str(project_root / "ops_pet_entry.py")],
    pathex=[str(project_root)],
    binaries=[],
    datas=[
        # 默认配置：打进 _internal，启动后也可改 exe 旁的 pet_config.json
        (str(ops_dir / "pet_config.json"), "."),
        (str(assets_dir), "ops_pet/assets/pixel_cat"),
        (str(ops_dir / "docs" / "AIOPS事件清单.md"), "ops_pet/docs"),
    ],
    hiddenimports=[
        "PyQt6",
        "PyQt6.QtWidgets",
        "PyQt6.QtCore",
        "PyQt6.QtGui",
        "psutil",
        "ops_pet",
        "ops_pet.main",
        "ops_pet.config",
        "ops_pet.models",
        "ops_pet.probes",
        "ops_pet.log_probe",
        "ops_pet.log_ingest",
        "ops_pet.lifecycle",
        "ops_pet.state_machine",
        "ops_pet.stats_store",
        "ops_pet.ai_diag_export",
        "ops_pet.pet_ui",
        "ops_pet.pet_draw",
        "ops_pet.toast",
        "sqlite3",
        "zoneinfo",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

_icon = ops_dir / "assets" / "pixel_cat" / "virtual_pet.ico"

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="VirtualPet",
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
    icon=[str(_icon)] if _icon.is_file() else None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="VirtualPet",
)
