"""Flow 2 API routes: OCR extract, translate, drafts persistence, SRT import/export, cover-up encode."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse

from app.models.schemas import (
    CoverUpConfig,
    ExportSrtRequest,
    Flow2Draft,
    Flow2DraftSummary,
    Flow2EncodeRequest,
    Flow2ExtractRequest,
    Flow2TranslateRequest,
    JobSnapshot,
)
from app.services.draft_service import (
    delete_draft,
    list_drafts,
    load_draft,
    new_draft_id,
    save_draft,
)
from app.services.ffmpeg_service import encode_video_with_subtitles
from app.services.job_manager import JobContext, job_manager
from app.services.ocr.pipeline import run_ocr_pipeline
from app.services.subtitle_service import export_srt_content
from app.services.translation.base import translate_cues_chunked
from app.services.translation.registry import get_provider

router = APIRouter(prefix="/api/flow2", tags=["flow2"])


@router.post("/extract", response_model=JobSnapshot)
async def api_flow2_extract(req: Flow2ExtractRequest) -> JobSnapshot:
    if req.auto_encode and not req.output_path:
        raise HTTPException(status_code=400, detail="output_path is required for 1-Click Auto Mode.")

    async def _run(ctx: JobContext) -> dict[str, Any]:
        ocr_end = 50.0 if req.auto_encode else (65.0 if req.run_translation else 100.0)
        cues, session_id, engine_used = await run_ocr_pipeline(
            ctx,
            video_path=req.video_path,
            roi=req.roi,
            source_language=req.source_language,
            ocr_engine=req.ocr_engine,
            fallback_provider=req.translation_provider,
            sample_fps=req.sample_fps,
            preprocess_crops=req.preprocess_crops,
            progress_start=0.0,
            progress_end=ocr_end,
        )

        # Persist OCR draft immediately so work is never lost if translation fails or app closes
        draft_id = new_draft_id()
        cover = req.cover_up or CoverUpConfig(mode="solid_bar", roi=req.roi)
        if cues:
            save_draft(
                Flow2Draft(
                    draft_id=draft_id,
                    title=Path(req.video_path).name,
                    video_path=req.video_path,
                    source_language=req.source_language,
                    target_language=req.target_language,
                    ocr_engine=req.ocr_engine,
                    translation_provider=req.translation_provider,
                    roi=req.roi,
                    cover_up=cover,
                    style=req.style,
                    output_path=req.output_path or "",
                    cues=cues,
                )
            )

        if req.run_translation and cues:
            trans_end = 75.0 if req.auto_encode else 100.0
            provider = get_provider(req.translation_provider)
            cues = await translate_cues_chunked(
                provider,
                cues,
                source_language=req.source_language,
                target_language=req.target_language,
                ctx=ctx,
                progress_start=ocr_end,
                progress_end=trans_end,
            )
            # Immediately update draft on disk with translated cues
            save_draft(
                Flow2Draft(
                    draft_id=draft_id,
                    title=Path(req.video_path).name,
                    video_path=req.video_path,
                    source_language=req.source_language,
                    target_language=req.target_language,
                    ocr_engine=req.ocr_engine,
                    translation_provider=req.translation_provider,
                    roi=req.roi,
                    cover_up=cover,
                    style=req.style,
                    output_path=req.output_path or "",
                    cues=cues,
                )
            )

        encode_result: dict[str, Any] | None = None
        if req.auto_encode and req.output_path:
            if not cues:
                raise ValueError("OCR found 0 subtitle cues; cannot auto-encode.")
            encode_result = await encode_video_with_subtitles(
                ctx,
                video_path=req.video_path,
                cues=cues,
                output_path=req.output_path,
                style=req.style,
                use_translated=req.run_translation,
                target_language=req.target_language,
                cover_up=cover,
                encoder_pref=req.encoder,
                quality=req.quality,
                progress_start=75.0,
                progress_end=100.0,
            )

        return {
            "draft_id": draft_id if cues else None,
            "session_id": session_id,
            "ocr_engine_used": engine_used,
            "cue_count": len(cues),
            "cues": [c.model_dump() for c in cues],
            "encode_result": encode_result,
        }

    return job_manager.submit("flow2_extract", _run)


@router.post("/translate", response_model=JobSnapshot)
async def api_flow2_translate(req: Flow2TranslateRequest) -> JobSnapshot:
    async def _run(ctx: JobContext) -> dict[str, Any]:
        provider = get_provider(req.provider)
        translated = await translate_cues_chunked(
            provider,
            req.cues,
            source_language=req.source_language,
            target_language=req.target_language,
            cue_indices=req.cue_indices,
            ctx=ctx,
            progress_start=0.0,
            progress_end=100.0,
        )
        return {
            "provider": req.provider,
            "cues": [c.model_dump() for c in translated],
        }

    return job_manager.submit("flow2_translate", _run)


@router.post("/encode", response_model=JobSnapshot)
async def api_flow2_encode(req: Flow2EncodeRequest) -> JobSnapshot:
    if not req.cues:
        raise HTTPException(status_code=400, detail="No subtitle cues to encode.")

    async def _run(ctx: JobContext) -> dict[str, Any]:
        return await encode_video_with_subtitles(
            ctx,
            video_path=req.video_path,
            cues=req.cues,
            output_path=req.output_path,
            style=req.style,
            use_translated=True,
            target_language=req.target_language,
            cover_up=req.cover_up,
            encoder_pref=req.encoder,
            quality=req.quality,
            progress_start=0.0,
            progress_end=100.0,
        )

    return job_manager.submit("flow2_encode", _run)


@router.post("/export-srt")
def api_export_srt(req: ExportSrtRequest) -> dict[str, Any]:
    content = export_srt_content(req.cues, use_translated=req.use_translated)
    out = Path(req.output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(content, encoding="utf-8-sig")
    return {"output_path": str(out), "cue_count": len(req.cues)}


@router.post("/export-srt-text", response_class=PlainTextResponse)
def api_export_srt_text(req: ExportSrtRequest) -> str:
    return export_srt_content(req.cues, use_translated=req.use_translated)


# ---------------------------------------------------------------------------
# Automatic Draft Persistence & Recovery
# ---------------------------------------------------------------------------


@router.get("/drafts", response_model=list[Flow2DraftSummary])
def api_list_drafts() -> list[Flow2DraftSummary]:
    return list_drafts()


@router.get("/drafts/{draft_id}", response_model=Flow2Draft)
def api_get_draft(draft_id: str) -> Flow2Draft:
    try:
        return load_draft(draft_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/drafts/{draft_id}", response_model=Flow2Draft)
def api_save_draft(draft_id: str, draft: Flow2Draft) -> Flow2Draft:
    try:
        return save_draft(draft.model_copy(update={"draft_id": draft_id}))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/drafts/{draft_id}")
def api_delete_draft(draft_id: str) -> dict[str, bool]:
    try:
        deleted = delete_draft(draft_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="Draft not found")
    return {"deleted": True}
