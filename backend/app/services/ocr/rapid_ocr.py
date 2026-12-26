"""Offline RapidOCR (ONNX Runtime) engine for English, Chinese, and Japanese subtitles."""

from __future__ import annotations

import re
import threading
from typing import Any

import numpy as np

_LOCK = threading.Lock()
_ENGINE: Any = None

_CJK_CHAR_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")


def _get_engine() -> Any:
    global _ENGINE
    with _LOCK:
        if _ENGINE is None:
            from rapidocr_onnxruntime import RapidOCR

            _ENGINE = RapidOCR()
        return _ENGINE


def _join_line_tokens(tokens: list[str]) -> str:
    """Join horizontally adjacent OCR boxes with spaces for Latin and tight spacing for CJK."""
    if not tokens:
        return ""
    out = tokens[0]
    for nxt in tokens[1:]:
        if not nxt:
            continue
        if out and _CJK_CHAR_RE.match(out[-1]) and _CJK_CHAR_RE.match(nxt[0]):
            out += nxt
        else:
            out += " " + nxt
    return out.strip()


def group_ocr_boxes_into_lines(items: list[Any], *, min_score: float = 0.45) -> tuple[str, float]:
    """Group word/phrase boxes sharing the same horizontal baseline into clean subtitle lines."""
    entries: list[tuple[float, float, float, str, float]] = []
    for item in items:
        box = item[0]
        text = str(item[1]).strip()
        score = float(item[2]) if len(item) > 2 else 1.0
        if not text or score < min_score:
            continue
        ys = [float(pt[1]) for pt in box]
        xs = [float(pt[0]) for pt in box]
        y_center = sum(ys) / 4.0
        box_h = max(8.0, max(ys) - min(ys))
        x_left = min(xs)
        entries.append((y_center, box_h, x_left, text, score))

    if not entries:
        return "", 0.0

    # Sort primarily by vertical center to cluster into horizontal lines
    entries.sort(key=lambda e: (e[0], e[2]))

    lines: list[list[tuple[float, float, float, str, float]]] = []
    for entry in entries:
        y_c, h, _, _, _ = entry
        placed = False
        for line in lines:
            avg_y = sum(e[0] for e in line) / len(line)
            avg_h = sum(e[1] for e in line) / len(line)
            tol = max(10.0, max(avg_h, h) * 0.6)
            if abs(y_c - avg_y) <= tol:
                line.append(entry)
                placed = True
                break
        if not placed:
            lines.append([entry])

    # Sort lines top-to-bottom and tokens left-to-right within each line
    lines.sort(key=lambda ln: sum(e[0] for e in ln) / len(ln))
    rendered_lines: list[str] = []
    scores: list[float] = []
    for ln in lines:
        ln.sort(key=lambda e: e[2])
        joined_line = _join_line_tokens([e[3] for e in ln])
        if joined_line:
            rendered_lines.append(joined_line)
            scores.extend(e[4] for e in ln)

    avg_conf = sum(scores) / len(scores) if scores else 0.0
    return "\n".join(rendered_lines).strip(), round(avg_conf, 3)


def recognize_crop_rapidocr(crop_bgr: np.ndarray) -> tuple[str, float]:
    """Run RapidOCR on a single subtitle ROI crop and return (text, avg_confidence)."""
    engine = _get_engine()
    result, _ = engine(crop_bgr)
    if not result:
        return "", 0.0
    return group_ocr_boxes_into_lines(result)
