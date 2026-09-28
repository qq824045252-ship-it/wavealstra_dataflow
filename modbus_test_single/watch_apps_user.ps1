$ErrorActionPreference = 'Stop'

$baseDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$logDir = Join-Path $baseDir 'log'
$logFile = Join-Path $logDir 'watch_apps_user.log'
$pidFile = Join-Path $baseDir 'watch_apps_user.pid'
$checkIntervalSeconds = 5
$mutexName = 'Local\ModbusDistWatchAppsUser'
$createdNew = $false
$mutex = New-Object System.Threading.Mutex($true, $mutexName, [ref]$createdNew)

if (-not $createdNew) {
    exit 0
}

if (-not (Test-Path -LiteralPath $logDir)) {
    New-Item -ItemType Directory -Path $logDir | Out-Null
}

$apps = @(
    @{
        Name = 'FastAPIGUI.exe'
        Path = Join-Path $baseDir 'FastAPIGUI\FastAPIGUI.exe'
        Dir  = Join-Path $baseDir 'FastAPIGUI'
    },
    @{
        Name = 'ModbusTool.exe'
        Path = Join-Path $baseDir 'ModbusTool\ModbusTool.exe'
        Dir  = Join-Path $baseDir 'ModbusTool'
    }
)

function Write-Log {
    param([string]$Message)
    $timestamp = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
    Add-Content -Path $logFile -Value "[$timestamp] $Message"
}

function Test-AppRunning {
    param(
        [string]$ProcessName,
        [string]$ExpectedPath
    )

    $name = [System.IO.Path]::GetFileNameWithoutExtension($ProcessName)
    $process = Get-Process -Name $name -ErrorAction SilentlyContinue |
        Where-Object { $_.SessionId -ne 0 -and $_.Path -eq $ExpectedPath } |
        Select-Object -First 1

    return $null -ne $process
}

function Start-App {
    param(
        [string]$AppPath,
        [string]$WorkingDirectory
    )

    Start-Process -FilePath $AppPath -WorkingDirectory $WorkingDirectory | Out-Null
}

Write-Log 'User-session watchdog started.'
Set-Content -Path $pidFile -Value $PID -Encoding ASCII

try {
    while ($true) {
        foreach ($app in $apps) {
            if (-not (Test-Path -LiteralPath $app.Path)) {
                Write-Log "ERROR: File not found - $($app.Path)"
                continue
            }

            if (-not (Test-AppRunning -ProcessName $app.Name -ExpectedPath $app.Path)) {
                Write-Log "Restarting $($app.Name)"
                try {
                    Start-App -AppPath $app.Path -WorkingDirectory $app.Dir
                }
                catch {
                    Write-Log "ERROR: Failed to start $($app.Name): $($_.Exception.Message)"
                }
            }
        }

        Start-Sleep -Seconds $checkIntervalSeconds
    }
}
finally {
    if (Test-Path -LiteralPath $pidFile) {
        Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
    }
    $mutex.ReleaseMutex() | Out-Null
    $mutex.Dispose()
}
