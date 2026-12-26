"""Subtitle crop preprocessing to adapt video subtitles for document-trained OCR models."""

from __future__ import annotations

import cv2
import numpy as np


def preprocess_subtitle_crop_for_document_ocr(crop_bgr: np.ndarray) -> np.ndarray:
    """Convert a bright video subtitle crop into crisp dark-on-white document-like imagery.

    Designed primarily for pndaza/surya-ocr-burmese-8bit-GGUF, which was trained on dark
    Burmese text printed on white book pages.
    """
    h, w = crop_bgr.shape[:2]
    # Upscale small subtitle strips so Burmese vowel marks & diacritics stay distinct
    scale = 2.0 if h < 110 else 1.5 if h < 160 else 1.0
    if scale > 1.0:
        img = cv2.resize(
            crop_bgr,
            (int(round(w * scale)), int(round(h * scale))),
            interpolation=cv2.INTER_CUBIC,
        )
    else:
        img = crop_bgr.copy()

    # Isolate high-brightness foreground strokes (most subtitles are white/yellow with dark outline)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    v_channel = hsv[:, :, 2]
    s_channel = hsv[:, :, 1]

    # Adaptive CLAHE on luminance channel improves contrast on dim video frames
    clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
    v_eq = clahe.apply(v_channel)

    # Candidate mask 1: bright text (white or bright yellow/cyan subtitles)
    bright_mask = ((v_eq >= 195) & (s_channel <= 145)).astype(np.uint8) * 255
    bright_ratio = float(np.count_nonzero(bright_mask)) / float(bright_mask.size)

    if 0.01 <= bright_ratio <= 0.45:
        text_mask = bright_mask
    else:
        # Fallback: Otsu threshold on luminance, choosing minority class as foreground
        _, otsu = cv2.threshold(v_eq, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        if np.count_nonzero(otsu) > otsu.size * 0.5:
            otsu = cv2.bitwise_not(otsu)
        text_mask = otsu

    # Mild morphological close to reconnect thin Burmese arcs without merging adjacent glyphs
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2, 2))
    cleaned = cv2.morphologyEx(text_mask, cv2.MORPH_CLOSE, kernel, iterations=1)

    # Invert so foreground glyphs are crisp dark charcoal on pure white background
    doc_gray = cv2.bitwise_not(cleaned)
    doc_gray = cv2.GaussianBlur(doc_gray, (3, 3), 0.4)

    # Add generous white border padding (book-page margin helps VLM layout head)
    pad = 32
    padded = cv2.copyMakeBorder(
        doc_gray,
        pad,
        pad,
        pad,
        pad,
        borderType=cv2.BORDER_CONSTANT,
        value=255,
    )
    return cv2.cvtColor(padded, cv2.COLOR_GRAY2BGR)
