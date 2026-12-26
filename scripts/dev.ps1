# Launch SubForge in local development mode (FastAPI backend + React/Vite UI)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

Write-Host "Starting SubForge FastAPI backend on http://127.0.0.1:8765 ..." -ForegroundColor Cyan
$Backend = Start-Process -FilePath "$Root\backend\.venv\Scripts\python.exe" `
    -ArgumentList "run_server.py", "--host", "127.0.0.1", "--port", "8765", "--reload" `
    -WorkingDirectory "$Root\backend" `
    -PassThru

try {
    Write-Host "Starting SubForge React/Vite frontend on http://127.0.0.1:1420 ..." -ForegroundColor Green
    Push-Location "$Root\frontend"
    npm run dev
}
finally {
    Pop-Location -ErrorAction SilentlyContinue
    if ($Backend -and -not $Backend.HasExited) {
        Write-Host "Stopping SubForge backend (PID $($Backend.Id))..." -ForegroundColor Yellow
        taskkill /F /T /PID $Backend.Id | Out-Null
    }
}
