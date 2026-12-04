<#
.SYNOPSIS
    XÓA TOÀN BỘ dữ liệu CSDL phát triển và tạo lại từ đầu.

.DESCRIPTION
    Xóa container và volume Docker tkb_pgdata, bật lại PostgreSQL rồi chạy migration.
    Chỉ dùng cho máy phát triển. Không dùng trên máy chủ thật.
    Mật khẩu CSDL trong .env được giữ nguyên.

.EXAMPLE
    .\scripts\reset-db.ps1
.EXAMPLE
    .\scripts\reset-db.ps1 -Force   # không hỏi xác nhận
#>
[CmdletBinding()]
param(
    [switch]$Force
)

. (Join-Path $PSScriptRoot '_common.ps1')

if (-not $Force) {
    Write-Host 'CẢNH BÁO: toàn bộ dữ liệu trong CSDL phát triển sẽ bị xóa vĩnh viễn.' -ForegroundColor Yellow
    $answer = Read-Host 'Gõ XOA (chữ in hoa) để tiếp tục'
    if ($answer -cne 'XOA') {
        Write-Host 'Đã hủy, không có gì bị xóa.'
        exit 0
    }
}

Write-Step 'Kiểm tra công cụ'
Assert-Tools
Assert-DockerRunning
Initialize-DotEnv

Write-Step 'Xóa container và dữ liệu CSDL'
if ((Invoke-Compose @('down', '-v')) -ne 0) { Stop-WithError 'Không xóa được CSDL.' }
Write-Ok 'Đã xóa'

Write-Step 'Tạo lại CSDL'
Start-Database
Invoke-Migrations

Write-Host "`nĐã reset CSDL xong." -ForegroundColor Green
