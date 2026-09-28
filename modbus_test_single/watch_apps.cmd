@echo off
setlocal EnableExtensions

title App Watchdog

set "BASE_DIR=%~dp0"
if "%BASE_DIR:~-1%"=="\" set "BASE_DIR=%BASE_DIR:~0,-1%"

for /f %%C in ('tasklist /v /fi "imagename eq cmd.exe" ^| find /I /C "App Watchdog"') do set "WATCHDOG_COUNT=%%C"
if not defined WATCHDOG_COUNT set "WATCHDOG_COUNT=0"
if %WATCHDOG_COUNT% GTR 1 (
    echo Another watchdog instance is already running.
    exit /b 0
)

set "APP1_NAME=FastAPIGUI.exe"
set "APP1_PATH=%BASE_DIR%\FastAPIGUI\FastAPIGUI.exe"
set "APP1_DIR=%BASE_DIR%\FastAPIGUI"

set "APP2_NAME=ModbusTool.exe"
set "APP2_PATH=%BASE_DIR%\ModbusTool\ModbusTool.exe"
set "APP2_DIR=%BASE_DIR%\ModbusTool"

set "CHECK_INTERVAL=5"
set /A "WAIT_COUNT=CHECK_INTERVAL+1"
set "LOG_DIR=%BASE_DIR%\log"
set "LOG_FILE=%LOG_DIR%\watch_apps.log"
set "PID_FILE=%BASE_DIR%\watch_apps_cmd.pid"

if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"

echo [%date% %time%] Watchdog started.>>"%LOG_FILE%"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
    "$p = Get-CimInstance Win32_Process -Filter ""ProcessId=$PID"" -ErrorAction SilentlyContinue;" ^
    "if ($p) { [System.IO.File]::WriteAllText('%PID_FILE%', [string]$p.ParentProcessId, [System.Text.Encoding]::ASCII) }" >nul 2>nul
echo Watchdog started. Checking every %CHECK_INTERVAL% seconds.
echo Log file: "%LOG_FILE%"
echo Press Ctrl+C to stop.
echo.

:loop
call :ensure_running "%APP1_NAME%" "%APP1_PATH%" "%APP1_DIR%"
call :ensure_running "%APP2_NAME%" "%APP2_PATH%" "%APP2_DIR%"
ping 127.0.0.1 -n %WAIT_COUNT% >nul
goto loop

:ensure_running
set "APP_NAME=%~1"
set "APP_PATH=%~2"
set "APP_DIR=%~3"

if not exist "%APP_PATH%" (
    echo [%date% %time%] ERROR: File not found - %APP_PATH%>>"%LOG_FILE%"
    echo ERROR: File not found - %APP_PATH%
    goto :eof
)

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
    "$name=[System.IO.Path]::GetFileNameWithoutExtension('%APP_NAME%');" ^
    "$path='%APP_PATH%';" ^
    "$found=Get-Process -Name $name -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $path } | Select-Object -First 1;" ^
    "if ($found) { exit 0 } else { exit 1 }" >nul 2>nul
if errorlevel 1 (
    echo [%date% %time%] Restarting %APP_NAME%>>"%LOG_FILE%"
    powershell -NoProfile -ExecutionPolicy Bypass -Command ^
        "Start-Process -FilePath '%APP_PATH%' -WorkingDirectory '%APP_DIR%'" >nul 2>nul
)

goto :eof
