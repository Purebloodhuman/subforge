/** Tauri v2 desktop bridge with clean browser-mode fallback for development. */

export interface BackendConnection {
  baseUrl: string;
  token: string | null;
}

export function isTauriRuntime(): boolean {
  return typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
}

export async function resolveBackendConnection(): Promise<BackendConnection> {
  if (isTauriRuntime()) {
    try {
      const { invoke } = await import("@tauri-apps/api/core");
      const cfg = await invoke<{ base_url: string; token: string | null }>("get_backend_config");
      return { baseUrl: cfg.base_url, token: cfg.token };
    } catch (err) {
      console.warn("Falling back to default localhost backend:", err);
    }
  }
  return {
    baseUrl: import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8765",
    token: null,
  };
}

export async function pickVideoFileNative(): Promise<string | null> {
  if (!isTauriRuntime()) return null;
  const { open } = await import("@tauri-apps/plugin-dialog");
  const selected = await open({
    multiple: false,
    title: "Select Video File",
    filters: [{ name: "Video", extensions: ["mp4", "mkv", "mov", "avi", "webm", "m4v", "ts"] }],
  });
  return typeof selected === "string" ? selected : null;
}

export async function pickSubtitleFileNative(): Promise<string | null> {
  if (!isTauriRuntime()) return null;
  const { open } = await import("@tauri-apps/plugin-dialog");
  const selected = await open({
    multiple: false,
    title: "Select Subtitle File",
    filters: [{ name: "Subtitles", extensions: ["srt", "ass", "ssa"] }],
  });
  return typeof selected === "string" ? selected : null;
}

export async function pickSaveVideoNative(defaultPath?: string): Promise<string | null> {
  if (isTauriRuntime()) {
    const { save } = await import("@tauri-apps/plugin-dialog");
    const selected = await save({
      title: "Save Encoded Video",
      defaultPath,
      filters: [{ name: "MP4 Video", extensions: ["mp4"] }],
    });
    return typeof selected === "string" ? selected : null;
  }
  const { browseSavePathBackend } = await import("../api/client");
  return browseSavePathBackend(defaultPath || "", "Save Encoded Video", ".mp4");
}

export async function pickSaveSrtNative(defaultPath?: string): Promise<string | null> {
  if (isTauriRuntime()) {
    const { save } = await import("@tauri-apps/plugin-dialog");
    const selected = await save({
      title: "Export SRT Subtitle",
      defaultPath,
      filters: [{ name: "SubRip Subtitle", extensions: ["srt"] }],
    });
    return typeof selected === "string" ? selected : null;
  }
  const { browseSavePathBackend } = await import("../api/client");
  return browseSavePathBackend(defaultPath || "", "Export SRT Subtitle", ".srt");
}

export async function revealInExplorer(path: string): Promise<void> {
  if (isTauriRuntime()) {
    try {
      const { invoke } = await import("@tauri-apps/api/core");
      await invoke("reveal_in_explorer", { path });
      return;
    } catch (err) {
      console.warn("Could not reveal in explorer:", err);
    }
  }
  try {
    const { revealInExplorerBackend } = await import("../api/client");
    await revealInExplorerBackend(path);
  } catch (err) {
    console.warn("Could not reveal in explorer:", err);
  }
}
