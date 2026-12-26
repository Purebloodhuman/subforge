"""Flow 1 API routes: Hardsub / burn-in SRT or ASS onto video."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException

from app.models.schemas import Flow1EncodeRequest, JobSnapshot
from app.services.ffmpeg_service import encode_video_with_subtitles
from app.services.job_manager import JobContext, job_manager
from app.services.subtitle_service import parse_subtitle_file

router = APIRouter(prefix="/api/flow1", tags=["flow1"])


@router.post("/encode", response_model=JobSnapshot)
async def api_flow1_encode(req: Flow1EncodeRequest) -> JobSnapshot:
    if not req.srt_path and not req.cues:
        raise HTTPException(status_code=400, detail="Provide either srt_path or cues.")

    async def _run(ctx: JobContext) -> dict[str, Any]:
        cues = req.cues
        if cues is None:
            assert req.srt_path is not None
            ctx.update(stage="Parsing subtitles", progress=2.0, message="Reading subtitle file...")
            cues, _, _, _ = await asyncio.to_thread(
                parse_subtitle_file,
                req.srt_path,
                auto_convert_zawgyi=req.auto_convert_zawgyi,
            )
        if not cues:
            raise ValueError("No valid subtitle cues found to burn in.")

        return await encode_video_with_subtitles(
            ctx,
            video_path=req.video_path,
            cues=cues,
            output_path=req.output_path,
            style=req.style,
            use_translated=False,
            target_language=req.target_language,
            cover_up=None,
            encoder_pref=req.encoder,
            quality=req.quality,
            progress_start=5.0,
            progress_end=100.0,
        )

    return job_manager.submit("flow1_encode", _run)
