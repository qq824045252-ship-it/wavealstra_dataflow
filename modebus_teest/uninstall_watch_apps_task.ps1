$ErrorActionPreference = 'SilentlyContinue'

$baseDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$taskName = 'AppWatchdogUser'
$userPidFile = Join-Path $baseDir 'watch_apps_user.pid'
$cmdPidFile = Join-Path $baseDir 'watch_apps_cmd.pid'
$userLogFile = Join-Path (Join-Path $baseDir 'log') 'watch_apps_user.log'

try {
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false | Out-Null
}
catch {
}

foreach ($pidFile in @($userPidFile, $cmdPidFile)) {
    if (Test-Path -LiteralPath $pidFile) {
        $pidValue = Get-Content -LiteralPath $pidFile | Select-Object -First 1
        if ($pidValue) {
            Stop-Process -Id ([int]$pidValue) -Force -ErrorAction SilentlyContinue
        }
        Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
    }
}

try {
    if (Test-Path -LiteralPath $userLogFile) {
        $lastStartLine = Get-Content -LiteralPath $userLogFile |
            Where-Object { $_ -like '[*] User-session watchdog started.' } |
            Select-Object -Last 1

        if ($lastStartLine -match '^\[(?<ts>.+?)\] User-session watchdog started\.$') {
            $startedAt = [datetime]::ParseExact($Matches.ts, 'yyyy-MM-dd HH:mm:ss', $null)
            $currentSessionId = (Get-Process -Id $PID).SessionId

            Get-Process -Name powershell -ErrorAction SilentlyContinue |
                Where-Object {
                    $_.SessionId -eq $currentSessionId -and
                    $_.MainWindowTitle -eq '' -and
                    $_.StartTime -ge $startedAt.AddSeconds(-5) -and
                    $_.StartTime -le $startedAt.AddSeconds(5)
                } |
                ForEach-Object {
                    Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
                }
        }
    }
}
catch {
}

try {
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object {
            $_.Name -eq 'cmd.exe' -and
            $_.CommandLine -like '*watch_apps.cmd*' -and
            $_.CommandLine -like ('*' + $baseDir + '*')
        } |
        ForEach-Object {
            Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
        }
}
catch {
}

try {
    Get-Process -Name cmd -ErrorAction SilentlyContinue |
        Where-Object { $_.SessionId -eq (Get-Process -Id $PID).SessionId } |
        ForEach-Object {
            Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
        }
}
catch {
}

Write-Output ('Scheduled task "{0}" removed and watchdog processes stopped.' -f $taskName)
