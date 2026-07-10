$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$ffmpegLink = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Links"
if (Test-Path $ffmpegLink) {
    $env:Path = "$ffmpegLink;$env:Path"
}

if (-not (Test-Path ".\.venv\Scripts\uvicorn.exe")) {    Write-Host "API not set up yet. Run: npm run video-bg:setup" -ForegroundColor Yellow
    exit 1
}

function Test-ApiHealth {
    try {
        $response = Invoke-WebRequest -Uri "http://localhost:8000/health" -UseBasicParsing -TimeoutSec 2
        return $response.StatusCode -eq 200
    } catch {
        return $false
    }
}

if (Test-ApiHealth) {
    Write-Host "API is already running at http://localhost:8000" -ForegroundColor Green
    Write-Host "Refresh your browser tool page. No need to start again." -ForegroundColor Green
    exit 0
}

$portUsers = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if ($portUsers) {
    $pids = $portUsers.OwningProcess | Sort-Object -Unique
    Write-Host "Port 8000 is blocked by stale process(es): $($pids -join ', ')" -ForegroundColor Yellow
    Write-Host "Clearing port 8000..." -ForegroundColor Cyan
    foreach ($processId in $pids) {
        Stop-Process -Id $processId -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Seconds 2
}

Write-Host "Starting API at http://localhost:8000 ..." -ForegroundColor Cyan
Write-Host "Keep this window open while using the tool." -ForegroundColor Gray
Write-Host ""
Write-Host "TIP: Always run npm commands from your project folder:" -ForegroundColor Gray
Write-Host "  cd C:\Users\Hp\OneDrive\Desktop\Alliance\allianctech" -ForegroundColor Gray
Write-Host ""
& ".\.venv\Scripts\uvicorn.exe" main:app --host 127.0.0.1 --port 8000
