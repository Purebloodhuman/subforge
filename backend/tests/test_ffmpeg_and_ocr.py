"""Integration tests using real FFmpeg synthetic videos for Flow 1 burn-in, Flow 2 OCR, and cover-up."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from app.config import get_ffmpeg_path
from app.models.schemas import CoverUpConfig, ROIBox, SubtitleCue, SubtitleStyle
from app.services.ffmpeg_service import (
    _encoder_quality_args,
    detect_available_encoders,
    encode_video_with_subtitles,
    probe_video,
    render_preview_frame,
)
from app.services.job_manager import JobContext, JobManager
from app.services.ocr.frame_sampler import sample_roi_segments
from app.services.ocr.merger import RecognizedSegment, merge_recognized_segments
from app.services.ocr.preprocessor import preprocess_subtitle_crop_for_document_ocr
from app.services.ocr.rapid_ocr import recognize_crop_rapidocr


def _make_synthetic_video(dest: Path, duration: float = 3.0) -> Path:
    cmd = [
        get_ffmpeg_path(),
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"color=c=0x1E293B:s=640x360:d={duration}:r=24",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:duration={duration}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        str(dest),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert res.returncode == 0, f"Synthetic video creation failed: {res.stderr}"
    return dest


@pytest.mark.asyncio
async def test_flow1_burn_in_and_flow2_ocr_roundtrip(tmp_path: Path):
    base_vid = _make_synthetic_video(tmp_path / "base.mp4", duration=3.0)
    meta = probe_video(base_vid)
    assert meta.width == 640
    assert meta.height == 360
    assert meta.duration_sec >= 2.5

    # 1. Flow 1: Burn in English + Burmese subtitles
    cues = [
        SubtitleCue(index=1, start_sec=0.2, end_sec=1.4, original_text="HELLO SUBFORGE"),
        SubtitleCue(index=2, start_sec=1.6, end_sec=2.8, original_text="SECOND LINE TEST"),
    ]
    style = SubtitleStyle(font_name="Arial", font_size=34, primary_color="#FFFFFF", outline_width=2.0, margin_v=24)

    jm = JobManager()
    ctx = JobContext(job_id="test_flow1", manager=jm)
    hardsub_vid = tmp_path / "hardsub.mp4"
    res = await encode_video_with_subtitles(
        ctx,
        video_path=base_vid,
        cues=cues,
        output_path=hardsub_vid,
        style=style,
        encoder_pref="auto",
        quality="fast",
    )
    assert Path(res["output_path"]).exists()
    assert res["file_size_bytes"] > 1000
    assert res["encoder_used"] in detect_available_encoders()

    # 2. Preview frame renders valid PNG
    png = render_preview_frame(
        video_path=hardsub_vid,
        timestamp_sec=0.8,
        cues=cues,
        use_translated=False,
        style=style,
        cover_up=CoverUpConfig(mode="blur", roi=ROIBox(x=0.05, y=0.72, w=0.90, h=0.25), blur_radius=10),
    )
    assert png.startswith(b"\x89PNG")

    # 3. Flow 2: ROI sampling + RapidOCR on the hardsubbed video
    roi = ROIBox(x=0.05, y=0.72, w=0.90, h=0.26)
    segments = sample_roi_segments(hardsub_vid, roi, sample_fps=3.0, thumbs_dir=tmp_path / "thumbs")
    assert len(segments) >= 2

    # Verify document crop preprocessor preserves valid BGR image
    prep = preprocess_subtitle_crop_for_document_ocr(segments[0].image_bgr)
    assert prep.ndim == 3 and prep.shape[2] == 3

    recognized: list[RecognizedSegment] = []
    for seg in segments:
        txt, conf = recognize_crop_rapidocr(seg.image_bgr)
        if txt:
            recognized.append(
                RecognizedSegment(
                    start_sec=seg.start_sec,
                    end_sec=seg.end_sec,
                    text=txt,
                    confidence=conf,
                    thumbnail_path=seg.thumbnail_path,
                )
            )

    merged = merge_recognized_segments(recognized)
    assert len(merged) >= 2
    joined_all = " ".join(c.original_text.upper() for c in merged)
    assert "HELLO" in joined_all or "SUBFORGE" in joined_all
    assert "SECOND" in joined_all or "TEST" in joined_all

    # 4. Flow 2 Cover-up Encode (solid_bar & blur) with Burmese Unicode target subtitle
    translated_cues = [
        SubtitleCue(index=1, start_sec=0.2, end_sec=1.4, original_text="HELLO", translated_text="မင်္ဂလာပါ"),
        SubtitleCue(index=2, start_sec=1.6, end_sec=2.8, original_text="SECOND", translated_text="စမ်းသပ်ချက်"),
    ]
    for mode in ("solid_bar", "blur", "opaque_box"):
        out_vid = tmp_path / f"covered_{mode}.mp4"
        enc = await encode_video_with_subtitles(
            ctx,
            video_path=hardsub_vid,
            cues=translated_cues,
            output_path=out_vid,
            style=SubtitleStyle(font_name="Noto Sans", font_size=34),
            use_translated=True,
            target_language="my",
            cover_up=CoverUpConfig(mode=mode, roi=roi, color="#000000", opacity=0.9, blur_radius=12),  # type: ignore[arg-type]
            encoder_pref="libx264",
            quality="fast",
        )
        assert Path(enc["output_path"]).exists()
        assert enc["file_size_bytes"] > 1000


def test_match_source_quality_args_and_probe_bitrate(tmp_path: Path):
    vid = _make_synthetic_video(tmp_path / "br.mp4", duration=2.0)
    meta = probe_video(vid)
    assert meta.video_bitrate_bps is not None and meta.video_bitrate_bps > 0

    nvenc_args = _encoder_quality_args("h264_nvenc", "match_source", 2_800_000)
    assert "-spatial-aq" in nvenc_args
    assert "-maxrate" in nvenc_args
    assert "-bufsize" in nvenc_args
    assert "-b:v" in nvenc_args

    cpu_args = _encoder_quality_args("libx264", "match_source", 2_800_000)
    assert "-crf" in cpu_args
    assert "-maxrate" in cpu_args
