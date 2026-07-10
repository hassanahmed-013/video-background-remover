$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "Setting up Video Background Remover API..." -ForegroundColor Cyan

if (-not (Test-Path ".venv")) {
    Write-Host "Creating virtual environment..."
    python -m venv .venv
} else {
    Write-Host "Virtual environment already exists, skipping create."
}

Write-Host "Installing dependencies..."
& ".\.venv\Scripts\python.exe" -m pip install --upgrade pip
& ".\.venv\Scripts\pip.exe" install -r requirements.txt

Write-Host ""
Write-Host "Setup complete. Start the API with: npm run video-bg:api" -ForegroundColor Green
