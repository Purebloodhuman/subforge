# SubForge — Video Subtitling & Localization Desktop App Plan

## Goal Description

Build **SubForge**, a free, open-source (**GPL v3**) **Windows Desktop Application** for video hardsubbing and burned-in subtitle localization, designed for personal workflows and zero-server-cost public distribution.

SubForge supports two primary workflows across **English, Chinese, Japanese, and Burmese (Myanmar)**:

1. **Flow 1 — Hardsub / Burn-in SRT:** Load a local video and `.srt`/`.ass` subtitle file, customize typography and layout with live frame preview (including proper Unicode Burmese & CJK script shaping and automatic Zawgyi → Unicode conversion), and encode subtitles permanently into the video via bundled `FFmpeg` (with automatic NVIDIA NVENC GPU acceleration and CPU fallback).
2. **Flow 2 — Burned-in Subtitle Extraction, Translation & Overlay:** Load a video with hardcoded subtitles, draw a Subtitle Region (ROI) box on the preview player, extract timestamped cues via a **Hybrid Video OCR** pipeline (**RapidOCR** offline for EN/ZH/JA, **`pndaza/surya-ocr-burmese-8bit-GGUF`** offline via `llama-server` for Burmese, plus **Vision LLM OCR** via Gemini/OpenRouter APIs and local **Codex / Claude Code / Gemini / Antigravity CLIs**), translate cues via the same pluggable API & local CLI providers, review and edit lines in an interactive table (or run **1-Click Auto Mode**), cover the original burned-in subtitles (solid/semi-transparent bar, ROI Gaussian blur, or opaque ASS box), and burn the translated subtitles on top.

### Confirmed Decisions & Local Environment
* **App Name & License:** `SubForge` — released under **GPL v3** (allows bundling `ffmpeg.exe` / `ffprobe.exe` directly for zero-setup Windows installation).
* **Desktop Shell:** **Tauri v2** (uses Windows Edge **WebView2** for native H.264/AAC MP4 `<video>` playback, low RAM, smaller NSIS/MSI installer, and a thin ~150-line Rust shell managing the Python sidecar & native file dialogs).
* **Verified Dev Environment:** Windows (`c:\Users\kmin3\Desktop\Antigravity\video_encoder`), Python `3.13.5`, Node.js `v24.13.0`, Rust/Cargo installed, FFmpeg `9.1-full_build` (`libass`, `drawbox`, `boxblur`, `h264_nvenc`), **NVIDIA RTX 4050 Laptop GPU**, `codex` CLI on PATH.

---

## Architecture Overview

```mermaid
flowchart TD
    subgraph Desktop["Tauri v2 Desktop App (Windows WebView2)"]
        UI["React + Vite + Tailwind UI (Native MP4 Playback)"]
        Rust["Thin Rust Shell (Sidecar Lifecycle, Native Dialogs, Auth Token)"]
    end

    subgraph Engine["Local Python Backend (FastAPI on 127.0.0.1)"]
        API["REST API + SSE Progress Stream"]
        Jobs["Async Job Queue & Process Manager"]
        SubSvc["Subtitle Engine (SRT/ASS + Zawgyi->Unicode + Bundled Fonts)"]
        FFmpegSvc["FFmpeg Service (Bundled GPL v3 + NVENC/CPU + Cover-up)"]
        OCRSvc["Hybrid Video OCR (OpenCV ROI + Preprocessor + Merger)"]
        TransSvc["Translation Registry (Chunked Context-Aware Batching)"]
    end

    subgraph LocalModels["Offline Local Engines (On-Demand Model Download)"]
        Rapid["RapidOCR ONNX (EN / ZH / JA)"]
        Surya["llama-server + surya-ocr-burmese-8bit-GGUF (Burmese)"]
    end

    subgraph Providers["Pluggable Cloud APIs & Local CLIs (Translation + Vision OCR)"]
        Gemini["Gemini API (Text + Vision)"]
        OpenRouter["OpenRouter API (Text + Vision)"]
        CLIs["Local CLIs (Codex / Claude Code / Gemini / Antigravity Custom)"]
    end

    UI <-->|"Tauri IPC"| Rust
    UI <-->|"HTTP + SSE"| API
    Rust -->|"Spawns & Cleans Up"| API
    API --> Jobs
    Jobs --> SubSvc
    Jobs --> FFmpegSvc
    Jobs --> OCRSvc
    Jobs --> TransSvc
    OCRSvc --> Rapid
    OCRSvc --> Surya
    OCRSvc -.->|"Vision Fallback / Stylized"| Gemini
    OCRSvc -.->|"Vision Fallback"| OpenRouter
    OCRSvc -.->|"CLI Vision OCR"| CLIs
    TransSvc --> Gemini
    TransSvc --> OpenRouter
    TransSvc --> CLIs
```

### Key Architectural Principles
* **Zero Upload Overhead:** Tauri native file dialogs (`tauri-plugin-dialog`) and drag-and-drop events pass real Windows file paths directly to the local FastAPI engine; FFmpeg and OpenCV read/write straight on disk.
* **Local Security:** Tauri picks an ephemeral port on `127.0.0.1`, generates a random per-launch `X-App-Token`, and injects it into both the spawned Python backend and the WebView frontend. API keys are stored encrypted using Windows DPAPI (`keyring`).
* **On-Demand Model Downloads:** To keep the public Windows installer lean (~260–400 MB with FFmpeg + Python), OCR weights (`RapidOCR` ONNX models and `pndaza/surya-ocr-burmese-8bit-GGUF` + `mmproj` + `llama-server` binary) download on demand with a progress bar into `%LOCALAPPDATA%\SubForge\models\` when first used.
* **Clean Process Termination:** Cancelling a job or closing SubForge terminates the entire child process tree (`ffmpeg.exe`, `llama-server.exe`, Python backend) cleanly on Windows with zero orphan processes.

---

## Proposed Changes

### 1. Repository & Monorepo Layout

Create the project inside `c:\Users\kmin3\Desktop\Antigravity\video_encoder`:

```text
video_encoder/
├── LICENSE                          # GNU GPL v3
├── plan.md                          # Project plan (workspace copy)
├── assets/
│   └── fonts/                       # Bundled Noto Sans Myanmar, Noto Sans SC/JP, Inter
├── backend/                         # Python 3.13 FastAPI engine
│   ├── pyproject.toml
│   ├── app/
│   │   ├── main.py                  # FastAPI entrypoint, token auth middleware, lifespan
│   │   ├── config.py                # Paths, settings, FFmpeg/GPU/CLI auto-detection
│   │   ├── models/
│   │   │   └── schemas.py           # Pydantic models (jobs, styles, ROI, cues, providers)
│   │   ├── api/
│   │   │   ├── routes_media.py      # Probe video, serve local video stream, FFmpeg preview
│   │   │   ├── routes_flow1.py      # Flow 1 burn-in job endpoints
│   │   │   ├── routes_flow2.py      # Flow 2 OCR, translate, review, cover+burn endpoints
│   │   │   ├── routes_jobs.py       # SSE progress stream, status, cancel
│   │   │   ├── routes_models.py     # Download/status/manage RapidOCR & Surya Burmese GGUF
│   │   │   └── routes_settings.py   # Provider config, CLI detection, test connection
│   │   └── services/
│   │       ├── job_manager.py       # Async task queue + SSE broadcaster + PID cleanup
│   │       ├── ffmpeg_service.py    # Probe, preview, NVENC/CPU detect, burn-in & cover-up
│   │       ├── subtitle_service.py  # SRT/ASS parser, Zawgyi->Unicode, styled ASS generator
│   │       ├── model_manager.py     # Hugging Face downloader for Surya Burmese GGUF & llama.cpp
│   │       ├── ocr/
│   │       │   ├── frame_sampler.py # OpenCV ROI crop + SSIM/edge-diff change detection
│   │       │   ├── preprocessor.py  # Subtitle strip binarization/cleanup for Surya book model
│   │       │   ├── rapid_ocr.py     # Offline ONNX OCR for EN / ZH / JA
│   │       │   ├── surya_gguf.py    # Offline Burmese OCR via llama-server + surya-ocr-burmese-8bit-GGUF
│   │       │   ├── vision_ocr.py    # Contact-sheet Vision OCR (Gemini, OpenRouter, Local CLIs)
│   │       │   └── merger.py        # Fuzzy dedup + timestamp stabilization
│   │       └── translation/
│   │           ├── base.py          # Abstract TranslatorProvider + chunked context batching
│   │           ├── gemini_api.py    # Gemini API adapter (Text + Vision)
│   │           ├── openrouter_api.py# OpenRouter API adapter (Text + Vision)
│   │           └── cli_providers.py # Codex, Claude Code, Gemini CLI, Antigravity/Custom CLI
│   └── tests/
├── frontend/                        # React 19 + Vite + TypeScript + Tailwind CSS
│   ├── package.json
│   └── src/
│       ├── api/client.ts            # Typed REST + SSE client with Tauri backend bootstrap
│       ├── components/
│       │   ├── VideoPreviewCanvas.tsx   # Native MP4 scrubber + FFmpeg accurate frame preview + ROI box
│       │   ├── StyleEditorPanel.tsx     # Font, size, color, outline, Burmese/CJK presets
│       │   ├── CoverUpControls.tsx      # Solid bar / ROI Blur / Opaque ASS box + live preview
│       │   ├── SubtitleReviewTable.tsx  # Editable OCR + translation grid w/ crop thumbnails
│       │   ├── JobProgressBar.tsx       # Live stage, FPS, ETA, cancel button
│       │   └── SettingsModal.tsx        # Providers, API keys, CLI paths, model downloads, GPU
│       └── pages/
│           ├── Flow1HardsubPage.tsx
│           └── Flow2TranslatePage.tsx
├── src-tauri/                       # Tauri v2 Windows desktop shell (~150 lines of Rust)
│   ├── Cargo.toml
│   ├── tauri.conf.json              # Window config, sidecar binary, bundled FFmpeg/fonts, NSIS
│   └── src/
│       ├── main.rs                  # Windows subsystem entrypoint
│       └── lib.rs                   # Sidecar launcher, port/token IPC, Job Object cleanup
└── scripts/
    ├── dev.ps1                      # Runs FastAPI + Vite + Tauri dev together
    └── build-win.ps1                # Builds PyInstaller backend + Vite + Tauri NSIS/Portable
```

---

### 2. Backend Core — Subtitle & FFmpeg Service (`backend/app/services/`)

#### [NEW] `subtitle_service.py`
* Parses `.srt` and `.ass` files with automatic encoding detection (`UTF-8`, `UTF-8-BOM`, `GBK`, `Shift-JIS`).
* **Burmese Zawgyi Handling:** Detects Zawgyi-encoded Myanmar text and converts it to Unicode automatically (with a UI indicator badge + toggle) so `libass`/HarfBuzz shapes stacked consonants and vowel signs accurately with zero tofu boxes (`□□□`).
* **Styled `.ass` Generation:** Generates an `.ass` file matched to the video's exact `PlayResX` / `PlayResY`, supporting font family, font size, primary/outline/shadow colors, outline width, alignment, vertical margin, and opaque background box (`BorderStyle=3`).
* **Bundled Default Fonts (`assets/fonts/`):**
  * Burmese (`my`): `Noto Sans Myanmar`
  * Chinese (`zh`): `Noto Sans SC`
  * Japanese (`ja`): `Noto Sans JP`
  * English (`en`): `Inter` / `Noto Sans`

#### [NEW] `ffmpeg_service.py`
* **Hardware Encoder Auto-Detection:** Probes encoders at startup in priority order: `h264_nvenc` → `h264_qsv` → `h264_amf` → `libx264` (CPU), with quality presets (Fast / Balanced / High Quality) and manual override in Settings.
* **Safe Windows Filter Path Escaping:**
  ```python
  def escape_ffmpeg_filter_path(path: Path) -> str:
      # C:\Users\foo\sub.ass -> C\:/Users/foo/sub.ass
      posix = path.resolve().as_posix()
      return posix.replace(":", r"\:").replace("'", r"\'")
  ```
* **Flow 1 Filter Graph:**
  ```text
  ass='<escaped_ass_path>':fontsdir='<escaped_fonts_dir>'
  ```
* **Flow 2 Cover-up + Re-burn Filter Graphs** (using ROI pixel box `x, y, w, h`):
  * **Solid / Semi-transparent Bar:**
    ```text
    drawbox=x={x}:y={y}:w={w}:h={h}:color={hex}@{opacity}:t=fill,ass='{ass}':fontsdir='{fonts}'
    ```
  * **ROI Gaussian Blur (blurs only inside the subtitle box):**
    ```text
    [0:v]split=2[base][roi];
    [roi]crop={w}:{h}:{x}:{y},boxblur={blur_radius}:1[blurred];
    [base][blurred]overlay={x}:{y},ass='{ass}':fontsdir='{fonts}'[outv]
    ```
  * **Opaque Subtitle Background Box:** `.ass` `BorderStyle=3` with configurable alpha positioned over the ROI so the mask appears only while a subtitle cue is active.
* **Accurate Single-Frame Preview:** Runs `ffmpeg -ss <ts> -i <video> -vf <filter> -frames:v 1` (~100–250 ms) so users inspect pixel-exact Burmese/CJK shaping and cover-up appearance before encoding.
* **Live Progress Streaming:** Parses `-progress pipe:1 -nostats` to emit percentage, encoding FPS, and ETA over SSE.

---

### 3. Flow 2 — Hybrid Video OCR Pipeline (`backend/app/services/ocr/`)

#### [NEW] `frame_sampler.py`
* Samples video frames via `OpenCV` at configurable FPS (default `2.5 fps`, adjustable `1–5 fps`) cropped strictly to the user-drawn ROI rectangle `(x, y, w, h)`.
* Computes edge-mask / SSIM frame differences to skip unchanged frames (cutting OCR work by ~90–95%) and detect blank intervals (`end_time`).
* Saves small JPEG crop thumbnails per candidate cue for visual verification in the Review Table.

#### [NEW] `rapid_ocr.py` (Default Offline OCR — EN / ZH / JA)
* Runs `rapidocr-onnxruntime` (CUDA on RTX 4050 or CPU fallback) with `ch` (handles Chinese + English) and `japan` models. Fast (~10–50 ms/crop), 100% offline.

#### [NEW] `surya_gguf.py` & `preprocessor.py` (Default Offline OCR — Burmese)
* Uses **`pndaza/surya-ocr-burmese-8bit-GGUF`** (~0.7B VLM: `.gguf` + `mmproj`) hosted locally via `llama-server` on `127.0.0.1` (CUDA GPU offload on RTX 4050, automatic CPU fallback).
* Managed on demand: `llama-server` starts only while a Burmese OCR job is running and shuts down automatically after idle timeout to free VRAM/RAM.
* **Subtitle Crop Preprocessor (`preprocessor.py`):** Because `surya-ocr-burmese` was fine-tuned on dark-text-on-white-paper book scans, we offer an automatic (and toggleable) crop preprocessor that upscales the subtitle strip, isolates bright subtitle glyphs against moving backgrounds via luminance/edge thresholding, inverts to dark-on-white, and adds clean white padding—dramatically boosting Burmese video subtitle accuracy.
* **Model Manager (`model_manager.py`):** One-click download of `pndaza/surya-ocr-burmese-8bit-GGUF` (model + `mmproj`) and Windows `llama.cpp` server binary from official releases into `%LOCALAPPDATA%\SubForge\models\`.

#### [NEW] `vision_ocr.py` (Fallback & Stylized-Font Vision OCR — API + Local CLIs)
* Supports **Gemini Vision API**, **OpenRouter Vision API**, and **Local CLI Vision Adapters** (**Codex CLI**, **Claude Code CLI**, **Gemini CLI**, **Antigravity / Custom CLI**).
* **Contact-Sheet Batching:** Stitches up to **12 cropped subtitle strips** vertically with clear numeric markers (`[1]`, `[2]`, ...) into a single PNG image:
  * Cloud APIs receive the base64 contact-sheet PNG and return strict JSON `{"1": "text", "2": ""}`.
  * Local CLIs receive the saved local PNG path (e.g., `codex exec --image "<sheet_path>" --skip-git-repo-check -`, `claude -p` referencing the local PNG path, or custom `{image_path}` template) and return the same strict JSON map.
* Cuts Vision calls by >10x and handles heavily stylized fonts or noisy backgrounds where offline OCR struggles.

#### [NEW] `merger.py`
* Normalizes whitespace/punctuation, merges consecutive crops with similarity ≥ 0.85 (`rapidfuzz`), drops sub-`0.25s` micro-flickers, and produces clean timestamped `SubtitleCue` records.

---

### 4. Pluggable Translation Engine (`backend/app/services/translation/`)

#### [NEW] `base.py`
* Unified async `TranslatorProvider` interface (`translate_batch`, `ocr_contact_sheet`, `test_connection`).
* **Context-Aware Chunked Batching:** Sends batches of **30 subtitle cues** with **3 preceding cues** as read-only context so pronouns, register, and Burmese/Japanese/Chinese honorifics remain consistent across chunks. Validates returned cue IDs and auto-retries missing/malformed lines.

#### [NEW] `gemini_api.py`, `openrouter_api.py`, & `cli_providers.py`
* **Gemini API (`google-genai`):** Structured JSON output (`response_mime_type="application/json"`), configurable model (default `gemini-2.5-flash`), supports both translation and Vision OCR.
* **OpenRouter API (`httpx`):** OpenAI-compatible client supporting any OpenRouter text/vision model (including free-tier models) with HTTP 429 retry/backoff.
* **Local CLI Providers (Windows UTF-8 subprocess execution + timeout + live "Test Provider" check):**
  * **Codex CLI:** `codex exec --skip-git-repo-check -` (and `--image <path>` for Vision OCR).
  * **Claude Code CLI:** `claude -p --output-format json`.
  * **Gemini CLI:** `gemini -p`.
  * **Antigravity / Custom CLI:** User-configurable command template supporting stdin, `{prompt_file}`, and `{image_path}` placeholders so any installed local agent works seamlessly.

---

### 5. Frontend UI (`frontend/src/`)

Built with **React 19 + Vite + TypeScript + Tailwind CSS**:

* **Navigation:** `Flow 1: Burn-in SRT` | `Flow 2: Extract & Translate` | `Settings` (Providers, Models, GPU, Fonts).
* **`VideoPreviewCanvas.tsx`:**
  * Native WebView2 `<video>` playback for smooth MP4 scrubbing (with automatic FFmpeg frame-seeking fallback for `.mkv`/`.avi`/unsupported codecs).
  * Interactive drag-and-resize **ROI Subtitle Box** overlay with quick presets (`Bottom 15%`, `Bottom 20%`).
  * **"Render Accurate Frame Preview"** button displaying the real FFmpeg `libass` + cover-up output frame so Burmese/CJK rendering is verified 1:1 before encoding.
* **`Flow2TranslatePage.tsx`:**
  * **Step 1 — Setup:** Pick video, draw ROI box, choose source/target language (`en`, `zh`, `ja`, `my`), choose OCR engine (`Auto`, `RapidOCR`, `Surya Burmese GGUF`, `Vision API / Local CLI`), choose translation provider, toggle **"1-Click Auto Mode"**.
  * **Step 2 — Extract & Translate:** Live SSE progress bar (`Sampling → OCR → Translating`) with Cancel button.
  * **Step 3 — Interactive Review (`SubtitleReviewTable.tsx`):** Displays `#`, `Timecode`, `Crop Thumbnail`, editable `Original OCR`, editable `Translation`, single-row re-translate, `.srt` export/import, plus `CoverUpControls` and `StyleEditorPanel`.
  * **Step 4 — Encode & Export:** Live FFmpeg FPS/ETA progress bar + "Open Output Folder" button.

---

### 6. Tauri v2 Desktop Shell & Windows Packaging (`src-tauri/`)

#### [NEW] `src-tauri/src/lib.rs` & `tauri.conf.json`
* ~150 lines of Rust using official Tauri v2 plugins (`tauri-plugin-dialog`, `tauri-plugin-opener`, `tauri-plugin-shell`).
* On launch: binds a free localhost port, creates a random session token, spawns the bundled PyInstaller FastAPI sidecar (`subforge-engine.exe`), attaches it to a **Windows Job Object** (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`) so Windows guarantees the Python backend, `ffmpeg.exe`, and `llama-server.exe` terminate immediately even if the app crashes or is killed.
* Exposes minimal Tauri commands (`get_backend_config`, `pick_video_file`, `pick_srt_file`, `pick_save_path`, `reveal_in_explorer`).
* **Bundling (`scripts/build-win.ps1`):**
  1. Builds `backend/` with `PyInstaller` (`onedir`) + bundles `ffmpeg.exe`, `ffprobe.exe`, and `assets/fonts/`.
  2. Builds `frontend/` with `vite build`.
  3. Builds `src-tauri/` with `tauri build` producing a Windows **NSIS installer (`.exe`)** and portable folder under **GPL v3**.

---

## Phased Implementation Roadmap

1. **Phase 1 — Foundation & Flow 1 (Burn-in SRT MVP):**
   * Scaffold `backend/`, `frontend/`, `assets/fonts/`, `LICENSE` (GPL v3).
   * Implement `subtitle_service.py` (SRT/ASS + Zawgyi→Unicode + Noto Sans Myanmar/CJK), `ffmpeg_service.py` (NVENC/CPU + Windows path escaping + accurate frame preview), `job_manager.py`, and Flow 1 React UI.
2. **Phase 2 — Flow 2 Hybrid Video OCR Engine:**
   * Implement ROI box selector in `VideoPreviewCanvas.tsx`.
   * Implement `frame_sampler.py`, `rapid_ocr.py` (EN/ZH/JA), `preprocessor.py` + `surya_gguf.py` + `model_manager.py` (offline Burmese via `llama-server`), `vision_ocr.py` (contact-sheet API + CLI Vision OCR), and `merger.py`.
3. **Phase 3 — Translation Providers & Interactive Review UI:**
   * Implement `gemini_api.py`, `openrouter_api.py`, `cli_providers.py` (Codex, Claude Code, Gemini CLI, Antigravity/Custom CLI), Settings UI with live provider testing, `SubtitleReviewTable.tsx`, and **1-Click Auto Mode**.
4. **Phase 4 — Cover-up Masking & End-to-End Flow 2 Encoding:**
   * Implement Solid/Semi-transparent Bar, ROI Gaussian Blur, and Opaque ASS Box cover-up filter graphs, live cover-up frame preview, and full Flow 2 export.
5. **Phase 5 — Tauri v2 Desktop Shell & Windows Packaging:**
   * Add `src-tauri/` (~150 lines of Rust with Windows Job Object sidecar cleanup, native dialogs, WebView2 MP4 playback), build PyInstaller + Tauri NSIS installer, and run end-to-end packaging QA.

---

## Verification Plan

### Automated Tests
* **Backend (`pytest`):**
  ```powershell
  cmd /c "cd backend && pytest -v"
  ```
  * Unit tests for SRT/ASS parsing, Zawgyi → Unicode Burmese conversion, styled ASS generation, Windows FFmpeg filter path escaping, subtitle crop preprocessing, and OCR cue merging.
  * Synthetic FFmpeg integration tests (`ffmpeg -f lavfi -i testsrc2=...`) verifying Flow 1 burn-in (`h264_nvenc` + `libx264`), Flow 2 ROI frame sampling + RapidOCR extraction, and all 3 cover-up filter graphs (`drawbox`, `boxblur`, opaque `.ass`).
  * Mocked tests for Gemini API, OpenRouter API, `surya_gguf` OpenAI-compatible Vision calls, and all CLI adapters (plus an opt-in live smoke test against the installed `codex` CLI).
* **Frontend (`vitest` + typecheck + build):**
  ```powershell
  cmd /c "cd frontend && npm run typecheck && npm run test && npm run build"
  ```
* **Tauri Shell (`cargo check`):**
  ```powershell
  cmd /c "cd src-tauri && cargo check"
  ```

### Manual Verification
1. **Flow 1 Visual Check:** Burn in English, Chinese, Japanese, and **Burmese (Unicode + Zawgyi `.srt`)** onto a sample MP4; verify zero broken boxes (`□□□`) or detached vowel marks in both Live Preview and final exported MP4.
2. **Flow 2 Burmese & CJK OCR:** Test offline `RapidOCR` on Chinese/Japanese clips, offline `surya-ocr-burmese-8bit-GGUF` (with crop preprocessor on/off) on a Burmese subtitled clip, and Vision CLI/API fallback (`codex` / Gemini / OpenRouter).
3. **Flow 2 Review & Cover-up:** Verify crop thumbnails in Review Table, edit a line, test Solid Bar / ROI Blur / Opaque ASS Box previews, and test both Interactive Mode and 1-Click Auto Mode.
4. **Tauri v2 Packaging QA (Phase 5):** Install/run the built Windows `.exe`, verify smooth WebView2 H.264 MP4 scrubbing, cancel an active encode mid-way, close the app, and confirm via Task Manager that zero orphan `subforge-engine.exe` / `ffmpeg.exe` / `llama-server.exe` processes remain.
