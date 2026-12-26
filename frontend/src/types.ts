export type LanguageCode = "en" | "zh" | "ja" | "my";

export type ProviderType =
  | "gemini_api"
  | "openrouter_api"
  | "codex_cli"
  | "claude_cli"
  | "gemini_cli"
  | "custom_cli";

export type OCREngineType =
  | "auto"
  | "rapidocr"
  | "surya_gguf"
  | "gemini_api"
  | "openrouter_api"
  | "codex_cli"
  | "claude_cli"
  | "gemini_cli"
  | "custom_cli";

export type EncoderPreference = "auto" | "h264_nvenc" | "h264_qsv" | "h264_amf" | "libx264";
export type QualityPreset = "match_source" | "fast" | "balanced" | "high";
export type CoverUpMode = "none" | "solid_bar" | "blur" | "opaque_box";
export type JobStatus = "queued" | "running" | "completed" | "failed" | "cancelled";

export interface ROIBox {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface SubtitleStyle {
  font_name: string;
  font_size: number;
  primary_color: string;
  outline_color: string;
  outline_width: number;
  shadow_depth: number;
  alignment: number;
  margin_v: number;
  margin_l: number;
  margin_r: number;
  bold: boolean;
  italic: boolean;
  box_enabled: boolean;
  box_color: string;
  box_opacity: number;
}

export interface CoverUpConfig {
  mode: CoverUpMode;
  roi: ROIBox;
  color: string;
  opacity: number;
  blur_radius: number;
}

export interface SubtitleCue {
  index: number;
  start_sec: number;
  end_sec: number;
  original_text: string;
  translated_text: string;
  thumbnail_path?: string | null;
  confidence?: number | null;
}

export interface Flow2Draft {
  draft_id: string;
  title: string;
  video_path: string;
  source_language: LanguageCode;
  target_language: LanguageCode;
  ocr_engine: OCREngineType;
  translation_provider: ProviderType;
  roi: ROIBox;
  cover_up: CoverUpConfig;
  style: SubtitleStyle;
  output_path: string;
  cues: SubtitleCue[];
  created_at: number;
  updated_at: number;
}

export interface Flow2DraftSummary {
  draft_id: string;
  title: string;
  video_path: string;
  video_exists: boolean;
  source_language: LanguageCode;
  target_language: LanguageCode;
  cue_count: number;
  translated_count: number;
  created_at: number;
  updated_at: number;
}

export interface MediaProbeResponse {
  video_path: string;
  filename: string;
  width: number;
  height: number;
  duration_sec: number;
  fps: number;
  video_codec: string;
  audio_codec: string | null;
  video_bitrate_bps?: number | null;
  file_size_bytes: number;
  native_playable: boolean;
}

export interface ParseSubtitleResponse {
  srt_path: string;
  cue_count: number;
  detected_encoding: string;
  zawgyi_detected: boolean;
  zawgyi_converted: boolean;
  cues: SubtitleCue[];
}

export interface JobSnapshot {
  job_id: string;
  kind: string;
  status: JobStatus;
  stage: string;
  progress: number;
  fps?: number | null;
  eta_sec?: number | null;
  message: string;
  result?: Record<string, unknown> | null;
  error?: string | null;
  created_at: number;
  updated_at: number;
}

export interface ProviderSettings {
  gemini_model: string;
  openrouter_model: string;
  codex_path: string;
  codex_model: string;
  claude_path: string;
  claude_model: string;
  gemini_cli_path: string;
  gemini_cli_model: string;
  custom_cli_command: string;
  custom_cli_vision_command: string;
  default_translation_provider: ProviderType;
  default_ocr_engine: OCREngineType;
  encoder_preference: EncoderPreference;
  quality_preset: QualityPreset;
  surya_use_gpu: boolean;
  surya_preprocess_crops: boolean;
}

export interface CLIStatus {
  available: boolean;
  path: string;
  command: string;
}

export interface ModelsStatus {
  models_dir: string;
  rapidocr: { ready: boolean; note: string };
  surya_burmese_gguf: {
    repo: string;
    ready: boolean;
    model_path: string;
    mmproj_path: string;
    size_bytes: number;
    llama_server_ready: boolean;
    llama_server_path: string;
  };
}

export interface SettingsResponse {
  settings: ProviderSettings;
  has_gemini_api_key: boolean;
  has_openrouter_api_key: boolean;
  detected_clis: Record<string, CLIStatus>;
  available_encoders: string[];
  fonts: string[];
  models: ModelsStatus;
}

export const DEFAULT_STYLE: SubtitleStyle = {
  font_name: "Noto Sans",
  font_size: 42,
  primary_color: "#FFFFFF",
  outline_color: "#000000",
  outline_width: 2.5,
  shadow_depth: 1.0,
  alignment: 2,
  margin_v: 36,
  margin_l: 24,
  margin_r: 24,
  bold: false,
  italic: false,
  box_enabled: false,
  box_color: "#000000",
  box_opacity: 0.78,
};

export const DEFAULT_ROI: ROIBox = {
  x: 0.06,
  y: 0.78,
  w: 0.88,
  h: 0.17,
};

export const LANGUAGE_LABELS: Record<LanguageCode, string> = {
  en: "English",
  zh: "Chinese (中文)",
  ja: "Japanese (日本語)",
  my: "Burmese (မြန်မာ)",
};

export const PROVIDER_LABELS: Record<ProviderType, string> = {
  gemini_api: "Gemini API",
  openrouter_api: "OpenRouter API",
  codex_cli: "Codex CLI (Local)",
  claude_cli: "Claude Code CLI (Local)",
  gemini_cli: "Gemini CLI (Local)",
  custom_cli: "Antigravity / Custom CLI",
};

export const OCR_ENGINE_LABELS: Record<OCREngineType, string> = {
  auto: "Auto (RapidOCR / Surya Burmese)",
  rapidocr: "RapidOCR (Offline EN / ZH / JA)",
  surya_gguf: "Surya Burmese GGUF (Offline)",
  gemini_api: "Gemini Vision API",
  openrouter_api: "OpenRouter Vision API",
  codex_cli: "Codex CLI Vision (Local)",
  claude_cli: "Claude Code CLI Vision (Local)",
  gemini_cli: "Gemini CLI Vision (Local)",
  custom_cli: "Antigravity / Custom CLI Vision",
};
