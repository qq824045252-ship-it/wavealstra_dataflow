@echo off
setlocal
cd /d "%~dp0"
echo ========================================
echo  System Contract Check (read-only)
echo ========================================
echo.
uv run python tools\check_system_contract.py -v
set ERR=%ERRORLEVEL%
echo.
if %ERR% NEQ 0 (
    echo [FAIL] Found ERROR items. Fix configs before deploy.
) else (
    echo [OK] No ERROR. Review WARN if any.
)
echo.
echo Markdown report: tools\reports\contract_check_*.md
echo.
pause
exit /b %ERR%
