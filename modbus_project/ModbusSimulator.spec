# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path


project_root = Path(SPECPATH).resolve()
analog_dir = project_root / "analog_data"

a = Analysis(
    [str(analog_dir / 'Modbus_Simulator.py')],
    pathex=[str(analog_dir.resolve())],
    binaries=[],
    datas=[
        (str(analog_dir / 'modbus_config.json'), 'analog_data'),
        (str(analog_dir / 'modbus_simulator_core.py'), 'analog_data'),
    ],
    hiddenimports=[
        # PyQt6
        'PyQt6',
        'PyQt6.QtWidgets',
        'PyQt6.QtCore',
        'PyQt6.QtGui',
        # pymodbus
        'pymodbus',
        'pymodbus.datastore',
        'pymodbus.server',
        'pymodbus.client',
        # watchdog (optional)
        'watchdog',
        'watchdog.observers',
        'watchdog.events',
    ],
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
    name='ModbusSimulator',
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
    icon=[str(analog_dir / 'robot_icon.ico')],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='ModbusSimulator',
)
