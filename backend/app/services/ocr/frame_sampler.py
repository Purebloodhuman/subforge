"""OpenCV ROI frame sampler with change detection to minimize OCR frames."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import cv2
import numpy as np

from app.models.schemas import ROIBox


@dataclass
class SampledSegment:
    """A continuous time segment where the ROI subtitle pixels stayed stable."""

    index: int
    start_sec: float
    end_sec: float
    image_bgr: np.ndarray
    thumbnail_path: Path | None = None


def _compute_text_signature(crop_bgr: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """Extract normalized Sobel edge map, normalized grayscale patch, and edge density."""
    gray = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY)
    target_h = 64
    scale = target_h / max(1, gray.shape[0])
    target_w = max(48, int(round(gray.shape[1] * scale)))
    small = cv2.resize(gray, (target_w, target_h), interpolation=cv2.INTER_AREA)

    gx = cv2.Sobel(small, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(small, cv2.CV_32F, 0, 1, ksize=3)
    mag = cv2.magnitude(gx, gy)
    _, binary = cv2.threshold(mag, 45.0, 255.0, cv2.THRESH_BINARY)
    binary_u8 = binary.astype(np.uint8)
    edge_density = float(np.count_nonzero(binary_u8)) / float(binary_u8.size)
    return binary_u8, small, edge_density


def _edge_change_score(
    prev_edges: np.ndarray,
    prev_gray: np.ndarray,
    curr_edges: np.ndarray,
    curr_gray: np.ndarray,
) -> float:
    """Return [0..1] dissimilarity score combining edge IoU and edge-masked pixel difference."""
    if prev_edges.shape != curr_edges.shape:
        return 1.0
    union_mask = (prev_edges > 0) | (curr_edges > 0)
    union = int(np.count_nonzero(union_mask))
    if union == 0:
        return 0.0
    inter = int(np.count_nonzero((prev_edges > 0) & (curr_edges > 0)))
    iou_diff = 1.0 - (inter / union)

    # Also measure normalized intensity change within the union of text edges
    diff_px = np.abs(prev_gray.astype(np.float32) - curr_gray.astype(np.float32))
    masked_mad = float(np.mean(diff_px[union_mask])) / 128.0
    return max(iou_diff, min(1.0, masked_mad))


def sample_roi_segments(
    video_path: str | Path,
    roi: ROIBox,
    *,
    sample_fps: float = 2.5,
    thumbs_dir: Path | None = None,
    change_threshold: float = 0.30,
    min_edge_density: float = 0.008,
    min_segment_sec: float = 0.22,
    on_progress: Callable[[float, str], None] | None = None,
    is_cancelled: Callable[[], bool] | None = None,
) -> list[SampledSegment]:
    """Scan video ROI at sample_fps and return deduplicated subtitle-change segments."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video for OCR sampling: {video_path}")

    try:
        native_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 1280)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 720)
        duration = total_frames / native_fps if total_frames > 0 else 0.0

        px, py, pw, ph = roi.to_pixels(width, height)
        step = max(1, int(round(native_fps / max(0.5, sample_fps))))

        if thumbs_dir is not None:
            thumbs_dir.mkdir(parents=True, exist_ok=True)

        segments: list[SampledSegment] = []
        active_start: float | None = None
        active_last_t: float = 0.0
        active_edges: np.ndarray | None = None
        active_gray: np.ndarray | None = None
        active_best_crop: np.ndarray | None = None
        active_best_density: float = 0.0

        def _flush(end_t: float) -> None:
            nonlocal active_start, active_edges, active_gray, active_best_crop, active_best_density
            if active_start is not None and active_best_crop is not None:
                seg_end = max(end_t, active_start + (step / native_fps))
                if (seg_end - active_start) >= min_segment_sec:
                    idx = len(segments) + 1
                    thumb_path: Path | None = None
                    if thumbs_dir is not None:
                        thumb_path = thumbs_dir / f"crop_{idx:04d}.jpg"
                        cv2.imwrite(str(thumb_path), active_best_crop, [cv2.IMWRITE_JPEG_QUALITY, 88])
                    segments.append(
                        SampledSegment(
                            index=idx,
                            start_sec=round(active_start, 3),
                            end_sec=round(seg_end, 3),
                            image_bgr=active_best_crop.copy(),
                            thumbnail_path=thumb_path,
                        )
                    )
            active_start = None
            active_edges = None
            active_gray = None
            active_best_crop = None
            active_best_density = 0.0

        frame_idx = 0
        while True:
            if is_cancelled and is_cancelled():
                break
            ok = cap.grab()
            if not ok:
                break
            if frame_idx % step == 0:
                ret, frame = cap.retrieve()
                if not ret or frame is None:
                    break
                t_sec = frame_idx / native_fps
                crop = frame[py : py + ph, px : px + pw]
                edges, gray_small, density = _compute_text_signature(crop)

                if density < min_edge_density:
                    # Region appears empty (no subtitle text)
                    _flush(active_last_t + (step / native_fps) * 0.5)
                else:
                    if active_edges is None or active_gray is None:
                        active_start = t_sec
                        active_edges = edges
                        active_gray = gray_small
                        active_best_crop = crop.copy()
                        active_best_density = density
                    else:
                        diff = _edge_change_score(active_edges, active_gray, edges, gray_small)
                        if diff >= change_threshold:
                            _flush(t_sec)
                            active_start = t_sec
                            active_edges = edges
                            active_gray = gray_small
                            active_best_crop = crop.copy()
                            active_best_density = density
                        else:
                            # Same subtitle still visible; keep sharpest/highest-edge crop
                            if density > active_best_density:
                                active_best_crop = crop.copy()
                                active_best_density = density
                    active_last_t = t_sec

                if on_progress and total_frames > 0 and (frame_idx % (step * 5) == 0):
                    pct = min(100.0, (frame_idx / total_frames) * 100.0)
                    on_progress(pct, f"Scanning video {t_sec:.1f}s / {duration:.1f}s ({len(segments)} regions)")
            frame_idx += 1

        _flush(min(duration, active_last_t + (step / native_fps)) if duration > 0 else active_last_t)
        return segments
    finally:
        cap.release()
