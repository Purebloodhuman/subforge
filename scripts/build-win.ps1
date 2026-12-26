# Build SubForge Windows release package (PyInstaller backend + FFmpeg + Vite UI + Tauri v2 NSIS installer)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$ResourcesDir = "$Root\src-tauri\resources"

Write-Host "=== 1. Ensuring PyInstaller is installed in backend/.venv ===" -ForegroundColor Cyan
uv pip install --python "$Root\backend\.venv\Scripts\python.exe" pyinstaller

Write-Host "=== 2. Building Python FastAPI sidecar (subforge-engine.exe) ===" -ForegroundColor Cyan
Push-Location "$Root\backend"
& "$Root\backend\.venv\Scripts\pyinstaller.exe" `
    --noconfirm `
    --onedir `
    --name subforge-engine `
    --collect-all rapidocr_onnxruntime `
    --collect-all onnxruntime `
    run_server.py
Pop-Location

Write-Host "=== 3. Staging resources (backend, bundled FFmpeg GPL v3, bundled fonts) ===" -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path "$ResourcesDir\backend" | Out-Null
New-Item -ItemType Directory -Force -Path "$ResourcesDir\bin" | Out-Null
New-Item -ItemType Directory -Force -Path "$ResourcesDir\assets\fonts" | Out-Null

Copy-Item -Recurse -Force "$Root\backend\dist\subforge-engine\*" "$ResourcesDir\backend\"
Copy-Item -Recurse -Force "$Root\assets\fonts\*" "$ResourcesDir\assets\fonts\"

$Ffmpeg = (Get-Command ffmpeg -ErrorAction SilentlyContinue).Source
$Ffprobe = (Get-Command ffprobe -ErrorAction SilentlyContinue).Source
if ($Ffmpeg) { Copy-Item -Force $Ffmpeg "$ResourcesDir\bin\ffmpeg.exe" }
if ($Ffprobe) { Copy-Item -Force $Ffprobe "$ResourcesDir\bin\ffprobe.exe" }

Write-Host "=== 4. Building React/Vite frontend ===" -ForegroundColor Cyan
Push-Location "$Root\frontend"
npm run build
Pop-Location

Write-Host "=== 5. Building Tauri v2 Windows NSIS installer ===" -ForegroundColor Green
Push-Location "$Root\src-tauri"
cargo tauri build
Pop-Location

Write-Host "Build complete! Check src-tauri\target\release\bundle\nsis\" -ForegroundColor Green
