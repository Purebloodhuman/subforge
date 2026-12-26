"""Contact-sheet batched Vision OCR across Cloud APIs (Gemini/OpenRouter) and Local CLIs."""

from __future__ import annotations

import tempfile
from pathlib import Path

import cv2
import numpy as np

from app.models.schemas import LanguageCode, ProviderType
from app.services.job_manager import JobContext
from app.services.ocr.frame_sampler import SampledSegment
from app.services.ocr.merger import RecognizedSegment
from app.services.translation.base import build_vision_ocr_prompt
from app.services.translation.registry import get_provider


def build_contact_sheet(segments: list[SampledSegment], dest_png: Path) -> list[int]:
    """Stitch up to 12 subtitle crops vertically with clear [id] markers."""
    label_w = 72
    sep_h = 8
    max_w = max((s.image_bgr.shape[1] for s in segments), default=640)
    max_w = min(max_w, 1280)

    rows: list[np.ndarray] = []
    ids: list[int] = []

    for local_id, seg in enumerate(segments, start=1):
        img = seg.image_bgr
        h, w = img.shape[:2]
        if w > max_w:
            scale = max_w / float(w)
            img = cv2.resize(img, (max_w, max(24, int(round(h * scale)))), interpolation=cv2.INTER_AREA)
            h, w = img.shape[:2]

        canvas_row = np.full((h, label_w + max_w, 3), 24, dtype=np.uint8)
        canvas_row[:, label_w : label_w + w] = img

        # Crisp high-contrast numeric label on the left gutter
        cv2.putText(
            canvas_row,
            f"[{local_id}]",
            (8, min(h - 8, max(22, h // 2 + 7))),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (255, 230, 100),
            2,
            cv2.LINE_AA,
        )
        rows.append(canvas_row)
        rows.append(np.full((sep_h, label_w + max_w, 3), 220, dtype=np.uint8))
        ids.append(local_id)

    sheet = np.vstack(rows)
    dest_png.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(dest_png), sheet)
    return ids


async def run_vision_contact_sheet_ocr(
    segments: list[SampledSegment],
    *,
    provider_type: ProviderType,
    source_language: LanguageCode,
    batch_size: int = 10,
    ctx: JobContext | None = None,
    progress_start: float = 25.0,
    progress_end: float = 65.0,
) -> list[RecognizedSegment]:
    """Batch subtitle strips into contact sheets and OCR via API or Local CLI Vision."""
    provider = get_provider(provider_type)
    results: list[RecognizedSegment] = []
    batches = [segments[i : i + batch_size] for i in range(0, len(segments), batch_size)]

    with tempfile.TemporaryDirectory(prefix="subforge_vocr_") as tmpdir:
        tmp_path = Path(tmpdir)
        for b_idx, batch in enumerate(batches):
            if ctx:
                ctx.check_cancelled()
                ratio = b_idx / max(1, len(batches))
                pct = progress_start + ratio * (progress_end - progress_start)
                ctx.update(
                    stage=f"Vision OCR ({provider.name})",
                    progress=pct,
                    message=f"OCR contact sheet {b_idx + 1}/{len(batches)} ({len(batch)} strips)",
                )

            sheet_path = tmp_path / f"sheet_{b_idx + 1:03d}.png"
            strip_ids = build_contact_sheet(batch, sheet_path)
            prompt = build_vision_ocr_prompt(strip_ids, source_language)
            mapping = await provider.vision_ocr_json(sheet_path, prompt)

            for local_id, seg in zip(strip_ids, batch):
                text = str(mapping.get(str(local_id), "")).strip()
                if text:
                    results.append(
                        RecognizedSegment(
                            start_sec=seg.start_sec,
                            end_sec=seg.end_sec,
                            text=text,
                            confidence=0.95,
                            thumbnail_path=seg.thumbnail_path,
                        )
                    )

    return results
