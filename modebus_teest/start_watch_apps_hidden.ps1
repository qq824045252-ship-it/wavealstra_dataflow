$ErrorActionPreference = 'Stop'

$baseDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$watcher = Join-Path $baseDir 'watch_apps_user.ps1'

if (-not (Test-Path -LiteralPath $watcher)) {
    throw "File not found: $watcher"
}

Start-Process -FilePath 'powershell.exe' `
    -ArgumentList @(
        '-NoProfile',
        '-ExecutionPolicy', 'Bypass',
        '-WindowStyle', 'Hidden',
        '-File', "`"$watcher`""
    ) `
    -WindowStyle Hidden
