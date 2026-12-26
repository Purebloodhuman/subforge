"""Unified Flow 2 Hybrid Video OCR pipeline orchestrator."""

from __future__ import annotations

import asyncio
import uuid
from pathlib import Path
from typing import cast

from app.config import get_sessions_dir, load_settings
from app.models.schemas import (
    LanguageCode,
    OCREngineType,
    ProviderType,
    ROIBox,
    SubtitleCue,
)
from app.services.job_manager import JobContext
from app.services.model_manager import find_llama_server, find_surya_files
from app.services.ocr.frame_sampler import sample_roi_segments
from app.services.ocr.merger import RecognizedSegment, merge_recognized_segments
from app.services.ocr.rapid_ocr import recognize_crop_rapidocr
from app.services.ocr.surya_gguf import surya_burmese_server
from app.services.ocr.vision_ocr import run_vision_contact_sheet_ocr

VISION_PROVIDERS: set[str] = {
    "gemini_api",
    "openrouter_api",
    "codex_cli",
    "claude_cli",
    "gemini_cli",
    "custom_cli",
}


def resolve_ocr_engine(
    requested: OCREngineType,
    source_language: LanguageCode,
    fallback_provider: ProviderType,
) -> str:
    if requested != "auto":
        return requested
    if source_language == "my":
        main_gguf, mmproj = find_surya_files()
        if main_gguf and mmproj and find_llama_server():
            return "surya_gguf"
        # Fall back to configured Vision provider if Surya GGUF not yet downloaded
        return fallback_provider
    return "rapidocr"


async def run_ocr_pipeline(
    ctx: JobContext,
    *,
    video_path: str | Path,
    roi: ROIBox,
    source_language: LanguageCode,
    ocr_engine: OCREngineType = "auto",
    fallback_provider: ProviderType = "gemini_api",
    sample_fps: float = 2.5,
    preprocess_crops: bool = True,
    progress_start: float = 0.0,
    progress_end: float = 65.0,
) -> tuple[list[SubtitleCue], str, str]:
    """Sample ROI frames, recognize text with selected OCR engine, and merge into cues."""
    ctx.check_cancelled()
    session_id = uuid.uuid4().hex[:10]
    thumbs_dir = get_sessions_dir() / session_id / "thumbs"

    sample_end = progress_start + (progress_end - progress_start) * 0.40
    ctx.update(stage="Sampling video frames", progress=progress_start, message="Scanning subtitle ROI...")

    def _on_sample_progress(pct: float, msg: str) -> None:
        mapped = progress_start + (pct / 100.0) * (sample_end - progress_start)
        ctx.update(stage="Sampling video frames", progress=mapped, message=msg)

    segments = await asyncio.to_thread(
        sample_roi_segments,
        video_path,
        roi,
        sample_fps=sample_fps,
        thumbs_dir=thumbs_dir,
        on_progress=_on_sample_progress,
        is_cancelled=lambda: ctx.is_cancelled,
    )
    ctx.check_cancelled()

    engine_used = resolve_ocr_engine(ocr_engine, source_language, fallback_provider)
    if not segments:
        return [], session_id, engine_used

    recognized: list[RecognizedSegment] = []

    if engine_used == "rapidocr":
        total = len(segments)
        for i, seg in enumerate(segments):
            ctx.check_cancelled()
            pct = sample_end + (i / total) * (progress_end - sample_end)
            ctx.update(
                stage="Running RapidOCR",
                progress=pct,
                message=f"Recognizing subtitle strip {i + 1}/{total}",
            )
            text, conf = await asyncio.to_thread(recognize_crop_rapidocr, seg.image_bgr)
            if text:
                recognized.append(
                    RecognizedSegment(
                        start_sec=seg.start_sec,
                        end_sec=seg.end_sec,
                        text=text,
                        confidence=conf,
                        thumbnail_path=seg.thumbnail_path,
                    )
                )

    elif engine_used == "surya_gguf":
        settings = load_settings()
        total = len(segments)
        ctx.update(
            stage="Loading Surya Burmese GGUF",
            progress=sample_end,
            message="Starting local llama-server for Burmese OCR...",
        )
        try:
            for i, seg in enumerate(segments):
                ctx.check_cancelled()
                pct = sample_end + (i / total) * (progress_end - sample_end)
                ctx.update(
                    stage="Running Surya Burmese OCR",
                    progress=pct,
                    message=f"Burmese OCR strip {i + 1}/{total}",
                )
                text, conf = await surya_burmese_server.recognize_crop(
                    seg.image_bgr,
                    preprocess=preprocess_crops,
                    use_gpu=settings.surya_use_gpu,
                )
                if text:
                    recognized.append(
                        RecognizedSegment(
                            start_sec=seg.start_sec,
                            end_sec=seg.end_sec,
                            text=text,
                            confidence=conf,
                            thumbnail_path=seg.thumbnail_path,
                        )
                    )
        finally:
            # Free VRAM immediately after Burmese OCR batch finishes
            await surya_burmese_server.stop()

    elif engine_used in VISION_PROVIDERS:
        recognized = await run_vision_contact_sheet_ocr(
            segments,
            provider_type=cast(ProviderType, engine_used),
            source_language=source_language,
            ctx=ctx,
            progress_start=sample_end,
            progress_end=progress_end,
        )
    else:
        raise ValueError(f"Unknown OCR engine: {engine_used}")

    cues = merge_recognized_segments(recognized)
    ctx.update(
        stage="OCR Complete",
        progress=progress_end,
        message=f"Extracted {len(cues)} subtitle cues via {engine_used}",
    )
    return cues, session_id, engine_used
