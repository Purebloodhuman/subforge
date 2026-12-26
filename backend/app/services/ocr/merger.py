"""Deduplicate and merge recognized OCR segments into clean SubtitleCue timelines."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from rapidfuzz import fuzz

from app.models.schemas import SubtitleCue


@dataclass
class RecognizedSegment:
    start_sec: float
    end_sec: float
    text: str
    confidence: float
    thumbnail_path: Path | None = None


_SPACE_RE = re.compile(r"\s+")


def _normalize_for_compare(text: str) -> str:
    return _SPACE_RE.sub("", text).strip().lower()


def merge_recognized_segments(
    segments: list[RecognizedSegment],
    *,
    similarity_threshold: float = 85.0,
    max_gap_sec: float = 0.65,
    min_duration_sec: float = 0.25,
) -> list[SubtitleCue]:
    """Collapse consecutive duplicate OCR detections and remove flicker artifacts."""
    merged: list[RecognizedSegment] = []

    for seg in segments:
        clean_text = "\n".join(ln.strip() for ln in seg.text.splitlines() if ln.strip()).strip()
        if not clean_text:
            continue

        item = RecognizedSegment(
            start_sec=seg.start_sec,
            end_sec=seg.end_sec,
            text=clean_text,
            confidence=seg.confidence,
            thumbnail_path=seg.thumbnail_path,
        )

        if not merged:
            merged.append(item)
            continue

        prev = merged[-1]
        gap = item.start_sec - prev.end_sec
        sim = fuzz.ratio(_normalize_for_compare(prev.text), _normalize_for_compare(item.text))

        if sim >= similarity_threshold and gap <= max_gap_sec:
            # Extend previous cue; prefer higher-confidence or slightly longer text
            prev.end_sec = max(prev.end_sec, item.end_sec)
            if item.confidence > prev.confidence or (
                abs(item.confidence - prev.confidence) < 0.05 and len(item.text) > len(prev.text)
            ):
                prev.text = item.text
                prev.confidence = item.confidence
                if item.thumbnail_path:
                    prev.thumbnail_path = item.thumbnail_path
        else:
            merged.append(item)

    cues: list[SubtitleCue] = []
    idx = 1
    for item in merged:
        if (item.end_sec - item.start_sec) < min_duration_sec:
            continue
        cues.append(
            SubtitleCue(
                index=idx,
                start_sec=round(item.start_sec, 3),
                end_sec=round(item.end_sec, 3),
                original_text=item.text,
                translated_text="",
                thumbnail_path=str(item.thumbnail_path) if item.thumbnail_path else None,
                confidence=round(item.confidence, 3),
            )
        )
        idx += 1
    return cues
