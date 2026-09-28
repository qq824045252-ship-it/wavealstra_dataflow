@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === P5 Catalog: export + validate ===
uv run python tools/catalog_tool.py export
if errorlevel 1 exit /b 1
uv run python tools/catalog_tool.py validate
echo.
echo dry-run sync:
uv run python tools/catalog_tool.py sync
echo.
echo 写回需手动: uv run python tools/catalog_tool.py sync --apply
pause
