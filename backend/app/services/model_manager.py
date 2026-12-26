"""On-demand downloader & status manager for offline OCR models and llama-server."""

from __future__ import annotations

import os
import shutil
import zipfile
from pathlib import Path
from typing import Any

import httpx

from app.config import get_models_dir
from app.services.job_manager import JobContext

SURYA_HF_REPO = "pndaza/surya-ocr-burmese-8bit-GGUF"
SURYA_HF_API = f"https://huggingface.co/api/models/{SURYA_HF_REPO}"
LLAMA_CPP_RELEASES_API = "https://api.github.com/repos/ggml-org/llama.cpp/releases/latest"


def get_surya_dir() -> Path:
    d = get_models_dir() / "surya-ocr-burmese-gguf"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_llama_dir() -> Path:
    d = get_models_dir() / "llama-cpp"
    d.mkdir(parents=True, exist_ok=True)
    return d


def find_surya_files() -> tuple[Path | None, Path | None]:
    """Return (main_model_gguf, mmproj_gguf) if present in local models folder."""
    surya_dir = get_surya_dir()
    ggufs = sorted(surya_dir.glob("*.gguf"))
    mmproj = next((p for p in ggufs if "mmproj" in p.name.lower()), None)
    main = next((p for p in ggufs if "mmproj" not in p.name.lower()), None)
    return main, mmproj


def find_llama_server() -> str | None:
    """Locate llama-server binary in local models dir or system PATH."""
    exe = "llama-server.exe" if os.name == "nt" else "llama-server"
    llama_dir = get_llama_dir()
    for candidate in llama_dir.rglob(exe):
        if candidate.is_file():
            return str(candidate)
    return shutil.which("llama-server")


def get_models_status() -> dict[str, Any]:
    main_gguf, mmproj_gguf = find_surya_files()
    llama_bin = find_llama_server()
    surya_ready = bool(main_gguf and mmproj_gguf)
    surya_bytes = (
        (main_gguf.stat().st_size if main_gguf else 0)
        + (mmproj_gguf.stat().st_size if mmproj_gguf else 0)
    )
    return {
        "models_dir": str(get_models_dir()),
        "rapidocr": {
            "ready": True,
            "note": "Bundled ONNX runtime (English / Chinese / Japanese)",
        },
        "surya_burmese_gguf": {
            "repo": SURYA_HF_REPO,
            "ready": surya_ready,
            "model_path": str(main_gguf) if main_gguf else "",
            "mmproj_path": str(mmproj_gguf) if mmproj_gguf else "",
            "size_bytes": surya_bytes,
            "llama_server_ready": bool(llama_bin),
            "llama_server_path": llama_bin or "",
        },
    }


async def _download_file(
    client: httpx.AsyncClient,
    url: str,
    dest: Path,
    ctx: JobContext,
    stage: str,
    p_start: float,
    p_end: float,
) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    async with client.stream("GET", url, follow_redirects=True) as resp:
        resp.raise_for_status()
        total = int(resp.headers.get("content-length", "0") or 0)
        downloaded = 0
        with tmp.open("wb") as fh:
            async for chunk in resp.iter_bytes(chunk_size=1024 * 256):
                ctx.check_cancelled()
                fh.write(chunk)
                downloaded += len(chunk)
                if total > 0:
                    ratio = downloaded / total
                    pct = p_start + ratio * (p_end - p_start)
                    ctx.update(
                        stage=stage,
                        progress=pct,
                        message=f"Downloading {dest.name}: {downloaded / 1e6:.1f} / {total / 1e6:.1f} MB",
                    )
    tmp.replace(dest)
    return dest


async def download_surya_burmese_bundle(ctx: JobContext, *, include_llama_server: bool = True) -> dict[str, Any]:
    """Download pndaza/surya-ocr-burmese-8bit-GGUF weights (+ llama-server if missing)."""
    ctx.update(stage="Inspecting Hugging Face", progress=2.0, message=f"Querying {SURYA_HF_REPO}...")
    async with httpx.AsyncClient(timeout=httpx.Timeout(60.0, read=600.0)) as client:
        resp = await client.get(SURYA_HF_API)
        resp.raise_for_status()
        meta = resp.json()
        siblings = [s.get("rfilename", "") for s in meta.get("siblings", [])]
        gguf_files = [f for f in siblings if f.lower().endswith(".gguf")]
        if not gguf_files:
            raise RuntimeError(f"No .gguf files found in {SURYA_HF_REPO}")

        surya_dir = get_surya_dir()
        n = len(gguf_files)
        base_end = 70.0 if include_llama_server and not find_llama_server() else 98.0
        for idx, filename in enumerate(gguf_files):
            ctx.check_cancelled()
            dest = surya_dir / Path(filename).name
            if dest.exists() and dest.stat().st_size > 1_000_000:
                continue
            url = f"https://huggingface.co/{SURYA_HF_REPO}/resolve/main/{filename}"
            p0 = 5.0 + (idx / n) * (base_end - 5.0)
            p1 = 5.0 + ((idx + 1) / n) * (base_end - 5.0)
            await _download_file(client, url, dest, ctx, "Downloading Surya Burmese GGUF", p0, p1)

        if include_llama_server and not find_llama_server():
            ctx.update(stage="Downloading llama-server", progress=72.0, message="Fetching llama.cpp Windows release...")
            rel = await client.get(LLAMA_CPP_RELEASES_API, headers={"Accept": "application/vnd.github+json"})
            rel.raise_for_status()
            assets = rel.json().get("assets", [])
            # Prefer Windows Vulkan/CUDA or CPU x64 zip
            chosen = None
            for pattern in ("win-vulkan-x64", "win-cpu-x64", "win-cuda-12.4-x64"):
                chosen = next(
                    (a for a in assets if pattern in a.get("name", "").lower() and a.get("name", "").endswith(".zip")),
                    None,
                )
                if chosen:
                    break
            if not chosen:
                raise RuntimeError("Could not locate Windows llama.cpp release asset; install llama-server manually.")

            zip_path = get_llama_dir() / chosen["name"]
            await _download_file(
                client,
                chosen["browser_download_url"],
                zip_path,
                ctx,
                "Downloading llama-server",
                74.0,
                94.0,
            )
            ctx.update(stage="Extracting llama-server", progress=95.0, message="Extracting zip...")
            with zipfile.ZipFile(zip_path, "r") as zf:
                zf.extractall(get_llama_dir())
            zip_path.unlink(missing_ok=True)

    return get_models_status()
