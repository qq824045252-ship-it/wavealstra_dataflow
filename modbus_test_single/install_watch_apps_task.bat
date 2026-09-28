@echo off
setlocal EnableExtensions EnableDelayedExpansion

set "BASE_PATH=%~dp0"
if "!BASE_PATH:~-1!"=="\" set "BASE_PATH=!BASE_PATH:~0,-1!"

set "TASK_NAME=AppWatchdogUser"
set "LAUNCHER=%BASE_PATH%\start_watch_apps_hidden.ps1"

if not exist "%LAUNCHER%" (
    echo ERROR: File not found: "%LAUNCHER%"
    exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
    "$taskName = '%TASK_NAME%';" ^
    "$scriptPath = '%LAUNCHER%';" ^
    "$userId = $env:USERDOMAIN + '\' + $env:USERNAME;" ^
    "$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument ('-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""' + $scriptPath + '""');" ^
    "$trigger = New-ScheduledTaskTrigger -AtLogOn -User $userId;" ^
    "$principal = New-ScheduledTaskPrincipal -UserId $userId -LogonType Interactive -RunLevel Limited;" ^
    "Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue;" ^
    "Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Principal $principal -Description 'Hidden watchdog for FastAPIGUI and ModbusTool' -Force | Out-Null"

if errorlevel 1 (
    echo ERROR: Failed to create scheduled task "%TASK_NAME%".
    exit /b 1
)

schtasks /Run /TN "%TASK_NAME%" >nul 2>nul
if errorlevel 1 (
    echo WARNING: Scheduled task "%TASK_NAME%" was created, but failed to start immediately.
    echo You can run it manually with: schtasks /Run /TN "%TASK_NAME%"
    exit /b 0
)

echo Scheduled task "%TASK_NAME%" created.
echo Trigger: on user logon
echo Script: %LAUNCHER%
echo Task started immediately.
exit /b 0
