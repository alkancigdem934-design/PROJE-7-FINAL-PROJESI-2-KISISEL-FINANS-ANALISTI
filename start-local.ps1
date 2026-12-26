# AI Finance Agent — Tek Komutla Lokal Başlatıcı (%100 Ücretsiz)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $Root "services\ai-backend"
$WebDir = Join-Path $Root "apps\web"

Write-Host "==================================================" -ForegroundColor Cyan
Write-Host " AI Finance Agent — Lokal Başlatma (%100 Ücretsiz)" -ForegroundColor Cyan
Write-Host "==================================================" -ForegroundColor Cyan

# Sanal ortamı OneDrive dışı güvenli bir yerel önbellekte tut (kilitlenmeyi önler)
$LocalVenv = Join-Path $env:LOCALAPPDATA "ai-finance-agent\venv"
$env:UV_PROJECT_ENVIRONMENT = $LocalVenv

Write-Host "[1/3] Python backend bağımlılıkları hazırlanıyor ($LocalVenv)..." -ForegroundColor Yellow
Push-Location $BackendDir
uv sync
Pop-Location

Write-Host "[2/3] FastAPI Backend başlatılıyor (http://127.0.0.1:8000)..." -ForegroundColor Green
Start-Process powershell -ArgumentList @(
    "-NoExit",
    "-Command",
    "`$env:UV_PROJECT_ENVIRONMENT='$LocalVenv'; Set-Location -LiteralPath '$BackendDir'; uv run uvicorn app.main:app --host 127.0.0.1 --port 8000"
)

Write-Host "[3/3] Next.js Web Uygulaması başlatılıyor (http://localhost:3000)..." -ForegroundColor Green
Start-Process powershell -ArgumentList @(
    "-NoExit",
    "-Command",
    "Set-Location -LiteralPath '$WebDir'; pnpm.cmd dev -p 3000"
)

Write-Host ""
Write-Host "Hazır! Birkaç saniye içinde tarayıcınızda açın:" -ForegroundColor Cyan
Write-Host "  Web Arayüzü : http://localhost:3000" -ForegroundColor White
Write-Host "  API Swagger : http://127.0.0.1:8000/docs" -ForegroundColor White
