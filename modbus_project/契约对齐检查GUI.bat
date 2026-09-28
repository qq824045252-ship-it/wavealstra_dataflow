@echo off
setlocal
cd /d "%~dp0"
uv run python tools\contract_check_gui.py
if errorlevel 1 pause
exit /b %ERRORLEVEL%
