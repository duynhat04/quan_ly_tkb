<#
.SYNOPSIS
    Dừng môi trường phát triển: tắt cửa sổ backend/worker/frontend và tạm dừng CSDL.

.DESCRIPTION
    Dữ liệu CSDL vẫn được giữ nguyên (nằm trong volume Docker tkb_pgdata).
    Dùng -KeepDb nếu chỉ muốn tắt backend/worker/frontend, để CSDL tiếp tục chạy.

.EXAMPLE
    .\scripts\stop.ps1
.EXAMPLE
    .\scripts\stop.ps1 -KeepDb
#>
[CmdletBinding()]
param(
    [switch]$KeepDb
)

. (Join-Path $PSScriptRoot '_common.ps1')

Write-Step 'Tắt backend, worker bộ xếp TKB và frontend'
if (-not (Stop-DevProcesses)) {
    Write-Ok 'Không có tiến trình nào do dev.ps1 mở đang chạy'
}

if ($KeepDb) {
    Write-Ok 'Giữ CSDL tiếp tục chạy (-KeepDb)'
    exit 0
}

Write-Step 'Tạm dừng CSDL'
if (-not (Test-Command 'docker')) {
    Write-Warn 'Không tìm thấy docker, bỏ qua bước dừng CSDL'
    exit 0
}
if ((Invoke-Native docker @('info') -Quiet) -ne 0) {
    Write-Warn 'Docker Desktop không chạy, CSDL đã dừng sẵn'
    exit 0
}
if ((Invoke-Compose @('stop', 'db')) -ne 0) { Stop-WithError 'Không dừng được CSDL.' }
Write-Ok 'Đã dừng CSDL (dữ liệu vẫn được giữ)'
