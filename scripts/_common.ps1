# Hàm dùng chung cho các script trong thư mục scripts/. Không chạy trực tiếp file này.
# Tương thích Windows PowerShell 5.1 và PowerShell 7.

$ErrorActionPreference = 'Stop'

$script:RootDir = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$script:BackendDir = Join-Path $RootDir 'backend'
$script:FrontendDir = Join-Path $RootDir 'frontend'
$script:DevStateDir = Join-Path $RootDir '.dev'
$script:PidFile = Join-Path $DevStateDir 'pids.json'
$script:ComposeFile = Join-Path $RootDir 'docker-compose.yml'
$script:DbContainer = 'tkb-db'

function Write-Step([string]$Message) { Write-Host "`n==> $Message" -ForegroundColor Cyan }
function Write-Ok([string]$Message) { Write-Host "    [OK] $Message" -ForegroundColor Green }
function Write-Warn([string]$Message) { Write-Host "    [!] $Message" -ForegroundColor Yellow }

function Stop-WithError([string]$Message) {
    Write-Host "`n[LỖI] $Message" -ForegroundColor Red
    exit 1
}

# Chạy chương trình bên ngoài, trả về mã thoát.
# Tạm đặt ErrorActionPreference = Continue vì PowerShell 5.1 coi dòng in ra stderr là lỗi.
function Invoke-Native {
    param(
        [Parameter(Mandatory)][string]$FilePath,
        [string[]]$Arguments = @(),
        [switch]$Quiet
    )
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        if ($Quiet) {
            & $FilePath @Arguments *> $null
        } else {
            & $FilePath @Arguments | Out-Host
        }
        return $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previous
    }
}

function Test-Command([string]$Name) {
    return [bool](Get-Command $Name -ErrorAction SilentlyContinue)
}

function Assert-Tools {
    $hints = @{
        'uv'     = 'winget install --id astral-sh.uv -e'
        'pnpm'   = 'npm install -g pnpm'
        'docker' = 'winget install -e --id Docker.DockerDesktop  (cần WSL2: wsl --install)'
    }
    $missing = @()
    foreach ($tool in 'uv', 'pnpm', 'docker') {
        if (Test-Command $tool) { Write-Ok "Có $tool" } else { $missing += $tool }
    }
    if ($missing.Count -gt 0) {
        foreach ($tool in $missing) {
            Write-Host "    Thiếu $tool. Cài bằng: $($hints[$tool])" -ForegroundColor Red
        }
        Stop-WithError 'Cài các công cụ còn thiếu, mở lại PowerShell rồi chạy lại. Xem docs/van-hanh.md.'
    }
}

function Assert-DockerRunning {
    if ((Invoke-Native docker @('info') -Quiet) -ne 0) {
        Stop-WithError 'Docker Desktop chưa chạy. Mở Docker Desktop, đợi biểu tượng cá voi báo "running" rồi chạy lại.'
    }
    Write-Ok 'Docker đang chạy'
}

# Đọc file .env thành bảng tra cứu (bỏ dòng trống và dòng chú thích #)
function Read-DotEnv {
    $envFile = Join-Path $RootDir '.env'
    $values = @{}
    if (-not (Test-Path $envFile)) { return $values }
    foreach ($line in [IO.File]::ReadAllLines($envFile)) {
        $trimmed = $line.Trim()
        if ($trimmed -eq '' -or $trimmed.StartsWith('#')) { continue }
        $index = $trimmed.IndexOf('=')
        if ($index -lt 1) { continue }
        $values[$trimmed.Substring(0, $index).Trim()] = $trimmed.Substring($index + 1).Trim()
    }
    return $values
}

function Get-EnvValue([hashtable]$Values, [string]$Name, [string]$Default) {
    if ($Values.ContainsKey($Name) -and $Values[$Name]) { return $Values[$Name] }
    return $Default
}

# Tạo .env từ .env.example nếu chưa có; thay CHANGE_ME bằng chuỗi ngẫu nhiên
function Initialize-DotEnv {
    $envFile = Join-Path $RootDir '.env'
    $example = Join-Path $RootDir '.env.example'
    if (Test-Path $envFile) {
        if ((Get-Content $envFile -Raw) -match 'CHANGE_ME') {
            Write-Warn '.env vẫn còn CHANGE_ME (mật khẩu mặc định). Nên đổi trước khi dùng thật.'
        } else {
            Write-Ok 'Đã có file .env'
        }
        return
    }
    $bytes = New-Object byte[] 18
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($bytes)
    $rng.Dispose()
    $password = -join ($bytes | ForEach-Object { $_.ToString('x2') })
    $content = [IO.File]::ReadAllText($example).Replace('CHANGE_ME', $password)
    [IO.File]::WriteAllText($envFile, $content, (New-Object System.Text.UTF8Encoding($false)))
    Write-Ok 'Đã tạo file .env với mật khẩu CSDL ngẫu nhiên (file này không đưa lên git)'
}

function Invoke-Compose([string[]]$Arguments) {
    $all = @('compose', '-f', $ComposeFile, '--project-directory', $RootDir) + $Arguments
    return Invoke-Native docker $all
}

function Wait-DbHealthy([int]$TimeoutSeconds = 90) {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        $previous = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        $state = (& docker inspect -f '{{.State.Health.Status}}' $DbContainer 2>$null)
        $ErrorActionPreference = $previous
        if ($state -eq 'healthy') { Write-Ok 'PostgreSQL sẵn sàng'; return }
        Start-Sleep -Seconds 2
    }
    Stop-WithError "PostgreSQL chưa sẵn sàng sau $TimeoutSeconds giây. Xem log: docker logs $DbContainer"
}

function Start-Database {
    if ((Invoke-Compose @('up', '-d', 'db')) -ne 0) {
        Stop-WithError 'Không bật được CSDL. Có thể cổng 5432 đang bị chương trình khác dùng (đổi POSTGRES_PORT trong .env).'
    }
    Wait-DbHealthy
}

function Invoke-Migrations {
    Push-Location $BackendDir
    try {
        if ((Invoke-Native uv @('sync')) -ne 0) { Stop-WithError 'uv sync thất bại (cài thư viện backend).' }
        if ((Invoke-Native uv @('run', 'alembic', 'upgrade', 'head')) -ne 0) {
            Stop-WithError 'Chạy migration CSDL thất bại.'
        }
        Write-Ok 'CSDL đã cập nhật lược đồ mới nhất'
    } finally {
        Pop-Location
    }
}

function Test-PortInUse([int]$Port) {
    $listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    return [bool]$listener
}

function Test-ProcessAlive([int]$ProcessId) {
    return [bool](Get-Process -Id $ProcessId -ErrorAction SilentlyContinue)
}

# Mở một cửa sổ PowerShell mới chạy lệnh; dùng -EncodedCommand để tránh lỗi dấu nháy, đường dẫn
function Start-DevWindow([string]$Title, [string]$WorkingDir, [string]$Command) {
    $script = "`$Host.UI.RawUI.WindowTitle = '$Title'; Set-Location -LiteralPath '$($WorkingDir.Replace("'", "''"))'; $Command"
    $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($script))
    return Start-Process -FilePath 'powershell.exe' `
        -ArgumentList @('-NoExit', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-EncodedCommand', $encoded) `
        -WorkingDirectory $WorkingDir -PassThru
}

function Stop-DevProcesses {
    if (-not (Test-Path $PidFile)) { return $false }
    $state = Get-Content $PidFile -Raw | ConvertFrom-Json
    foreach ($entry in @($state.processes)) {
        if (Test-ProcessAlive $entry.pid) {
            # /T: tắt cả tiến trình con (uvicorn, node...)
            Invoke-Native taskkill @('/PID', "$($entry.pid)", '/T', '/F') -Quiet | Out-Null
            Write-Ok "Đã tắt $($entry.name) (PID $($entry.pid))"
        }
    }
    Remove-Item $PidFile -Force
    return $true
}
