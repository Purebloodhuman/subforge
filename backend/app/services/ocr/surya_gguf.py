"""Offline Burmese OCR via llama-server hosting pndaza/surya-ocr-burmese-8bit-GGUF."""

from __future__ import annotations

import asyncio
import base64
import os
import re
import socket
import subprocess
from typing import Any

import cv2
import httpx
import numpy as np

from app.services.model_manager import find_llama_server, find_surya_files
from app.services.ocr.preprocessor import preprocess_subtitle_crop_for_document_ocr

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_SURYA_PROMPT = (
    "OCR this image to HTML. Each block is a div with data-label and "
    "data-bbox (x0 y0 x1 y1, normalized 0-1000)."
)


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _clean_surya_html(raw: str) -> str:
    """Extract readable text lines from Surya's HTML div output."""
    text = raw.replace("</div>", "\n").replace("<br>", "\n").replace("<br/>", "\n")
    text = _HTML_TAG_RE.sub("", text)
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return "\n".join(lines).strip()


class SuryaBurmeseServer:
    """Manages an on-demand local llama-server instance for Surya Burmese GGUF."""

    def __init__(self) -> None:
        self._proc: asyncio.subprocess.Process | None = None
        self._port: int | None = None
        self._lock = asyncio.Lock()

    async def ensure_running(self, *, use_gpu: bool = True) -> str:
        async with self._lock:
            if self._proc is not None and self._proc.returncode is None and self._port:
                return f"http://127.0.0.1:{self._port}"

            main_gguf, mmproj_gguf = find_surya_files()
            if not main_gguf or not mmproj_gguf:
                raise RuntimeError(
                    "Surya Burmese GGUF model is not downloaded yet. "
                    "Open Settings -> Models to download pndaza/surya-ocr-burmese-8bit-GGUF."
                )
            llama_bin = find_llama_server()
            if not llama_bin:
                raise RuntimeError(
                    "llama-server binary not found. Open Settings -> Models to download it."
                )

            port = _find_free_port()
            cmd = [
                llama_bin,
                "-m",
                str(main_gguf),
                "--mmproj",
                str(mmproj_gguf),
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "-c",
                "4096",
                "-ngl",
                "99" if use_gpu else "0",
            ]
            creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            self._proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE,
                creationflags=creationflags,
            )
            self._port = port
            base_url = f"http://127.0.0.1:{port}"

            # Wait up to 45s for llama-server /health to report ready
            async with httpx.AsyncClient(timeout=5.0) as client:
                for _ in range(90):
                    if self._proc.returncode is not None:
                        err = (await self._proc.stderr.read()).decode("utf-8", errors="replace") if self._proc.stderr else ""
                        raise RuntimeError(f"llama-server exited unexpectedly: {err[:400]}")
                    try:
                        r = await client.get(f"{base_url}/health")
                        if r.status_code == 200:
                            return base_url
                    except Exception:
                        pass
                    await asyncio.sleep(0.5)

            await self.stop()
            raise RuntimeError("Timed out waiting for llama-server to load Surya Burmese GGUF.")

    async def recognize_crop(
        self,
        crop_bgr: np.ndarray,
        *,
        preprocess: bool = True,
        use_gpu: bool = True,
    ) -> tuple[str, float]:
        base_url = await self.ensure_running(use_gpu=use_gpu)
        prepared = preprocess_subtitle_crop_for_document_ocr(crop_bgr) if preprocess else crop_bgr
        ok, buf = cv2.imencode(".png", prepared)
        if not ok:
            return "", 0.0
        b64 = base64.b64encode(buf.tobytes()).decode("ascii")

        payload: dict[str, Any] = {
            "model": "surya-ocr-burmese",
            "temperature": 0.0,
            "max_tokens": 512,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": _SURYA_PROMPT},
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                    ],
                }
            ],
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(f"{base_url}/v1/chat/completions", json=payload)
            resp.raise_for_status()
            data = resp.json()
        raw_content = str(data["choices"][0]["message"]["content"] or "")
        cleaned = _clean_surya_html(raw_content)
        return cleaned, 0.92 if cleaned else 0.0

    async def stop(self) -> None:
        async with self._lock:
            if self._proc is not None and self._proc.returncode is None:
                pid = self._proc.pid
                try:
                    if os.name == "nt" and pid:
                        subprocess.run(
                            ["taskkill", "/F", "/T", "/PID", str(pid)],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            check=False,
                        )
                    else:
                        self._proc.kill()
                except Exception:
                    pass
            self._proc = None
            self._port = None


surya_burmese_server = SuryaBurmeseServer()
