"""Model status and on-demand download endpoints (Surya Burmese GGUF + llama-server)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.models.schemas import JobSnapshot
from app.services.job_manager import JobContext, job_manager
from app.services.model_manager import download_surya_burmese_bundle, get_models_status

router = APIRouter(prefix="/api/models", tags=["models"])


@router.get("/status")
def api_models_status() -> dict[str, Any]:
    return get_models_status()


@router.post("/download-surya", response_model=JobSnapshot)
async def api_download_surya() -> JobSnapshot:
    async def _run(ctx: JobContext) -> dict[str, Any]:
        return await download_surya_burmese_bundle(ctx, include_llama_server=True)

    return job_manager.submit("download_surya_burmese", _run)
