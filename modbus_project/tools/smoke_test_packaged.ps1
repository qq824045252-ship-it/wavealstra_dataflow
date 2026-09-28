# 打包产物冒烟测试 v2：一次性启动全部 4 个 exe -> 统一等待 -> 检查存活 -> 自动关闭
# 注意：测试期间请勿手动关闭弹出的窗口，脚本会自行关闭
$ErrorActionPreference = 'Continue'
$root = 'C:\Users/user\Documents\user\modbus_project'
$apps = @(
    @{ Name = 'FastAPIGUI';     Exe = "$root\dist\FastAPIGUI\FastAPIGUI.exe" },
    @{ Name = 'ModbusTool';     Exe = "$root\dist\ModbusTool\ModbusTool.exe" },
    @{ Name = 'ModbusSimulator'; Exe = "$root\dist\ModbusSimulator\ModbusSimulator.exe" },
    @{ Name = 'VirtualPet';     Exe = "$root\dist\VirtualPet\VirtualPet.exe" }
)

$procs = @()
foreach ($app in $apps) {
    if (-not (Test-Path $app.Exe)) {
        Write-Host "[FAIL] exe not found: $($app.Exe)" -ForegroundColor Red
        continue
    }
    $p = Start-Process -FilePath $app.Exe -WorkingDirectory (Split-Path $app.Exe) -PassThru
    $procs += @{ Name = $app.Name; Proc = $p }
    Write-Host "[START] $($app.Name) PID=$($p.Id)"
}

Write-Host ""
Write-Host "Waiting 20 seconds for all apps to initialize..." -ForegroundColor Yellow
Start-Sleep -Seconds 20

$allOk = $true
foreach ($item in $procs) {
    $p = $item.Proc
    $p.Refresh()
    if ($p.HasExited) {
        Write-Host "[FAIL] $($item.Name) exited early, code=$($p.ExitCode)" -ForegroundColor Red
        $allOk = $false
    } else {
        Write-Host "[OK] $($item.Name) still running, PID=$($p.Id), mem=$([math]::Round($p.WorkingSet64/1MB,1))MB" -ForegroundColor Green
    }
}

# 自动关闭所有
Write-Host ""
Write-Host "Closing all apps..." -ForegroundColor Yellow
foreach ($item in $procs) {
    $p = $item.Proc
    $p.Refresh()
    if (-not $p.HasExited) {
        if (-not $p.CloseMainWindow()) {
            Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
        } else {
            Start-Sleep -Seconds 2
            $p.Refresh()
            if (-not $p.HasExited) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue }
        }
        Write-Host "[CLOSED] $($item.Name)"
    }
}

Write-Host ""
if ($allOk) {
    Write-Host "========== ALL TESTS PASSED ==========" -ForegroundColor Green
} else {
    Write-Host "========== SOME TESTS FAILED ==========" -ForegroundColor Red
}
exit $(if ($allOk) { 0 } else { 1 })
