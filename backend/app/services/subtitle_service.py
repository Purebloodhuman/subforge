"""Subtitle parsing, Burmese Zawgyi->Unicode conversion, styled ASS generation, and SRT export."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable

from charset_normalizer import from_bytes

from app.models.schemas import (
    CoverUpConfig,
    LanguageCode,
    SubtitleCue,
    SubtitleStyle,
)

# Language-specific default fonts (bundled or standard Windows fallback)
LANGUAGE_DEFAULT_FONTS: dict[str, str] = {
    "en": "Noto Sans",
    "zh": "Noto Sans SC",
    "ja": "Noto Sans JP",
    "my": "Noto Sans Myanmar",
}

# ---------------------------------------------------------------------------
# Burmese Zawgyi detection & Zawgyi -> Unicode conversion
# ---------------------------------------------------------------------------

# Zawgyi-exclusive code points (never appear in standard Myanmar Unicode text)
_ZAWGYI_EXCLUSIVE_RE = re.compile(
    r"[\u105A\u1060-\u1097\u1033\u1034\u107D-\u1085\u108E\u1090-\u1097]"
)
# Zawgyi uses U+1031 (vowel E) BEFORE a consonant, whereas Unicode puts it AFTER
_ZAWGYI_E_BEFORE_CONSONANT_RE = re.compile(r"\u1031[\u1000-\u1021\u103B\u107E-\u1084]")
# Zawgyi uses U+1039 for visible asat (killer), whereas Unicode uses U+103A
_ZAWGYI_ASAT_RE = re.compile(r"\u1039(?:[\s\u104A\u104B,\.!?\u1038\u1037]|$)")
# Unicode-exclusive signals: U+103A (asat) or U+103C (medial ra) or U+103E (medial ha)
_UNICODE_MYANMAR_RE = re.compile(r"[\u103A\u103C\u103E\u103F]")
_MYANMAR_BLOCK_RE = re.compile(r"[\u1000-\u109F]")


def is_zawgyi(text: str) -> bool:
    """Heuristically detect whether Burmese text is Zawgyi-One encoded."""
    if not _MYANMAR_BLOCK_RE.search(text):
        return False
    zg_score = (
        len(_ZAWGYI_EXCLUSIVE_RE.findall(text)) * 3
        + len(_ZAWGYI_E_BEFORE_CONSONANT_RE.findall(text)) * 2
        + len(_ZAWGYI_ASAT_RE.findall(text)) * 2
    )
    uni_score = len(_UNICODE_MYANMAR_RE.findall(text)) * 2
    return zg_score > uni_score and zg_score >= 2


# Core Zawgyi-One -> Myanmar Unicode substitution table (ordered rules)
_ZG2UNI_RULES: list[tuple[re.Pattern[str], str]] = [
    # Tall/short aa + asat and common ligatures
    (re.compile("\u1064"), "\u1004\u103A\u1039"),
    (re.compile("\u104E"), "\u104E\u1004\u103A\u1038"),
    (re.compile("\u1086"), "\u103F"),
    (re.compile("\u108F"), "\u1014"),
    (re.compile("\u1090"), "\u101B"),
    (re.compile("\u106A"), "\u1009"),
    (re.compile("\u106B"), "\u100A"),
    (re.compile("\u106E"), "\u100D\u1039\u100D"),
    (re.compile("\u106F"), "\u100D\u1039\u100E"),
    (re.compile("\u1091"), "\u100F\u1039\u100D"),
    (re.compile("\u1092"), "\u100B\u1039\u100C"),
    (re.compile("\u1097"), "\u100B\u1039\u100B"),
    (re.compile("\u106C"), "\u100B\u1039\u100B"),
    # Stacked consonants (U+1060..U+107C)
    (re.compile("\u1060"), "\u1039\u1000"),
    (re.compile("\u1061"), "\u1039\u1001"),
    (re.compile("\u1062"), "\u1039\u1002"),
    (re.compile("\u1063"), "\u1039\u1003"),
    (re.compile("\u1065"), "\u1039\u1005"),
    (re.compile("\u1066"), "\u1039\u1006"),
    (re.compile("\u1067"), "\u1039\u1006"),
    (re.compile("\u1068"), "\u1039\u1007"),
    (re.compile("\u1069"), "\u1039\u1008"),
    (re.compile("\u106D"), "\u1039\u100C"),
    (re.compile("\u1070"), "\u1039\u100F"),
    (re.compile("\u1071"), "\u1039\u1010"),
    (re.compile("\u1072"), "\u1039\u1010"),
    (re.compile("\u1073"), "\u1039\u1011"),
    (re.compile("\u1074"), "\u1039\u1011"),
    (re.compile("\u1075"), "\u1039\u1012"),
    (re.compile("\u1076"), "\u1039\u1013"),
    (re.compile("\u1077"), "\u1039\u1014"),
    (re.compile("\u1078"), "\u1039\u1015"),
    (re.compile("\u1079"), "\u1039\u1016"),
    (re.compile("\u107A"), "\u1039\u1017"),
    (re.compile("\u107B"), "\u1039\u1018"),
    (re.compile("\u107C"), "\u1039\u1019"),
    (re.compile("\u1085"), "\u1039\u101C"),
    (re.compile("\u1096"), "\u1039\u1010\u103D"),
    # Combined medial / vowel forms
    (re.compile("\u108A"), "\u103D\u103E"),
    (re.compile("\u1087"), "\u103E"),
    (re.compile("\u1088"), "\u103E\u102F"),
    (re.compile("\u1089"), "\u103E\u1030"),
    (re.compile("\u108B"), "\u1004\u103A\u1039\u102D"),
    (re.compile("\u108C"), "\u1004\u103A\u1039\u102E"),
    (re.compile("\u108D"), "\u1004\u103A\u1039\u1036"),
    (re.compile("\u108E"), "\u102D\u1036"),
    (re.compile("\u1033"), "\u102F"),
    (re.compile("\u1034"), "\u1030"),
    (re.compile("\u1094"), "\u1037"),
    (re.compile("\u1095"), "\u1037"),
    (re.compile("\u105A"), "\u102B\u103A"),
    # Medial Ya / Wa / Ha variants
    (re.compile("\u107D"), "\u103E"),
    (re.compile("\u103A"), "\u103B"),
    (re.compile("\u103C"), "\u103D"),
    (re.compile("\u103D"), "\u103E"),
    # Normalize all Zawgyi medial Ra glyphs to U+103C
    (re.compile("[\u103B\u107E-\u1084]"), "\u103C"),
    # Zawgyi visible asat (U+1039) -> Unicode asat (U+103A) when not before stacked consonant
    (re.compile("\u1039(?![\u1000-\u1021])"), "\u103A"),
    # Reorder pre-consonant vowel E (\u1031) and medial Ra (\u103C) to Unicode canonical order
    (
        re.compile(r"(\u1031)?(\u103C)?([\u1000-\u1021])(\u1039[\u1000-\u1021])?([\u103B\u103D\u103E]*)"),
        lambda m: (
            f"{m.group(3)}{m.group(4) or ''}{m.group(2) or ''}{m.group(5) or ''}{m.group(1) or ''}"
        ),
    ),
    # Reorder Kinzi (\u1004\u103A\u1039) before base consonant
    (
        re.compile(r"([\u1000-\u1021])(\u1004\u103A\u1039)"),
        r"\2\1",
    ),
    # Canonicalize U+1037 (dot below) / U+103A (asat) ordering
    (re.compile("\u1037\u103A"), "\u103A\u1037"),
    (re.compile("\u102F\u102D"), "\u102D\u102F"),
    (re.compile("\u1036\u102F"), "\u102F\u1036"),
]


def zawgyi_to_unicode(text: str) -> str:
    """Convert Zawgyi-One Burmese text into standard Myanmar Unicode."""
    out = text
    for pattern, replacement in _ZG2UNI_RULES:
        out = pattern.sub(replacement, out)
    return out


# ---------------------------------------------------------------------------
# Timestamp helpers & SRT / ASS parsing
# ---------------------------------------------------------------------------

_SRT_TIME_RE = re.compile(
    r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})"
)
_HTML_TAG_RE = re.compile(r"<[^>]+>")


def _hms_ms_to_sec(h: str, m: str, s: str, ms: str) -> float:
    ms_val = int(ms.ljust(3, "0")[:3])
    return int(h) * 3600 + int(m) * 60 + int(s) + ms_val / 1000.0


def sec_to_srt_time(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    h, rem = divmod(ms_total, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def sec_to_ass_time(seconds: float) -> str:
    cs_total = max(0, int(round(seconds * 100)))
    h, rem = divmod(cs_total, 360_000)
    m, rem = divmod(rem, 6000)
    s, cs = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def decode_subtitle_bytes(raw: bytes) -> tuple[str, str]:
    """Decode raw subtitle bytes with UTF-8 priority and charset-normalizer fallback."""
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig"), "utf-8-sig"
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        best = from_bytes(raw).best()
        if best is not None:
            return str(best), best.encoding or "unknown"
        return raw.decode("utf-8", errors="replace"), "utf-8-replace"


def parse_srt_text(content: str) -> list[SubtitleCue]:
    """Parse SRT content into SubtitleCue entries."""
    normalized = content.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        return []

    blocks = re.split(r"\n\s*\n", normalized)
    cues: list[SubtitleCue] = []
    idx = 1
    for block in blocks:
        lines = [ln.strip("\ufeff") for ln in block.split("\n") if ln.strip() != ""]
        if not lines:
            continue
        time_line_idx = -1
        match = None
        for i, ln in enumerate(lines[:2]):
            m = _SRT_TIME_RE.search(ln)
            if m:
                time_line_idx = i
                match = m
                break
        if match is None:
            continue
        start_sec = _hms_ms_to_sec(*match.groups()[:4])
        end_sec = _hms_ms_to_sec(*match.groups()[4:8])
        text_lines = lines[time_line_idx + 1 :]
        text = "\n".join(_HTML_TAG_RE.sub("", t).strip() for t in text_lines).strip()
        if not text:
            continue
        cues.append(
            SubtitleCue(
                index=idx,
                start_sec=start_sec,
                end_sec=max(start_sec + 0.05, end_sec),
                original_text=text,
            )
        )
        idx += 1
    return cues


def parse_ass_text(content: str) -> list[SubtitleCue]:
    """Parse basic ASS/SSA Dialogue events into SubtitleCue entries."""
    cues: list[SubtitleCue] = []
    idx = 1
    for line in content.splitlines():
        if not line.startswith("Dialogue:"):
            continue
        parts = line.split(":", 1)[1].split(",", 9)
        if len(parts) < 10:
            continue
        start_str, end_str, raw_text = parts[1].strip(), parts[2].strip(), parts[9].strip()
        try:
            start_sec = _parse_ass_time(start_str)
            end_sec = _parse_ass_time(end_str)
        except ValueError:
            continue
        # Strip override tags {\...} and convert \N to newline
        clean = re.sub(r"\{[^}]*\}", "", raw_text)
        clean = clean.replace(r"\N", "\n").replace(r"\n", "\n").strip()
        if not clean:
            continue
        cues.append(
            SubtitleCue(
                index=idx,
                start_sec=start_sec,
                end_sec=max(start_sec + 0.05, end_sec),
                original_text=clean,
            )
        )
        idx += 1
    return cues


def _parse_ass_time(ts: str) -> float:
    m = re.match(r"(\d+):(\d{2}):(\d{2})[.](\d{1,3})", ts)
    if not m:
        raise ValueError(f"Invalid ASS timestamp: {ts}")
    h, mi, s, frac = m.groups()
    frac_sec = int(frac) / (10 ** len(frac))
    return int(h) * 3600 + int(mi) * 60 + int(s) + frac_sec


def parse_subtitle_file(
    srt_path: str | Path,
    *,
    auto_convert_zawgyi: bool = True,
) -> tuple[list[SubtitleCue], str, bool, bool]:
    """Load an SRT or ASS file and optionally convert Zawgyi Burmese to Unicode."""
    path = Path(srt_path)
    if not path.exists():
        raise FileNotFoundError(f"Subtitle file not found: {path}")

    raw = path.read_bytes()
    text, encoding = decode_subtitle_bytes(raw)
    zg_detected = is_zawgyi(text)
    zg_converted = False
    if zg_detected and auto_convert_zawgyi:
        text = zawgyi_to_unicode(text)
        zg_converted = True

    if path.suffix.lower() in (".ass", ".ssa"):
        cues = parse_ass_text(text)
    else:
        cues = parse_srt_text(text)

    return cues, encoding, zg_detected, zg_converted


# ---------------------------------------------------------------------------
# Styled ASS generation & SRT export
# ---------------------------------------------------------------------------


def hex_to_ass_color(hex_color: str, opacity: float = 1.0) -> str:
    """Convert #RRGGBB + opacity (0..1, 1=opaque) to ASS &HAABBGGRR."""
    clean = hex_color.strip().lstrip("#")
    if len(clean) == 3:
        clean = "".join(c * 2 for c in clean)
    if len(clean) != 6:
        clean = "FFFFFF"
    r, g, b = clean[0:2], clean[2:4], clean[4:6]
    # ASS alpha: 00 = fully opaque, FF = fully transparent
    alpha_val = max(0, min(255, int(round((1.0 - max(0.0, min(1.0, opacity))) * 255))))
    return f"&H{alpha_val:02X}{b.upper()}{g.upper()}{r.upper()}"


def escape_ass_text(text: str) -> str:
    """Escape text for ASS Dialogue lines while preserving line breaks."""
    safe = text.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}")
    return safe.replace("\r\n", "\n").replace("\r", "\n").replace("\n", r"\N")


def resolve_font_for_language(style: SubtitleStyle, target_language: LanguageCode | None) -> str:
    """Pick an appropriate Unicode font when style still uses the generic default."""
    if target_language == "my" and style.font_name in ("Noto Sans", "Arial", "Inter", ""):
        return LANGUAGE_DEFAULT_FONTS["my"]
    if target_language == "zh" and style.font_name in ("Noto Sans", "Arial", "Inter", ""):
        return LANGUAGE_DEFAULT_FONTS["zh"]
    if target_language == "ja" and style.font_name in ("Noto Sans", "Arial", "Inter", ""):
        return LANGUAGE_DEFAULT_FONTS["ja"]
    return style.font_name or LANGUAGE_DEFAULT_FONTS.get(target_language or "en", "Noto Sans")


def generate_ass_content(
    cues: Iterable[SubtitleCue],
    *,
    video_width: int,
    video_height: int,
    style: SubtitleStyle,
    use_translated: bool = False,
    target_language: LanguageCode | None = None,
    cover_up: CoverUpConfig | None = None,
) -> str:
    """Build a styled ASS subtitle script matched to video resolution."""
    font_name = resolve_font_for_language(style, target_language)

    # Determine border style & background color:
    # BorderStyle=4 (libass unified bounding box) prevents per-line translucent box overlap!
    use_opaque_box = style.box_enabled or (cover_up is not None and cover_up.mode == "opaque_box")
    border_style = 4 if use_opaque_box else 1

    primary_col = hex_to_ass_color(style.primary_color, 1.0)
    if use_opaque_box:
        box_hex = cover_up.color if (cover_up and cover_up.mode == "opaque_box") else style.box_color
        box_op = cover_up.opacity if (cover_up and cover_up.mode == "opaque_box") else style.box_opacity
        outline_col = hex_to_ass_color(style.outline_color, 1.0)
        back_col = hex_to_ass_color(box_hex, box_op)
        outline_w = 0.0
        shadow_d = max(8.0, round(style.font_size * 0.24, 1))
    else:
        outline_col = hex_to_ass_color(style.outline_color, 1.0)
        back_col = hex_to_ass_color("#000000", 0.55)
        outline_w = style.outline_width
        shadow_d = style.shadow_depth

    # Position over ROI if cover_up ROI is provided and alignment is bottom (1, 2, 3)
    margin_v = style.margin_v
    if cover_up is not None and cover_up.mode != "none":
        _, py, _, ph = cover_up.roi.to_pixels(video_width, video_height)
        roi_bottom_margin = max(0, video_height - (py + ph))
        if style.alignment in (1, 2, 3):
            margin_v = max(0, roi_bottom_margin + int(ph * 0.12))

    bold_flag = -1 if style.bold else 0
    italic_flag = -1 if style.italic else 0

    header = [
        "[Script Info]",
        "Title: SubForge Generated Subtitles",
        "ScriptType: v4.00+",
        f"PlayResX: {video_width}",
        f"PlayResY: {video_height}",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        (
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
            "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
            "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
            "Alignment, MarginL, MarginR, MarginV, Encoding"
        ),
        (
            f"Style: Default,{font_name},{style.font_size},{primary_col},&H000000FF,"
            f"{outline_col},{back_col},{bold_flag},{italic_flag},0,0,"
            f"100,100,0,0,{border_style},{outline_w:.1f},{shadow_d:.1f},"
            f"{style.alignment},{style.margin_l},{style.margin_r},{margin_v},1"
        ),
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]

    events: list[str] = []
    for cue in cues:
        raw_text = (cue.translated_text if use_translated and cue.translated_text.strip() else cue.original_text).strip()
        if not raw_text:
            continue
        start_ass = sec_to_ass_time(cue.start_sec)
        end_ass = sec_to_ass_time(max(cue.start_sec + 0.05, cue.end_sec))
        events.append(f"Dialogue: 0,{start_ass},{end_ass},Default,,0,0,0,,{escape_ass_text(raw_text)}")

    return "\n".join(header + events) + "\n"


def write_ass_file(content: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    # UTF-8 with BOM ensures libass on Windows always detects UTF-8 cleanly
    dest.write_text(content, encoding="utf-8-sig")
    return dest


def export_srt_content(cues: Iterable[SubtitleCue], *, use_translated: bool = True) -> str:
    blocks: list[str] = []
    idx = 1
    for cue in cues:
        text = (cue.translated_text if use_translated and cue.translated_text.strip() else cue.original_text).strip()
        if not text:
            continue
        blocks.append(f"{idx}\n{sec_to_srt_time(cue.start_sec)} --> {sec_to_srt_time(cue.end_sec)}\n{text}")
        idx += 1
    return "\n\n".join(blocks) + ("\n" if blocks else "")
