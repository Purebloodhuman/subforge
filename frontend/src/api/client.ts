import type {
  CoverUpConfig,
  EncoderPreference,
  Flow2Draft,
  Flow2DraftSummary,
  JobSnapshot,
  LanguageCode,
  MediaProbeResponse,
  OCREngineType,
  ParseSubtitleResponse,
  ProviderType,
  QualityPreset,
  ROIBox,
  SettingsResponse,
  SubtitleCue,
  SubtitleStyle,
} from "../types";
import { resolveBackendConnection, type BackendConnection } from "../utils/tauri";

let cachedConn: BackendConnection | null = null;

export async function getConnection(): Promise<BackendConnection> {
  if (!cachedConn) {
    cachedConn = await resolveBackendConnection();
  }
  return cachedConn;
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const conn = await getConnection();
  const headers = new Headers(init?.headers || {});
  if (conn.token) {
    headers.set("X-App-Token", conn.token);
  }
  if (!(init?.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const resp = await fetch(`${conn.baseUrl}${path}`, { ...init, headers });
  if (!resp.ok) {
    let detail = `${resp.status} ${resp.statusText}`;
    try {
      const errJson = await resp.json();
      if (errJson?.detail) detail = String(errJson.detail);
    } catch {
      // ignore non-JSON errors
    }
    throw new Error(detail);
  }
  return (await resp.json()) as T;
}

export function buildMediaUrl(conn: BackendConnection, endpoint: string, filePath: string): string {
  const params = new URLSearchParams({ path: filePath });
  if (conn.token) params.set("token", conn.token);
  return `${conn.baseUrl}${endpoint}?${params.toString()}`;
}

export async function uploadTempFile(file: File): Promise<{ path: string; filename: string }> {
  const form = new FormData();
  form.append("file", file);
  return apiFetch("/api/media/upload-temp", { method: "POST", body: form });
}

export async function probeVideo(videoPath: string): Promise<MediaProbeResponse> {
  return apiFetch("/api/media/probe", {
    method: "POST",
    body: JSON.stringify({ video_path: videoPath }),
  });
}

export async function parseSubtitle(
  srtPath: string,
  autoConvertZawgyi = true
): Promise<ParseSubtitleResponse> {
  return apiFetch("/api/media/parse-subtitle", {
    method: "POST",
    body: JSON.stringify({ srt_path: srtPath, auto_convert_zawgyi: autoConvertZawgyi }),
  });
}

export async function renderPreviewFrame(payload: {
  video_path: string;
  timestamp_sec: number;
  srt_path?: string | null;
  cues?: SubtitleCue[] | null;
  use_translated?: boolean;
  style: SubtitleStyle;
  cover_up?: CoverUpConfig | null;
  target_language?: LanguageCode | null;
  auto_convert_zawgyi?: boolean;
}): Promise<string> {
  const conn = await getConnection();
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (conn.token) headers["X-App-Token"] = conn.token;

  const resp = await fetch(`${conn.baseUrl}/api/media/preview-frame`, {
    method: "POST",
    headers,
    body: JSON.stringify(payload),
  });
  if (!resp.ok) {
    const text = await resp.text();
    throw new Error(text || "Failed to render preview frame");
  }
  const blob = await resp.blob();
  return URL.createObjectURL(blob);
}

export async function startFlow1Encode(payload: {
  video_path: string;
  srt_path?: string | null;
  cues?: SubtitleCue[] | null;
  output_path: string;
  style: SubtitleStyle;
  target_language?: LanguageCode | null;
  auto_convert_zawgyi: boolean;
  encoder: EncoderPreference;
  quality: QualityPreset;
}): Promise<JobSnapshot> {
  return apiFetch("/api/flow1/encode", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function startFlow2Extract(payload: {
  video_path: string;
  roi: ROIBox;
  source_language: LanguageCode;
  target_language: LanguageCode;
  ocr_engine: OCREngineType;
  translation_provider: ProviderType;
  sample_fps: number;
  preprocess_crops: boolean;
  run_translation: boolean;
  auto_encode: boolean;
  output_path?: string | null;
  cover_up?: CoverUpConfig | null;
  style: SubtitleStyle;
  encoder: EncoderPreference;
  quality: QualityPreset;
}): Promise<JobSnapshot> {
  return apiFetch("/api/flow2/extract", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function startFlow2Translate(payload: {
  cues: SubtitleCue[];
  source_language: LanguageCode;
  target_language: LanguageCode;
  provider: ProviderType;
  cue_indices?: number[] | null;
}): Promise<JobSnapshot> {
  return apiFetch("/api/flow2/translate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function startFlow2Encode(payload: {
  video_path: string;
  cues: SubtitleCue[];
  output_path: string;
  cover_up: CoverUpConfig;
  style: SubtitleStyle;
  target_language: LanguageCode;
  encoder: EncoderPreference;
  quality: QualityPreset;
}): Promise<JobSnapshot> {
  return apiFetch("/api/flow2/encode", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function exportSrtToDisk(
  cues: SubtitleCue[],
  outputPath: string,
  useTranslated: boolean
): Promise<{ output_path: string; cue_count: number }> {
  return apiFetch("/api/flow2/export-srt", {
    method: "POST",
    body: JSON.stringify({ cues, output_path: outputPath, use_translated: useTranslated }),
  });
}

export async function exportSrtText(cues: SubtitleCue[], useTranslated: boolean): Promise<string> {
  const conn = await getConnection();
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (conn.token) headers["X-App-Token"] = conn.token;
  const resp = await fetch(`${conn.baseUrl}/api/flow2/export-srt-text`, {
    method: "POST",
    headers,
    body: JSON.stringify({ cues, output_path: "unused.srt", use_translated: useTranslated }),
  });
  if (!resp.ok) throw new Error("Failed to export SRT");
  return resp.text();
}

export async function cancelJob(jobId: string): Promise<void> {
  await apiFetch(`/api/jobs/${jobId}/cancel`, { method: "POST" });
}

export async function subscribeToJob(
  jobId: string,
  onUpdate: (snap: JobSnapshot) => void
): Promise<() => void> {
  const conn = await getConnection();
  const params = new URLSearchParams();
  if (conn.token) params.set("token", conn.token);
  const url = `${conn.baseUrl}/api/jobs/${jobId}/events${params.toString() ? `?${params}` : ""}`;
  const es = new EventSource(url);
  es.onmessage = (ev) => {
    try {
      const snap = JSON.parse(ev.data) as JobSnapshot;
      onUpdate(snap);
      if (snap.status === "completed" || snap.status === "failed" || snap.status === "cancelled") {
        es.close();
      }
    } catch {
      // ignore parse errors
    }
  };
  es.onerror = () => {
    es.close();
  };
  return () => es.close();
}

export async function fetchSettings(): Promise<SettingsResponse> {
  return apiFetch("/api/settings");
}

export async function updateSettings(patch: Record<string, unknown>): Promise<SettingsResponse> {
  return apiFetch("/api/settings", {
    method: "PUT",
    body: JSON.stringify(patch),
  });
}

export async function testProvider(provider: ProviderType): Promise<{ ok: boolean; response: unknown }> {
  return apiFetch("/api/settings/test-provider", {
    method: "POST",
    body: JSON.stringify({ provider }),
  });
}

export async function startDownloadSurya(): Promise<JobSnapshot> {
  return apiFetch("/api/models/download-surya", { method: "POST" });
}

export async function listFlow2Drafts(): Promise<Flow2DraftSummary[]> {
  return apiFetch("/api/flow2/drafts");
}

export async function getFlow2Draft(draftId: string): Promise<Flow2Draft> {
  return apiFetch(`/api/flow2/drafts/${encodeURIComponent(draftId)}`);
}

export async function saveFlow2Draft(draft: Flow2Draft): Promise<Flow2Draft> {
  return apiFetch(`/api/flow2/drafts/${encodeURIComponent(draft.draft_id)}`, {
    method: "PUT",
    body: JSON.stringify(draft),
  });
}

export async function deleteFlow2Draft(draftId: string): Promise<void> {
  await apiFetch(`/api/flow2/drafts/${encodeURIComponent(draftId)}`, {
    method: "DELETE",
  });
}

export async function browseSavePathBackend(
  defaultPath = "",
  title = "Save Encoded Video",
  defaultExt = ".mp4"
): Promise<string | null> {
  const res = await apiFetch<{ path: string | null }>("/api/media/browse-save", {
    method: "POST",
    body: JSON.stringify({ default_path: defaultPath, title, default_ext: defaultExt }),
  });
  return res.path || null;
}

export async function revealInExplorerBackend(path: string): Promise<void> {
  await apiFetch("/api/media/reveal", {
    method: "POST",
    body: JSON.stringify({ path }),
  });
}
