"""Pydantic schemas shared across SubForge API endpoints and services."""

from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field

LanguageCode = Literal["en", "zh", "ja", "my"]
SourceLanguageCode = Literal["auto", "en", "zh", "ja", "my"]

ProviderType = Literal[
    "gemini_api",
    "openrouter_api",
    "codex_cli",
    "claude_cli",
    "gemini_cli",
    "custom_cli",
]

OCREngineType = Literal[
    "auto",
    "rapidocr",
    "surya_gguf",
    "gemini_api",
    "openrouter_api",
    "codex_cli",
    "claude_cli",
    "gemini_cli",
    "custom_cli",
]

EncoderPreference = Literal["auto", "h264_nvenc", "h264_qsv", "h264_amf", "libx264"]
QualityPreset = Literal["match_source", "fast", "balanced", "high"]
CoverUpMode = Literal["none", "solid_bar", "blur", "opaque_box"]
JobStatus = Literal["queued", "running", "completed", "failed", "cancelled"]


class ROIBox(BaseModel):
    """Normalized [0..1] rectangle marking the subtitle region."""

    x: float = Field(0.05, ge=0.0, le=1.0)
    y: float = Field(0.78, ge=0.0, le=1.0)
    w: float = Field(0.90, gt=0.0, le=1.0)
    h: float = Field(0.18, gt=0.0, le=1.0)

    def to_pixels(self, width: int, height: int) -> tuple[int, int, int, int]:
        px = max(0, min(width - 2, int(round(self.x * width))))
        py = max(0, min(height - 2, int(round(self.y * height))))
        pw = max(2, min(width - px, int(round(self.w * width))))
        ph = max(2, min(height - py, int(round(self.h * height))))
        # Make dimensions even for FFmpeg yuv420p filters
        pw = pw if pw % 2 == 0 else max(2, pw - 1)
        ph = ph if ph % 2 == 0 else max(2, ph - 1)
        return px, py, pw, ph


class SubtitleStyle(BaseModel):
    font_name: str = "Noto Sans"
    font_size: int = Field(42, ge=12, le=160)
    primary_color: str = "#FFFFFF"
    outline_color: str = "#000000"
    outline_width: float = Field(2.5, ge=0.0, le=12.0)
    shadow_depth: float = Field(1.0, ge=0.0, le=10.0)
    alignment: int = Field(2, ge=1, le=9)
    margin_v: int = Field(36, ge=0, le=600)
    margin_l: int = Field(24, ge=0, le=400)
    margin_r: int = Field(24, ge=0, le=400)
    bold: bool = False
    italic: bool = False
    box_enabled: bool = False
    box_color: str = "#000000"
    box_opacity: float = Field(0.75, ge=0.0, le=1.0)


class CoverUpConfig(BaseModel):
    mode: CoverUpMode = "solid_bar"
    roi: ROIBox = Field(default_factory=ROIBox)
    color: str = "#000000"
    opacity: float = Field(0.9, ge=0.0, le=1.0)
    blur_radius: int = Field(14, ge=2, le=50)


class SubtitleCue(BaseModel):
    index: int
    start_sec: float = Field(ge=0.0)
    end_sec: float = Field(ge=0.0)
    original_text: str = ""
    translated_text: str = ""
    thumbnail_path: str | None = None
    confidence: float | None = None


class MediaProbeRequest(BaseModel):
    video_path: str


class MediaProbeResponse(BaseModel):
    video_path: str
    filename: str
    width: int
    height: int
    duration_sec: float
    fps: float
    video_codec: str
    audio_codec: str | None = None
    video_bitrate_bps: int | None = None
    file_size_bytes: int
    native_playable: bool = True


class PreviewFrameRequest(BaseModel):
    video_path: str
    timestamp_sec: float = Field(0.0, ge=0.0)
    srt_path: str | None = None
    cues: list[SubtitleCue] | None = None
    use_translated: bool = False
    style: SubtitleStyle = Field(default_factory=SubtitleStyle)
    cover_up: CoverUpConfig | None = None
    target_language: LanguageCode | None = None
    auto_convert_zawgyi: bool = True


class ParseSubtitleRequest(BaseModel):
    srt_path: str
    auto_convert_zawgyi: bool = True


class ParseSubtitleResponse(BaseModel):
    srt_path: str
    cue_count: int
    detected_encoding: str
    zawgyi_detected: bool
    zawgyi_converted: bool
    cues: list[SubtitleCue]


class Flow1EncodeRequest(BaseModel):
    video_path: str
    srt_path: str | None = None
    cues: list[SubtitleCue] | None = None
    output_path: str
    style: SubtitleStyle = Field(default_factory=SubtitleStyle)
    target_language: LanguageCode | None = None
    auto_convert_zawgyi: bool = True
    encoder: EncoderPreference = "auto"
    quality: QualityPreset = "match_source"


class Flow2ExtractRequest(BaseModel):
    video_path: str
    roi: ROIBox = Field(default_factory=ROIBox)
    source_language: LanguageCode = "zh"
    target_language: LanguageCode = "en"
    ocr_engine: OCREngineType = "auto"
    translation_provider: ProviderType = "gemini_api"
    sample_fps: float = Field(2.5, ge=0.5, le=6.0)
    preprocess_crops: bool = True
    run_translation: bool = True
    auto_encode: bool = False
    output_path: str | None = None
    cover_up: CoverUpConfig | None = None
    style: SubtitleStyle = Field(default_factory=SubtitleStyle)
    encoder: EncoderPreference = "auto"
    quality: QualityPreset = "match_source"


class Flow2TranslateRequest(BaseModel):
    cues: list[SubtitleCue]
    source_language: LanguageCode
    target_language: LanguageCode
    provider: ProviderType = "gemini_api"
    cue_indices: list[int] | None = None  # None means translate all


class Flow2EncodeRequest(BaseModel):
    video_path: str
    cues: list[SubtitleCue]
    output_path: str
    cover_up: CoverUpConfig = Field(default_factory=CoverUpConfig)
    style: SubtitleStyle = Field(default_factory=SubtitleStyle)
    target_language: LanguageCode = "en"
    encoder: EncoderPreference = "auto"
    quality: QualityPreset = "match_source"


class ExportSrtRequest(BaseModel):
    cues: list[SubtitleCue]
    output_path: str
    use_translated: bool = True


class Flow2Draft(BaseModel):
    draft_id: str
    title: str
    video_path: str
    source_language: LanguageCode = "zh"
    target_language: LanguageCode = "my"
    ocr_engine: OCREngineType = "auto"
    translation_provider: ProviderType = "gemini_api"
    roi: ROIBox = Field(default_factory=ROIBox)
    cover_up: CoverUpConfig = Field(default_factory=CoverUpConfig)
    style: SubtitleStyle = Field(default_factory=SubtitleStyle)
    output_path: str = ""
    cues: list[SubtitleCue] = Field(default_factory=list)
    created_at: float = 0.0
    updated_at: float = 0.0


class Flow2DraftSummary(BaseModel):
    draft_id: str
    title: str
    video_path: str
    video_exists: bool
    source_language: LanguageCode
    target_language: LanguageCode
    cue_count: int
    translated_count: int
    created_at: float
    updated_at: float


class JobSnapshot(BaseModel):
    job_id: str
    kind: str
    status: JobStatus
    stage: str = ""
    progress: float = 0.0  # 0..100
    fps: float | None = None
    eta_sec: float | None = None
    message: str = ""
    result: dict[str, Any] | None = None
    error: str | None = None
    created_at: float
    updated_at: float


class SettingsUpdateRequest(BaseModel):
    gemini_api_key: str | None = None
    openrouter_api_key: str | None = None
    gemini_model: str | None = None
    openrouter_model: str | None = None
    codex_path: str | None = None
    codex_model: str | None = None
    claude_path: str | None = None
    claude_model: str | None = None
    gemini_cli_path: str | None = None
    gemini_cli_model: str | None = None
    custom_cli_command: str | None = None
    custom_cli_vision_command: str | None = None
    default_translation_provider: str | None = None
    default_ocr_engine: str | None = None
    encoder_preference: str | None = None
    quality_preset: str | None = None
    surya_use_gpu: bool | None = None
    surya_preprocess_crops: bool | None = None


class ProviderTestRequest(BaseModel):
    provider: ProviderType
