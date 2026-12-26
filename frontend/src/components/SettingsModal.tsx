import React, { useEffect, useState } from "react";
import {
  CheckCircle,
  CloudArrowDown,
  Cpu,
  Key,
  TerminalWindow,
  X,
} from "@phosphor-icons/react";
import {
  cancelJob,
  startDownloadSurya,
  subscribeToJob,
  testProvider,
  updateSettings,
} from "../api/client";
import type { JobSnapshot, ProviderType, SettingsResponse } from "../types";
import { formatBytes } from "../utils/time";
import { JobProgressBar } from "./JobProgressBar";

interface Props {
  open: boolean;
  onClose: () => void;
  data: SettingsResponse | null;
  onRefresh: () => Promise<void>;
}

type SettingsTab = "apis" | "clis" | "models" | "encoding";

export const SettingsModal: React.FC<Props> = ({ open, onClose, data, onRefresh }) => {
  const [tab, setTab] = useState<SettingsTab>("apis");
  const [geminiKey, setGeminiKey] = useState("");
  const [openrouterKey, setOpenrouterKey] = useState("");
  const [geminiModel, setGeminiModel] = useState("gemini-2.5-flash");
  const [openrouterModel, setOpenrouterModel] = useState("google/gemini-2.5-flash");
  const [codexPath, setCodexPath] = useState("");
  const [codexModel, setCodexModel] = useState("");
  const [claudePath, setClaudePath] = useState("");
  const [claudeModel, setClaudeModel] = useState("");
  const [geminiCliPath, setGeminiCliPath] = useState("");
  const [customCmd, setCustomCmd] = useState("");
  const [customVisionCmd, setCustomVisionCmd] = useState("");
  const [encoderPref, setEncoderPref] = useState("auto");
  const [qualityPreset, setQualityPreset] = useState("match_source");
  const [suryaUseGpu, setSuryaUseGpu] = useState(true);
  const [suryaPreprocess, setSuryaPreprocess] = useState(true);

  const [saving, setSaving] = useState(false);
  const [saveNotice, setSaveNotice] = useState<string | null>(null);
  const [testResult, setTestResult] = useState<Record<string, string>>({});
  const [testingProvider, setTestingProvider] = useState<string | null>(null);
  const [downloadJob, setDownloadJob] = useState<JobSnapshot | null>(null);

  useEffect(() => {
    if (!data) return;
    const s = data.settings;
    setGeminiModel(s.gemini_model);
    setOpenrouterModel(s.openrouter_model);
    setCodexPath(s.codex_path);
    setCodexModel(s.codex_model);
    setClaudePath(s.claude_path);
    setClaudeModel(s.claude_model);
    setGeminiCliPath(s.gemini_cli_path);
    setCustomCmd(s.custom_cli_command);
    setCustomVisionCmd(s.custom_cli_vision_command);
    setEncoderPref(s.encoder_preference);
    setQualityPreset(s.quality_preset);
    setSuryaUseGpu(s.surya_use_gpu);
    setSuryaPreprocess(s.surya_preprocess_crops);
  }, [data, open]);

  // Close on Escape key for keyboard accessibility
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  const handleSave = async () => {
    setSaving(true);
    setSaveNotice(null);
    try {
      const patch: Record<string, unknown> = {
        gemini_model: geminiModel,
        openrouter_model: openrouterModel,
        codex_path: codexPath,
        codex_model: codexModel,
        claude_path: claudePath,
        claude_model: claudeModel,
        gemini_cli_path: geminiCliPath,
        custom_cli_command: customCmd,
        custom_cli_vision_command: customVisionCmd,
        encoder_preference: encoderPref,
        quality_preset: qualityPreset,
        surya_use_gpu: suryaUseGpu,
        surya_preprocess_crops: suryaPreprocess,
      };
      if (geminiKey.trim()) patch.gemini_api_key = geminiKey.trim();
      if (openrouterKey.trim()) patch.openrouter_api_key = openrouterKey.trim();
      await updateSettings(patch);
      setGeminiKey("");
      setOpenrouterKey("");
      await onRefresh();
      setSaveNotice("Settings saved securely.");
    } catch (err) {
      setSaveNotice(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async (provider: ProviderType) => {
    setTestingProvider(provider);
    setTestResult((prev) => ({ ...prev, [provider]: "Testing..." }));
    try {
      await handleSave();
      await testProvider(provider);
      setTestResult((prev) => ({ ...prev, [provider]: "Connected" }));
    } catch (err) {
      setTestResult((prev) => ({
        ...prev,
        [provider]: `Failed: ${err instanceof Error ? err.message : String(err)}`,
      }));
    } finally {
      setTestingProvider(null);
    }
  };

  const handleDownloadSurya = async () => {
    const job = await startDownloadSurya();
    setDownloadJob(job);
    await subscribeToJob(job.job_id, (snap) => {
      setDownloadJob(snap);
      if (snap.status === "completed") {
        onRefresh();
      }
    });
  };

  const clis = data?.detected_clis || {};
  const surya = data?.models.surya_burmese_gguf;

  const NAV_ITEMS: {
    id: SettingsTab;
    label: string;
    Icon: React.ComponentType<{ size?: number; className?: string }>;
  }[] = [
    { id: "apis", label: "Cloud APIs", Icon: Key },
    { id: "clis", label: "Local AI CLIs", Icon: TerminalWindow },
    { id: "models", label: "Offline OCR Models", Icon: CloudArrowDown },
    { id: "encoding", label: "Encoding & GPU", Icon: Cpu },
  ];

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="settings-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="studio-card animate-panel-in flex max-h-[88vh] w-full max-w-4xl flex-col rounded-2xl overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-white/[0.08] bg-[#0B1120] px-5 py-3.5">
          <div>
            <h2 id="settings-modal-title" className="text-sm font-bold text-white">
              SubForge Settings &amp; Providers
            </h2>
            <p className="text-[11px] text-[#94A3B8]">
              API keys are stored encrypted locally via Windows DPAPI
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close settings modal"
            className="cursor-pointer rounded-lg p-1.5 text-[#94A3B8] hover:bg-white/[0.08] hover:text-white transition-colors"
          >
            <X size={18} />
          </button>
        </div>

        {/* Tabbed Body */}
        <div className="flex flex-1 min-h-0 flex-col md:flex-row">
          <aside className="flex md:w-52 shrink-0 md:flex-col gap-1 border-b md:border-b-0 md:border-r border-white/[0.08] bg-[#0B1120]/60 p-2.5 overflow-x-auto">
            {NAV_ITEMS.map(({ id, label, Icon }) => {
              const active = tab === id;
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() => setTab(id)}
                  className={`cursor-pointer inline-flex items-center gap-2 rounded-xl px-3 py-2 text-xs font-semibold whitespace-nowrap transition-colors ${
                    active
                      ? "bg-[#EC4899]/18 text-white border border-[#EC4899]/50"
                      : "text-[#94A3B8] border border-transparent hover:bg-white/[0.05] hover:text-white"
                  }`}
                >
                  <Icon size={15} className={active ? "text-[#EC4899]" : "text-[#64748B]"} />
                  <span>{label}</span>
                </button>
              );
            })}
          </aside>

          <div className="flex-1 overflow-y-auto p-5 text-xs space-y-4">
            {tab === "apis" && (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
                <div className="studio-inset rounded-xl p-4 space-y-2.5">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-white">Gemini API</span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                        data?.has_gemini_api_key
                          ? "bg-emerald-500/20 text-emerald-300"
                          : "bg-white/[0.06] text-[#94A3B8]"
                      }`}
                    >
                      {data?.has_gemini_api_key ? "Key Saved" : "No Key"}
                    </span>
                  </div>
                  <input
                    type="password"
                    value={geminiKey}
                    onChange={(e) => setGeminiKey(e.target.value)}
                    placeholder={data?.has_gemini_api_key ? "•••••••• (enter new key to replace)" : "AIza..."}
                    className="w-full rounded-lg border border-white/10 bg-[#151E32] px-2.5 py-2 text-xs text-white"
                  />
                  <input
                    type="text"
                    value={geminiModel}
                    onChange={(e) => setGeminiModel(e.target.value)}
                    placeholder="gemini-2.5-flash"
                    className="w-full rounded-lg border border-white/10 bg-[#151E32] px-2.5 py-2 font-mono text-xs text-white"
                  />
                  <div className="flex items-center justify-between pt-1">
                    <button
                      type="button"
                      disabled={testingProvider === "gemini_api"}
                      onClick={() => handleTest("gemini_api")}
                      className="cursor-pointer rounded-lg bg-[#2563EB]/25 border border-[#2563EB]/50 px-3 py-1 text-[11px] font-semibold text-blue-200 hover:bg-[#2563EB]/40"
                    >
                      Test Gemini
                    </button>
                    <span className="text-[11px] text-[#94A3B8] truncate max-w-[160px]">
                      {testResult.gemini_api || ""}
                    </span>
                  </div>
                </div>

                <div className="studio-inset rounded-xl p-4 space-y-2.5">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-white">OpenRouter API</span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                        data?.has_openrouter_api_key
                          ? "bg-emerald-500/20 text-emerald-300"
                          : "bg-white/[0.06] text-[#94A3B8]"
                      }`}
                    >
                      {data?.has_openrouter_api_key ? "Key Saved" : "No Key"}
                    </span>
                  </div>
                  <input
                    type="password"
                    value={openrouterKey}
                    onChange={(e) => setOpenrouterKey(e.target.value)}
                    placeholder={data?.has_openrouter_api_key ? "•••••••• (enter new key to replace)" : "sk-or-v1-..."}
                    className="w-full rounded-lg border border-white/10 bg-[#151E32] px-2.5 py-2 text-xs text-white"
                  />
                  <input
                    type="text"
                    value={openrouterModel}
                    onChange={(e) => setOpenrouterModel(e.target.value)}
                    placeholder="google/gemini-2.5-flash"
                    className="w-full rounded-lg border border-white/10 bg-[#151E32] px-2.5 py-2 font-mono text-xs text-white"
                  />
                  <div className="flex items-center justify-between pt-1">
                    <button
                      type="button"
                      disabled={testingProvider === "openrouter_api"}
                      onClick={() => handleTest("openrouter_api")}
                      className="cursor-pointer rounded-lg bg-[#2563EB]/25 border border-[#2563EB]/50 px-3 py-1 text-[11px] font-semibold text-blue-200 hover:bg-[#2563EB]/40"
                    >
                      Test OpenRouter
                    </button>
                    <span className="text-[11px] text-[#94A3B8] truncate max-w-[160px]">
                      {testResult.openrouter_api || ""}
                    </span>
                  </div>
                </div>
              </div>
            )}

            {tab === "clis" && (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
                {(
                  [
                    {
                      id: "codex_cli" as ProviderType,
                      label: "Codex CLI",
                      pathVal: codexPath,
                      setPath: setCodexPath,
                      modelVal: codexModel,
                      setModel: setCodexModel,
                    },
                    {
                      id: "claude_cli" as ProviderType,
                      label: "Claude Code CLI",
                      pathVal: claudePath,
                      setPath: setClaudePath,
                      modelVal: claudeModel,
                      setModel: setClaudeModel,
                    },
                  ] as const
                ).map((item) => {
                  const status = clis[item.id];
                  return (
                    <div key={item.id} className="studio-inset rounded-xl p-4 space-y-2.5">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold text-white">{item.label}</span>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                            status?.available
                              ? "bg-emerald-500/20 text-emerald-300"
                              : "bg-white/[0.06] text-[#94A3B8]"
                          }`}
                        >
                          {status?.available ? "Detected on PATH" : "Not on PATH"}
                        </span>
                      </div>
                      <input
                        type="text"
                        value={item.pathVal}
                        onChange={(e) => item.setPath(e.target.value)}
                        placeholder={status?.path || "Optional custom executable path"}
                        className="w-full rounded-lg border border-white/10 bg-[#151E32] px-2.5 py-2 font-mono text-xs text-white"
                      />
                      <input
                        type="text"
                        value={item.modelVal}
                        onChange={(e) => item.setModel(e.target.value)}
                        placeholder="Optional model override"
                        className="w-full rounded-lg border border-white/10 bg-[#151E32] px-2.5 py-2 font-mono text-xs text-white"
                      />
                      <div className="flex items-center justify-between">
                        <button
                          type="button"
                          disabled={testingProvider === item.id}
                          onClick={() => handleTest(item.id)}
                          className="cursor-pointer rounded-lg bg-[#EC4899]/20 border border-[#EC4899]/50 px-3 py-1 text-[11px] font-semibold text-pink-200 hover:bg-[#EC4899]/35"
                        >
                          Test CLI
                        </button>
                        <span className="text-[11px] text-[#94A3B8] truncate max-w-[160px]">
                          {testResult[item.id] || ""}
                        </span>
                      </div>
                    </div>
                  );
                })}

                <div className="studio-inset rounded-xl p-4 space-y-2.5">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-white">Gemini CLI</span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                        clis.gemini_cli?.available
                          ? "bg-emerald-500/20 text-emerald-300"
                          : "bg-white/[0.06] text-[#94A3B8]"
                      }`}
                    >
                      {clis.gemini_cli?.available ? "Detected on PATH" : "Not on PATH"}
                    </span>
                  </div>
                  <input
                    type="text"
                    value={geminiCliPath}
                    onChange={(e) => setGeminiCliPath(e.target.value)}
                    placeholder={clis.gemini_cli?.path || "Optional gemini executable path"}
                    className="w-full rounded-lg border border-white/10 bg-[#151E32] px-2.5 py-2 font-mono text-xs text-white"
                  />
                  <div className="flex items-center justify-between">
                    <button
                      type="button"
                      disabled={testingProvider === "gemini_cli"}
                      onClick={() => handleTest("gemini_cli")}
                      className="cursor-pointer rounded-lg bg-[#EC4899]/20 border border-[#EC4899]/50 px-3 py-1 text-[11px] font-semibold text-pink-200 hover:bg-[#EC4899]/35"
                    >
                      Test CLI
                    </button>
                    <span className="text-[11px] text-[#94A3B8] truncate max-w-[160px]">
                      {testResult.gemini_cli || ""}
                    </span>
                  </div>
                </div>

                <div className="studio-inset rounded-xl p-4 space-y-2.5">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-white">Antigravity / Custom CLI</span>
                    <span className="rounded-full bg-white/[0.06] px-2 py-0.5 text-[10px] text-[#94A3B8]">
                      Template
                    </span>
                  </div>
                  <input
                    type="text"
                    value={customCmd}
                    onChange={(e) => setCustomCmd(e.target.value)}
                    placeholder='e.g. agy --prompt-file "{prompt_file}"'
                    className="w-full rounded-lg border border-white/10 bg-[#151E32] px-2.5 py-2 font-mono text-xs text-white"
                  />
                  <input
                    type="text"
                    value={customVisionCmd}
                    onChange={(e) => setCustomVisionCmd(e.target.value)}
                    placeholder='Optional vision cmd w/ "{image_path}"'
                    className="w-full rounded-lg border border-white/10 bg-[#151E32] px-2.5 py-2 font-mono text-xs text-white"
                  />
                  <div className="flex items-center justify-between">
                    <button
                      type="button"
                      disabled={testingProvider === "custom_cli"}
                      onClick={() => handleTest("custom_cli")}
                      className="cursor-pointer rounded-lg bg-[#EC4899]/20 border border-[#EC4899]/50 px-3 py-1 text-[11px] font-semibold text-pink-200 hover:bg-[#EC4899]/35"
                    >
                      Test Custom CLI
                    </button>
                    <span className="text-[11px] text-[#94A3B8] truncate max-w-[160px]">
                      {testResult.custom_cli || ""}
                    </span>
                  </div>
                </div>
              </div>
            )}

            {tab === "models" && (
              <div className="space-y-3.5">
                <div className="studio-inset rounded-xl p-4 flex items-center justify-between">
                  <div>
                    <div className="font-semibold text-white">RapidOCR (ONNX Runtime)</div>
                    <div className="text-[11px] text-[#94A3B8]">
                      Bundled offline engine for English, Chinese, and Japanese
                    </div>
                  </div>
                  <span className="inline-flex items-center gap-1 rounded-lg bg-emerald-500/20 px-2.5 py-1 text-xs font-semibold text-emerald-300">
                    <CheckCircle size={15} weight="fill" aria-hidden="true" />
                    Ready
                  </span>
                </div>

                <div className="studio-inset rounded-xl p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="font-semibold text-white">
                        Burmese Offline OCR — pndaza/surya-ocr-burmese-8bit-GGUF
                      </div>
                      <div className="text-[11px] text-[#94A3B8]">
                        Runs locally via llama-server (~800 MB).{" "}
                        {surya?.ready ? `Downloaded (${formatBytes(surya.size_bytes)})` : "Not downloaded yet"}
                        {" · "}
                        llama-server: {surya?.llama_server_ready ? "Ready" : "Auto-downloads with bundle"}
                      </div>
                    </div>

                    {surya?.ready && surya?.llama_server_ready ? (
                      <span className="inline-flex items-center gap-1 rounded-lg bg-emerald-500/20 px-2.5 py-1 text-xs font-semibold text-emerald-300">
                        <CheckCircle size={15} weight="fill" aria-hidden="true" />
                        Ready Offline
                      </span>
                    ) : (
                      <button
                        type="button"
                        disabled={downloadJob?.status === "running"}
                        onClick={handleDownloadSurya}
                        className="cursor-pointer inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
                      >
                        <CloudArrowDown size={15} aria-hidden="true" />
                        Download Burmese OCR Bundle
                      </button>
                    )}
                  </div>

                  <div className="flex flex-col gap-2 pt-1 text-[#CBD5E1]">
                    <label className="inline-flex items-center gap-2 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={suryaUseGpu}
                        onChange={(e) => setSuryaUseGpu(e.target.checked)}
                        className="accent-emerald-500"
                      />
                      <span>Offload Surya Burmese model layers to GPU (CUDA/Vulkan)</span>
                    </label>
                    <label className="inline-flex items-center gap-2 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={suryaPreprocess}
                        onChange={(e) => setSuryaPreprocess(e.target.checked)}
                        className="accent-emerald-500"
                      />
                      <span>Preprocess video subtitle crops to high-contrast dark-on-white strips</span>
                    </label>
                  </div>

                  {downloadJob && (
                    <JobProgressBar
                      job={downloadJob}
                      onCancel={() => cancelJob(downloadJob.job_id)}
                    />
                  )}
                </div>
              </div>
            )}

            {tab === "encoding" && (
              <div className="studio-inset rounded-xl p-4 grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                <label className="flex flex-col gap-1.5">
                  <span className="text-[#94A3B8]">Preferred H.264 Encoder</span>
                  <select
                    value={encoderPref}
                    onChange={(e) => setEncoderPref(e.target.value)}
                    className="rounded-lg border border-white/10 bg-[#151E32] px-2.5 py-2 text-xs text-white"
                  >
                    <option value="auto">Auto (Prefer GPU NVENC)</option>
                    {(data?.available_encoders || ["libx264"]).map((enc) => (
                      <option key={enc} value={enc}>
                        {enc}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="flex flex-col gap-1.5">
                  <span className="text-[#94A3B8]">Default Quality Preset</span>
                  <select
                    value={qualityPreset}
                    onChange={(e) => setQualityPreset(e.target.value)}
                    className="rounded-lg border border-white/10 bg-[#151E32] px-2.5 py-2 text-xs text-white"
                  >
                    <option value="match_source">Match Source Size (Recommended)</option>
                    <option value="fast">Fast (Compact)</option>
                    <option value="balanced">Balanced</option>
                    <option value="high">High Quality</option>
                  </select>
                </label>
              </div>
            )}
          </div>
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between border-t border-white/[0.08] bg-[#0B1120] px-5 py-3">
          <span className="text-xs text-emerald-300">{saveNotice || ""}</span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onClose}
              className="cursor-pointer rounded-lg border border-white/12 bg-white/[0.05] px-3.5 py-1.5 text-xs font-medium text-white hover:bg-white/[0.1] transition-colors"
            >
              Close
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={handleSave}
              className="cursor-pointer rounded-lg bg-[#2563EB] px-4 py-1.5 text-xs font-semibold text-white hover:bg-[#1D4ED8] disabled:opacity-50 transition-colors"
            >
              {saving ? "Saving..." : "Save Settings"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
