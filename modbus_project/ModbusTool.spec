# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path


project_root = Path(SPECPATH).resolve()
modbus_dir = project_root / "ModbusToDB"

a = Analysis(
    [str(modbus_dir / 'Modbus_Tool.py')],
    pathex=[str(modbus_dir.resolve())],
    binaries=[],
    datas=[
        (str(modbus_dir / 'alert_rules.yml'), '.'),
        (str(modbus_dir / 'local_modbus_config.json'), '.'),
        (str(modbus_dir / 'modbus_config.json'), '.'),
        (str(modbus_dir / 'modbus_config_tool'), 'modbus_config_tool'),
        (str(modbus_dir / 'modbus_collector'), 'modbus_collector'),
    ],
    hiddenimports=[
        # PyQt6
        'PyQt6',
        'PyQt6.QtWidgets',
        'PyQt6.QtCore',
        'PyQt6.QtGui',
        # TDengine
        'taos',
        # pymodbus
        'pymodbus',
        'pymodbus.client',
        # prometheus & psutil (optional)
        'prometheus_client',
        'psutil',
        # watchdog (optional)
        'watchdog',
        'watchdog.observers',
        'watchdog.events',
        # modbus_config_tool package
        'modbus_config_tool',
        'modbus_config_tool.main',
        'modbus_config_tool.constants',
        'modbus_config_tool.utils',
        'modbus_config_tool.core',
        'modbus_config_tool.dialogs',
        'modbus_config_tool.dialogs.accumulation',
        'modbus_config_tool.dialogs.batch_number',
        'modbus_config_tool.dialogs.calculation',
        'modbus_config_tool.dialogs.conversion',
        'modbus_config_tool.dialogs.deduplication',
        'modbus_config_tool.dialogs.global_dedup',
        'modbus_config_tool.dialogs.table_merger',
        'modbus_config_tool.widgets',
        'modbus_config_tool.widgets.device_info',
        'modbus_config_tool.widgets.register_table',
        'modbus_collector',
        'modbus_collector.main',
        'modbus_collector.config_watcher',
        'modbus_collector.database',
        'modbus_collector.modbus_client',
        'modbus_collector.utils',
        'modbus_collector.monitoring',
        'modbus_collector.monitoring.prometheus',
        'modbus_collector.monitoring.system_metrics',
        'modbus_collector.processing',
        'modbus_collector.processing.accumulation',
        'modbus_collector.processing.batch',
        'modbus_collector.processing.calculation',
        'modbus_collector.processing.conversion',
        'modbus_collector.processing.deduplication',
        'modbus_collector.processing.device_merger',
        'modbus_collector.processing.global_dedup',
        'modbus_collector.processing.table_merger',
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
    name='ModbusTool',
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
    icon=[str(modbus_dir / 'new_m_icon.ico')],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='ModbusTool',
)
