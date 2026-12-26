"""Unit tests for SRT/ASS parsing, Burmese Zawgyi->Unicode conversion, and styled ASS generation."""

from __future__ import annotations

from pathlib import Path

from app.models.schemas import CoverUpConfig, ROIBox, SubtitleCue, SubtitleStyle
from app.services.ffmpeg_service import escape_ffmpeg_filter_path
from app.services.subtitle_service import (
    export_srt_content,
    generate_ass_content,
    hex_to_ass_color,
    is_zawgyi,
    parse_srt_text,
    parse_subtitle_file,
    zawgyi_to_unicode,
)


def test_parse_srt_and_export_roundtrip():
    srt = (
        "1\n"
        "00:00:01,000 --> 00:00:03,500\n"
        "Hello SubForge\n"
        "Line two\n\n"
        "2\n"
        "00:00:04,200 --> 00:00:06,000\n"
        "မင်္ဂလာပါ\n"
    )
    cues = parse_srt_text(srt)
    assert len(cues) == 2
    assert cues[0].start_sec == 1.0
    assert cues[0].end_sec == 3.5
    assert "Line two" in cues[0].original_text
    assert cues[1].original_text == "မင်္ဂလာပါ"

    exported = export_srt_content(cues, use_translated=False)
    assert "00:00:01,000 --> 00:00:03,500" in exported
    assert "မင်္ဂလာပါ" in exported


def test_zawgyi_detection_and_conversion():
    # Unicode Burmese should NOT be flagged as Zawgyi
    uni_text = "မင်္ဂလာပါ ခင်ဗျာ။ ဒီနေ့ ရာသီဥတု ကောင်းတယ်။"
    assert not is_zawgyi(uni_text)

    # Zawgyi-One text with pre-consonant \u1031, \u1039 asat, and \u1033/\u107e
    zg_text = "ေကာင္းတယ္ ျမန္မာစာ"
    assert is_zawgyi(zg_text)

    converted = zawgyi_to_unicode(zg_text)
    assert "\u103A" in converted  # Unicode asat present
    assert not is_zawgyi(converted)


def test_generate_ass_burmese_font_and_opaque_box():
    cues = [SubtitleCue(index=1, start_sec=0.5, end_sec=2.5, original_text="မင်္ဂလာပါ")]
    style = SubtitleStyle(font_name="Noto Sans", font_size=48, primary_color="#FFFF00")
    cover = CoverUpConfig(mode="opaque_box", roi=ROIBox(x=0.1, y=0.8, w=0.8, h=0.15), opacity=0.85)

    ass = generate_ass_content(
        cues,
        video_width=1280,
        video_height=720,
        style=style,
        target_language="my",
        cover_up=cover,
    )
    assert "Noto Sans Myanmar" in ass
    assert "PlayResX: 1280" in ass
    assert ",4," in ass  # BorderStyle=4 unified box for opaque_box
    assert "မင်္ဂလာပါ" in ass


def test_hex_to_ass_color_and_windows_path_escaping(tmp_path: Path):
    assert hex_to_ass_color("#FF0000", 1.0) == "&H000000FF"
    assert hex_to_ass_color("#00FF00", 0.0) == "&HFF00FF00"

    sample = tmp_path / "sub's test.ass"
    sample.write_text("ok", encoding="utf-8")
    escaped = escape_ffmpeg_filter_path(sample)
    assert r"\'" in escaped
    if ":" in str(sample.resolve()):
        assert r"\:" in escaped


def test_parse_subtitle_file_auto_converts_zawgyi(tmp_path: Path):
    srt_file = tmp_path / "zg.srt"
    srt_file.write_text("1\n00:00:00,500 --> 00:00:02,000\nေကာင္းတယ္\n", encoding="utf-8")
    cues, encoding, zg_det, zg_conv = parse_subtitle_file(srt_file, auto_convert_zawgyi=True)
    assert encoding == "utf-8"
    assert zg_det is True
    assert zg_conv is True
    assert len(cues) == 1
    assert "\u103A" in cues[0].original_text


def test_rapidocr_groups_horizontal_words_into_lines():
    from app.services.ocr.rapid_ocr import group_ocr_boxes_into_lines

    items = [
        ([[10, 10], [60, 10], [60, 32], [10, 32]], "This", 0.98),
        ([[70, 12], [120, 12], [120, 34], [70, 34]], "was", 0.97),
        ([[130, 11], [175, 11], [175, 33], [130, 33]], "the", 0.99),
        ([[20, 48], [130, 48], [130, 70], [20, 70]], "question", 0.96),
        ([[140, 49], [200, 49], [200, 71], [140, 71]], "here", 0.95),
    ]
    text, conf = group_ocr_boxes_into_lines(items)
    assert text == "This was the\nquestion here"
    assert conf > 0.9

    cjk_items = [
        ([[10, 10], [60, 10], [60, 32], [10, 32]], "你好", 0.99),
        ([[65, 11], [115, 11], [115, 33], [65, 33]], "世界", 0.98),
    ]
    cjk_text, _ = group_ocr_boxes_into_lines(cjk_items)
    assert cjk_text == "你好世界"
