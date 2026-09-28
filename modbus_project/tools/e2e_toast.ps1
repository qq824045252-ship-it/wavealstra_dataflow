# 端到端验证：启动打包版 VirtualPet -> 触发告警 -> 截屏右上角确认 Toast 出现
$ErrorActionPreference = 'Continue'
$exe = 'C:\Users/user\Documents\user\modbus_project\dist\VirtualPet\VirtualPet.exe'
$shot = 'C:\Users/user\Documents\user\modbus_project\_ui_shots\toast_e2e.png'

# 清理旧截图
if (Test-Path $shot) { Remove-Item $shot -Force }

$p = Start-Process -FilePath $exe -WorkingDirectory (Split-Path $exe) -PassThru
Write-Host "[START] VirtualPet PID=$($p.Id)"
Start-Sleep -Seconds 5

$p.Refresh()
if ($p.HasExited) {
    Write-Host "[FAIL] exited early code=$($p.ExitCode)"
    exit 1
}
Write-Host "[OK] still running, taking screenshot (toast window)..."
Start-Sleep -Seconds 2

# 截屏（全屏，右上角区域即可）
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$bounds = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$bmp = New-Object System.Drawing.Bitmap($bounds.Width, $bounds.Height)
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
$bmp.Save($shot, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose()
Write-Host "[SHOT] saved: $shot"

# 关闭
if (-not $p.HasExited) {
    if (-not $p.CloseMainWindow()) { Stop-Process -Id $p.Id -Force }
    Start-Sleep -Seconds 2
    $p.Refresh()
    if (-not $p.HasExited) { Stop-Process -Id $p.Id -Force }
    Write-Host "[CLOSED]"
}
exit 0
