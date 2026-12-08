# Demo giao diện web trên laptop Windows: server + webcam + trình duyệt.
#   .\start_demo.ps1                  webcam mặc định
#   .\start_demo.ps1 -CameraIndex 1   webcam khác
# Mặc định dùng Python 3.12 trong .venv của thư mục này, hoặc ..\..\Server_Yanshe\.venv nếu chưa có.
param([int]$CameraIndex = 0, [int]$Port = 8090, [string]$Frame = "portrait", [string]$Rotate = "cw", [string]$Scanner = "v11", [string]$Python = "")
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not $Python) {
    $Python = @(".venv\Scripts\python.exe", "..\..\Server_Yanshe\.venv\Scripts\python.exe") |
        Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $Python) { throw "Không tìm thấy Python 3.12 có MediaPipe. Xem README.md mục Cài đặt." }
New-Item -ItemType Directory -Force logs | Out-Null

& $Python -m server.tools.create_client_config --server-ip 127.0.0.1 --web --camera-index $CameraIndex --port $Port --frame $Frame --rotate $Rotate
$server = Start-Process $Python "-m server --port $Port --scanner $Scanner --llm assist" -PassThru -NoNewWindow `
    -RedirectStandardOutput logs\demo_server.out -RedirectStandardError logs\demo_server.err
try {
    Write-Host "Đang chờ server (MediaPipe và model mất vài giây)..."
    $ready = $false
    for ($i = 0; $i -lt 90 -and -not $ready; $i++) {
        if ($server.HasExited) { throw "Server dừng. Xem logs\demo_server.err" }
        try { $ready = (Invoke-WebRequest "http://127.0.0.1:$Port/v1/health" -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200 }
        catch { Start-Sleep 1 }
    }
    if (-not $ready) { throw "Server không sẵn sàng sau 90 giây" }
    $camera = Start-Process $Python "-m yanshee_client --no-ui --config dist\private\config.web.json" -PassThru `
        -NoNewWindow -RedirectStandardOutput logs\demo_camera.out -RedirectStandardError logs\demo_camera.err
    Start-Process "http://127.0.0.1:$Port/"
    Write-Host "Đang chạy: http://127.0.0.1:$Port/  (Ctrl+C để dừng)"
    Write-Host "Chạm/bấm vào trang một lần để trình duyệt cho phát tiếng."
    Wait-Process -Id $server.Id
}
finally {
    foreach ($p in @($camera, $server)) { if ($p -and -not $p.HasExited) { Stop-Process -Id $p.Id -Force } }
}
