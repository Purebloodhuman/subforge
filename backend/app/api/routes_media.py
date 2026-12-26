"""Media probing, local video streaming, thumbnail serving, FFmpeg preview, and SRT parsing routes."""

from __future__ import annotations

import asyncio
import mimetypes
import os
import subprocess
import sys
import uuid
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel

from app.config import get_sessions_dir
from app.models.schemas import (
    MediaProbeRequest,
    MediaProbeResponse,
    ParseSubtitleRequest,
    ParseSubtitleResponse,
    PreviewFrameRequest,
)
from app.services.ffmpeg_service import probe_video, render_preview_frame
from app.services.subtitle_service import parse_subtitle_file

router = APIRouter(prefix="/api/media", tags=["media"])


@router.post("/probe", response_model=MediaProbeResponse)
def api_probe_video(req: MediaProbeRequest) -> MediaProbeResponse:
    try:
        return probe_video(req.video_path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/parse-subtitle", response_model=ParseSubtitleResponse)
def api_parse_subtitle(req: ParseSubtitleRequest) -> ParseSubtitleResponse:
    try:
        cues, encoding, zg_det, zg_conv = parse_subtitle_file(
            req.srt_path,
            auto_convert_zawgyi=req.auto_convert_zawgyi,
        )
        return ParseSubtitleResponse(
            srt_path=req.srt_path,
            cue_count=len(cues),
            detected_encoding=encoding,
            zawgyi_detected=zg_det,
            zawgyi_converted=zg_conv,
            cues=cues,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/preview-frame")
def api_preview_frame(req: PreviewFrameRequest) -> Response:
    try:
        cues = req.cues
        if cues is None and req.srt_path:
            cues, _, _, _ = parse_subtitle_file(
                req.srt_path,
                auto_convert_zawgyi=req.auto_convert_zawgyi,
            )
        png_bytes = render_preview_frame(
            video_path=req.video_path,
            timestamp_sec=req.timestamp_sec,
            cues=cues,
            use_translated=req.use_translated,
            style=req.style,
            cover_up=req.cover_up,
            target_language=req.target_language,
        )
        return Response(content=png_bytes, media_type="image/png")
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/stream")
async def api_stream_video(request: Request, path: str = Query(...)) -> Response:
    """Serve a local video file with HTTP Range support for smooth HTML5 <video> scrubbing."""
    video_path = Path(path)
    if not video_path.exists() or not video_path.is_file():
        raise HTTPException(status_code=404, detail="Video file not found")

    file_size = video_path.stat().st_size
    content_type = mimetypes.guess_type(str(video_path))[0] or "video/mp4"
    range_header = request.headers.get("range")

    if not range_header:
        return FileResponse(str(video_path), media_type=content_type)

    # Parse "bytes=start-end"
    try:
        units, rng = range_header.split("=", 1)
        if units.strip() != "bytes":
            raise ValueError
        start_s, end_s = rng.split("-", 1)
        start = int(start_s) if start_s else 0
        end = int(end_s) if end_s else min(start + 2 * 1024 * 1024 - 1, file_size - 1)
        start = max(0, min(start, file_size - 1))
        end = max(start, min(end, file_size - 1))
    except Exception as exc:
        raise HTTPException(status_code=416, detail="Invalid Range header") from exc

    chunk_len = end - start + 1

    def _iter_file():
        with video_path.open("rb") as fh:
            fh.seek(start)
            remaining = chunk_len
            while remaining > 0:
                data = fh.read(min(1024 * 256, remaining))
                if not data:
                    break
                remaining -= len(data)
                yield data

    headers = {
        "Content-Range": f"bytes {start}-{end}/{file_size}",
        "Accept-Ranges": "bytes",
        "Content-Length": str(chunk_len),
    }
    return StreamingResponse(_iter_file(), status_code=206, media_type=content_type, headers=headers)


@router.get("/thumb")
def api_get_thumbnail(path: str = Query(...)) -> FileResponse:
    """Serve an OCR crop thumbnail stored inside SubForge's sessions directory."""
    sessions_root = get_sessions_dir().resolve()
    target = Path(path).resolve()
    try:
        target.relative_to(sessions_root)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail="Access denied outside sessions directory") from exc
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="Thumbnail not found")
    return FileResponse(str(target), media_type="image/jpeg")


@router.post("/upload-temp")
async def api_upload_temp(file: UploadFile = File(...)) -> dict[str, str]:
    """Browser-mode helper to store an uploaded file into a temp session folder and return its path."""
    uploads_dir = get_sessions_dir() / "uploads" / uuid.uuid4().hex[:8]
    uploads_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(file.filename or "upload.bin").name
    dest = uploads_dir / safe_name
    with dest.open("wb") as out:
        while True:
            chunk = await file.read(1024 * 512)
            if not chunk:
                break
            out.write(chunk)
    return {"path": str(dest), "filename": safe_name}


class BrowseSaveRequest(BaseModel):
    default_path: str = ""
    title: str = "Save Encoded Video"
    default_ext: str = ".mp4"


class RevealPathRequest(BaseModel):
    path: str


def _run_tk_save_dialog(default_path: str, title: str, default_ext: str) -> str | None:
    """Spawn a short-lived Python subprocess for a topmost native Save As dialog."""
    initial_dir = ""
    initial_file = ""
    if default_path.strip():
        p = Path(default_path.strip())
        if p.parent.exists():
            initial_dir = str(p.parent)
        initial_file = p.name

    script = (
        "import ctypes, json, sys\n"
        "try:\n"
        "    ctypes.windll.shcore.SetProcessDpiAwareness(2)\n"
        "except Exception:\n"
        "    try:\n"
        "        ctypes.windll.user32.SetProcessDPIAware()\n"
        "    except Exception:\n"
        "        pass\n"
        "import tkinter as tk\n"
        "from tkinter import filedialog\n"
        "cfg = json.loads(sys.argv[1])\n"
        "root = tk.Tk()\n"
        "root.withdraw()\n"
        "root.attributes('-topmost', True)\n"
        "ext = cfg['default_ext']\n"
        "ftypes = [('MP4 Video', '*.mp4'), ('All files', '*.*')] if ext == '.mp4' else [('SubRip Subtitle', '*.srt'), ('All files', '*.*')]\n"
        "path = filedialog.asksaveasfilename(\n"
        "    title=cfg['title'],\n"
        "    initialdir=cfg['initial_dir'] or None,\n"
        "    initialfile=cfg['initial_file'] or None,\n"
        "    defaultextension=ext,\n"
        "    filetypes=ftypes,\n"
        ")\n"
        "root.destroy()\n"
        "print(path or '', end='')\n"
    )
    import json

    payload = json.dumps(
        {
            "title": title,
            "initial_dir": initial_dir,
            "initial_file": initial_file,
            "default_ext": default_ext,
        }
    )
    res = subprocess.run(
        [sys.executable, "-c", script, payload],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    picked = (res.stdout or "").strip()
    return picked or None


@router.post("/browse-save")
async def api_browse_save(req: BrowseSaveRequest) -> dict[str, str | None]:
    """Open a native OS Save-As dialog on the local machine (for browser-mode custom save paths)."""
    picked = await asyncio.to_thread(
        _run_tk_save_dialog, req.default_path, req.title, req.default_ext
    )
    return {"path": picked}


def _bring_explorer_to_front(folder_name: str) -> None:
    """Bring the opened File Explorer window to the front above the browser."""
    import ctypes
    import time
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    SW_RESTORE = 9
    HWND_TOPMOST = -1
    HWND_NOTOPMOST = -2
    SWP_NOMOVE = 0x0002
    SWP_NOSIZE = 0x0001
    SWP_SHOWWINDOW = 0x0040

    found_hwnd: list[int] = []
    fallback_hwnd: list[int] = []
    target_lower = folder_name.lower()

    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _enum_cb(hwnd: int, _lparam: int) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True
        cls_buf = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(hwnd, cls_buf, 128)
        if cls_buf.value != "CabinetWClass":
            return True
        title_buf = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(hwnd, title_buf, 512)
        if target_lower and target_lower in title_buf.value.lower():
            found_hwnd.append(hwnd)
            return False
        if not fallback_hwnd:
            fallback_hwnd.append(hwnd)
        return True

    cb = WNDENUMPROC(_enum_cb)
    for _ in range(8):
        found_hwnd.clear()
        fallback_hwnd.clear()
        user32.EnumWindows(cb, 0)
        hwnd = found_hwnd[0] if found_hwnd else (fallback_hwnd[0] if fallback_hwnd else 0)
        if hwnd:
            if user32.IsIconic(hwnd):
                user32.ShowWindow(hwnd, SW_RESTORE)
            # Briefly toggle TOPMOST -> NOTOPMOST so Explorer pops cleanly above the browser
            user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE)
            user32.SetWindowPos(
                hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW
            )
            user32.SetForegroundWindow(hwnd)
            return
        time.sleep(0.1)


@router.post("/reveal")
def api_reveal_in_explorer(req: RevealPathRequest) -> dict[str, bool]:
    """Highlight a saved file in Windows File Explorer and bring Explorer to the front."""
    target = Path(req.path)
    if not target.exists():
        raise HTTPException(status_code=404, detail="File not found")
    if os.name == "nt":
        resolved = str(target.resolve())
        folder_name = target.resolve().parent.name
        opened = False
        try:
            import ctypes

            user32 = ctypes.windll.user32
            ole32 = ctypes.windll.ole32
            shell32 = ctypes.windll.shell32
            # ASFW_ANY allows Explorer to take foreground focus
            user32.AllowSetForegroundWindow(0xFFFFFFFF)
            ole32.CoInitialize(None)
            shell32.ILCreateFromPathW.argtypes = [ctypes.c_wchar_p]
            shell32.ILCreateFromPathW.restype = ctypes.c_void_p
            shell32.SHOpenFolderAndSelectItems.argtypes = [
                ctypes.c_void_p,
                ctypes.c_uint,
                ctypes.c_void_p,
                ctypes.c_ulong,
            ]
            shell32.ILFree.argtypes = [ctypes.c_void_p]
            pidl = shell32.ILCreateFromPathW(resolved)
            if pidl:
                try:
                    hr = shell32.SHOpenFolderAndSelectItems(pidl, 0, None, 0)
                    if hr == 0:
                        opened = True
                finally:
                    shell32.ILFree(pidl)
        except Exception:
            pass
        if not opened:
            # Fallback: raw string so quotes wrap ONLY the path after /select,
            subprocess.Popen(f'explorer /select,"{resolved}"')
        try:
            _bring_explorer_to_front(folder_name)
        except Exception:
            pass
    return {"ok": True}
