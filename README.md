# SubForge — Video Subtitling & Localization Studio

Free, open-source (**GPL v3**) Windows desktop application built with **Tauri v2 + React + Python (FastAPI) + FFmpeg**.

## Features

### Flow 1 — Burn-in SRT / ASS (Hardsubbing)
* Load any local video (`MP4`, `MKV`, `MOV`, `AVI`, `WebM`) and `.srt` / `.ass` subtitle file directly from disk.
* First-class support for **English, Chinese, Japanese, and Burmese (Myanmar)** including bundled **Noto Sans Myanmar** font shaping (`libass` + HarfBuzz) and automatic **Zawgyi → Unicode** detection & conversion.
* Live **Accurate FFmpeg Frame Preview** (`1:1` pixel verification before encoding).
* Hardware-accelerated encoding via **NVIDIA NVENC (`h264_nvenc`)**, Intel QSV, AMD AMF, with automatic `libx264` CPU fallback.

### Flow 2 — Extract Burned-in Subtitles → Translate → Cover & Re-burn
* Interactive draggable/resizable **Subtitle ROI Box** over the video player.
* **Hybrid Video OCR Pipeline:**
  * **RapidOCR (ONNX, offline):** Fast local OCR for English, Chinese, and Japanese.
  * **`pndaza/surya-ocr-burmese-8bit-GGUF` (offline via `llama-server`):** On-demand downloadable Burmese OCR with video-strip-to-document crop preprocessing.
  * **Contact-Sheet Vision OCR:** Gemini API, OpenRouter API, and local AI CLIs (**Codex CLI**, **Claude Code CLI**, **Gemini CLI**, **Antigravity / Custom CLI**).
* **Context-Aware Translation:** Chunked subtitle translation with sliding context window across Gemini API, OpenRouter API, and local AI CLIs.
* **Interactive Review Table + 1-Click Auto Mode:** Inspect original ROI crop thumbnails alongside OCR and translated text, edit inline, re-translate individual lines, export `.srt`, or run end-to-end in 1-Click Auto Mode.
* **Old Subtitle Cover-up Modes:** Solid/semi-transparent bar, ROI-only Gaussian blur, or Opaque ASS background box.

---

## Local Development

### Prerequisites
* Windows 10/11 with **Python 3.11+**, **Node.js 20+**, **Rust/Cargo**, and **FFmpeg** on PATH.

### Quick Start (Web/Browser Dev Mode)
```powershell
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1
```
Then open `http://127.0.0.1:1420`.

### Run Inside Tauri v2 Desktop Window
```powershell
cargo install tauri-cli --version "^2"
cd src-tauri
cargo tauri dev
```

### Run Automated Tests
```powershell
# Backend tests (includes live FFmpeg NVENC/libx264 & RapidOCR tests)
cmd /c "cd backend && .venv\Scripts\pytest.exe -v"

# Frontend typecheck, unit tests & production build
cmd /c "cd frontend && npm run typecheck && npm run test && npm run build"

# Tauri v2 Rust check
cmd /c "cd src-tauri && cargo check"
```

### Build Windows Installer (NSIS)
```powershell
powershell -ExecutionPolicy Bypass -File scripts\build-win.ps1
```

## License
GNU General Public License v3.0 or later ([LICENSE](LICENSE)).
