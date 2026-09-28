@echo off
setlocal EnableExtensions

set "BASE_PATH=%~dp0"
if "%BASE_PATH:~-1%"=="\" set "BASE_PATH=%BASE_PATH:~0,-1%"
set "SCRIPT=%BASE_PATH%\uninstall_watch_apps_task.ps1"

if not exist "%SCRIPT%" (
    echo File not found: "%SCRIPT%"
    exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT%"

if errorlevel 1 (
    echo Failed to uninstall watchdog task.
    exit /b 1
)

exit /b 0
