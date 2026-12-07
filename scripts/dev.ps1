<#
.SYNOPSIS
    Chạy toàn bộ môi trường phát triển bằng một lệnh.

.DESCRIPTION
    1. Kiểm tra công cụ (uv, pnpm, Docker) và Docker Desktop đang chạy.
    2. Tạo file .env lần đầu (mật khẩu CSDL ngẫu nhiên).
    3. Bật PostgreSQL trong Docker, đợi sẵn sàng.
    4. Cài thư viện backend, chạy migration CSDL.
    5. Cài thư viện frontend.
    6. Mở 3 cửa sổ: backend (cổng 8000), worker bộ xếp TKB và frontend (cổng 5173),
       rồi mở trình duyệt.

    Dừng: .\scripts\stop.ps1

.EXAMPLE
    .\scripts\dev.ps1
.EXAMPLE
    .\scripts\dev.ps1 -NoBrowser
.EXAMPLE
    .\scripts\dev.ps1 -Lan
    Cho điện thoại cùng mạng Wi-Fi mở được trang web (để thử quét mã QR lớp).
#>
[CmdletBinding()]
param(
    [switch]$NoBrowser,
    [switch]$Lan
)

. (Join-Path $PSScriptRoot '_common.ps1')

Write-Host 'Hệ thống TKB – Trường TH&THCS Điềm He: khởi động môi trường phát triển' -ForegroundColor White

Write-Step 'Kiểm tra công cụ'
Assert-Tools
Assert-DockerRunning

Write-Step 'Kiểm tra cấu hình .env'
Initialize-DotEnv
$envValues = Read-DotEnv
$backendPort = [int](Get-EnvValue $envValues 'BACKEND_PORT' '8000')
$frontendPort = [int](Get-EnvValue $envValues 'FRONTEND_PORT' '5173')

Write-Step 'Kiểm tra cổng'
if (Test-Path $PidFile) {
    $previous = Get-Content $PidFile -Raw | ConvertFrom-Json
    $alive = @($previous.processes | Where-Object { Test-ProcessAlive $_.pid })
    if ($alive.Count -gt 0) {
        Stop-WithError 'Môi trường phát triển đang chạy. Chạy .\scripts\stop.ps1 trước rồi chạy lại.'
    }
    Remove-Item $PidFile -Force
}
foreach ($port in $backendPort, $frontendPort) {
    if (Test-PortInUse $port) {
        Stop-WithError "Cổng $port đang bị chương trình khác dùng. Tắt chương trình đó hoặc đổi cổng trong .env."
    }
}
Write-Ok "Cổng $backendPort và $frontendPort còn trống"

Write-Step 'Bật CSDL PostgreSQL (Docker)'
Start-Database

Write-Step 'Backend: cài thư viện và cập nhật CSDL'
Invoke-Migrations

Write-Step 'Frontend: cài thư viện'
Push-Location $FrontendDir
try {
    if ((Invoke-Native pnpm @('install')) -ne 0) { Stop-WithError 'pnpm install thất bại.' }
    Write-Ok 'Đã cài thư viện frontend'
} finally {
    Pop-Location
}

Write-Step 'Mở cửa sổ backend, worker bộ xếp TKB và frontend'
$backend = Start-DevWindow "TKB - Backend :$backendPort" $BackendDir `
    "uv run uvicorn app.main:app --reload --host 127.0.0.1 --port $backendPort"
# Worker chạy bộ xếp TKB ở tiến trình riêng (không có worker thì lượt xếp đứng ở "Đang chờ")
$worker = Start-DevWindow 'TKB - Worker xep TKB' $BackendDir 'uv run python -m app.worker'
$frontendCommand = if ($Lan) { 'pnpm dev --host' } else { 'pnpm dev' }
$frontend = Start-DevWindow "TKB - Frontend :$frontendPort" $FrontendDir $frontendCommand

New-Item -ItemType Directory -Force -Path $DevStateDir | Out-Null
@{
    startedAt = (Get-Date).ToString('o')
    processes = @(
        @{ name = 'backend'; pid = $backend.Id },
        @{ name = 'worker'; pid = $worker.Id },
        @{ name = 'frontend'; pid = $frontend.Id }
    )
} | ConvertTo-Json -Depth 3 | Set-Content -Path $PidFile -Encoding UTF8

Write-Step 'Đợi backend và frontend sẵn sàng'
$healthUrl = "http://127.0.0.1:$backendPort/health"
$deadline = (Get-Date).AddSeconds(60)
$backendReady = $false
$dbOk = $false
while ((Get-Date) -lt $deadline) {
    try {
        $health = Invoke-RestMethod -Uri $healthUrl -TimeoutSec 5
        $backendReady = $true
        $dbOk = ($health.database.status -eq 'ok')
        break
    } catch {
        # Có phản hồi HTTP (vd 503) nghĩa là backend đã chạy nhưng CSDL lỗi
        if ($_.Exception.Response) { $backendReady = $true; break }
        Start-Sleep -Seconds 2
    }
}
if (-not $backendReady) {
    Stop-WithError 'Backend chưa chạy sau 60 giây. Xem thông báo lỗi trong cửa sổ "TKB - Backend".'
}
if ($dbOk) {
    Write-Ok "Backend chạy, phiên bản $($health.version), Kết nối CSDL: OK"
} else {
    Write-Warn 'Backend chạy nhưng KHÔNG kết nối được CSDL. Kiểm tra Docker và DATABASE_URL trong .env.'
}

$deadline = (Get-Date).AddSeconds(60)
while ((Get-Date) -lt $deadline -and -not (Test-PortInUse $frontendPort)) { Start-Sleep -Seconds 1 }
if (-not (Test-PortInUse $frontendPort)) {
    Stop-WithError 'Frontend chưa chạy sau 60 giây. Xem thông báo lỗi trong cửa sổ "TKB - Frontend".'
}
Write-Ok 'Frontend chạy'
if (Test-ProcessAlive $worker.Id) {
    Write-Ok 'Worker bộ xếp TKB chạy'
} else {
    Write-Warn 'Worker bộ xếp TKB đã tắt. Xem lỗi trong cửa sổ "TKB - Worker xep TKB".'
}

$appUrl = "http://localhost:$frontendPort"
Write-Host ''
Write-Host '================ ĐÃ SẴN SÀNG ================' -ForegroundColor Green
Write-Host "  Trang web:      $appUrl"
Write-Host "  API backend:    http://127.0.0.1:$backendPort/health"
Write-Host "  Tài liệu API:   http://127.0.0.1:$backendPort/docs"
Write-Host '  Bộ xếp TKB:     cửa sổ "TKB - Worker xep TKB" (đừng đóng khi đang xếp)'
if ($Lan) {
    # Địa chỉ trong mạng nội bộ: điện thoại cùng Wi-Fi mở địa chỉ này; mã QR in ra cũng dùng địa chỉ này
    $lanIps = @(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' -and $_.PrefixOrigin -ne 'WellKnown' } |
        Select-Object -ExpandProperty IPAddress)
    foreach ($ip in $lanIps) { Write-Host "  Trong mạng LAN: http://${ip}:$frontendPort" }
    Write-Host '  (Mở trang quản trị bằng địa chỉ LAN để mã QR in ra dùng được trên điện thoại.)'
}
Write-Host '  Dừng tất cả:    .\scripts\stop.ps1'
Write-Host '=============================================' -ForegroundColor Green

if (-not $NoBrowser) { Start-Process $appUrl }
