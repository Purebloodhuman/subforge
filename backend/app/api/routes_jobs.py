"""Job status, cancellation, and SSE real-time progress endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.models.schemas import JobSnapshot
from app.services.job_manager import job_manager

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


@router.get("", response_model=list[JobSnapshot])
def api_list_jobs() -> list[JobSnapshot]:
    return job_manager.list_jobs()[:30]


@router.get("/{job_id}", response_model=JobSnapshot)
def api_get_job(job_id: str) -> JobSnapshot:
    snap = job_manager.get(job_id)
    if not snap:
        raise HTTPException(status_code=404, detail="Job not found")
    return snap


@router.post("/{job_id}/cancel")
def api_cancel_job(job_id: str) -> dict[str, bool]:
    ok = job_manager.cancel(job_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Job not found")
    return {"cancelled": True}


@router.get("/{job_id}/events")
async def api_job_events(job_id: str) -> StreamingResponse:
    if not job_manager.get(job_id):
        raise HTTPException(status_code=404, detail="Job not found")

    async def _event_gen():
        async for snap in job_manager.subscribe(job_id):
            yield f"data: {snap.model_dump_json()}\n\n"

    return StreamingResponse(
        _event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
