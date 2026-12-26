import React, { useCallback, useEffect, useState } from "react";
import {
  ClosedCaptioning,
  CloudCheck,
  Cpu,
  GearSix,
  TerminalWindow,
  Translate,
  WarningCircle,
} from "@phosphor-icons/react";
import { fetchSettings } from "./api/client";
import { SettingsModal } from "./components/SettingsModal";
import { Flow1HardsubPage } from "./pages/Flow1HardsubPage";
import { Flow2TranslatePage } from "./pages/Flow2TranslatePage";
import type { SettingsResponse } from "./types";

type ActiveTab = "flow1" | "flow2";

export const App: React.FC = () => {
  const [activeTab, setActiveTab] = useState<ActiveTab>("flow1");
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settingsData, setSettingsData] = useState<SettingsResponse | null>(null);
  const [backendOffline, setBackendOffline] = useState<string | null>(null);
  const [connecting, setConnecting] = useState(true);

  const loadSettings = useCallback(async (): Promise<boolean> => {
    try {
      const data = await fetchSettings();
      setSettingsData(data);
      setBackendOffline(null);
      setConnecting(false);
      return true;
    } catch (err) {
      setBackendOffline(err instanceof Error ? err.message : "Backend unreachable");
      return false;
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    let attempts = 0;

    const connect = async () => {
      while (!cancelled && attempts < 20) {
        attempts += 1;
        const ok = await loadSettings();
        if (ok || cancelled) return;
        await new Promise((r) => setTimeout(r, 700));
      }
      if (!cancelled) setConnecting(false);
    };

    connect();
    return () => {
      cancelled = true;
    };
  }, [loadSettings]);

  const primaryEncoder = settingsData?.available_encoders?.[0] || "libx264";
  const isGpu = primaryEncoder.includes("nvenc") || primaryEncoder.includes("qsv") || primaryEncoder.includes("amf");
  const detectedCliCount = Object.values(settingsData?.detected_clis || {}).filter((c) => c.available).length;
  const suryaReady = Boolean(
    settingsData?.models.surya_burmese_gguf.ready && settingsData?.models.surya_burmese_gguf.llama_server_ready
  );

  return (
    <div className="min-h-screen flex flex-col studio-backdrop text-white">
      {/* Studio Top Bar */}
      <header className="sticky top-0 z-30 h-[60px] flex items-center justify-between gap-3 border-b border-white/[0.08] bg-[#0B1120]/90 px-4 lg:px-6 backdrop-blur-md">
        {/* Brand */}
        <div className="flex items-center gap-3 min-w-0">
          <div className="relative flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#EC4899] via-[#DB2777] to-[#2563EB] text-white shadow-[0_0_18px_rgba(236,72,153,0.35)]">
            <ClosedCaptioning size={20} weight="fill" aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h1 className="text-sm font-bold tracking-[-0.02em] text-white">SubForge</h1>
              <span className="hidden sm:inline-block rounded-full border border-white/10 bg-white/[0.05] px-2 py-0.5 font-mono text-[10px] font-medium text-[#94A3B8]">
                STUDIO
              </span>
            </div>
            <p className="hidden md:block text-[11px] text-[#94A3B8] truncate">
              Hardsubbing &amp; Burned-in Subtitle Localization
            </p>
          </div>
        </div>

        {/* Center Mode Switcher */}
        <nav
          aria-label="Workflow switcher"
          className="flex items-center gap-1 rounded-xl border border-white/[0.09] bg-[#090D16]/90 p-1 shadow-inner"
        >
          <button
            type="button"
            aria-pressed={activeTab === "flow1"}
            onClick={() => setActiveTab("flow1")}
            className={`cursor-pointer inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition-colors duration-150 ${
              activeTab === "flow1"
                ? "bg-[#2563EB] text-white shadow-[0_0_14px_rgba(37,99,235,0.45)]"
                : "text-[#94A3B8] hover:bg-white/[0.05] hover:text-white"
            }`}
          >
            <ClosedCaptioning size={15} weight={activeTab === "flow1" ? "fill" : "regular"} aria-hidden="true" />
            <span>Flow 1: Burn-in SRT</span>
          </button>
          <button
            type="button"
            aria-pressed={activeTab === "flow2"}
            onClick={() => setActiveTab("flow2")}
            className={`cursor-pointer inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition-colors duration-150 ${
              activeTab === "flow2"
                ? "bg-gradient-to-r from-[#DB2777] to-[#EC4899] text-white shadow-[0_0_14px_rgba(236,72,153,0.4)]"
                : "text-[#94A3B8] hover:bg-white/[0.05] hover:text-white"
            }`}
          >
            <Translate size={15} weight={activeTab === "flow2" ? "fill" : "regular"} aria-hidden="true" />
            <span>Flow 2: OCR &amp; Translate</span>
          </button>
        </nav>

        {/* Hardware & Engine Telemetry + Settings */}
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setSettingsOpen(true)}
            title="GPU encoder status — click to configure"
            className={`cursor-pointer hidden lg:inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 font-mono text-[11px] font-medium transition-colors duration-150 ${
              isGpu
                ? "border-emerald-500/35 bg-emerald-500/12 text-emerald-300 hover:bg-emerald-500/20"
                : "border-white/10 bg-white/[0.04] text-[#94A3B8] hover:text-white"
            }`}
          >
            <Cpu size={14} weight="duotone" aria-hidden="true" />
            <span>{primaryEncoder}</span>
          </button>

          <button
            type="button"
            onClick={() => setSettingsOpen(true)}
            title="Local AI CLIs detected on PATH"
            className="cursor-pointer hidden xl:inline-flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/[0.04] px-2.5 py-1.5 text-[11px] font-medium text-[#CBD5E1] hover:bg-white/[0.08] transition-colors duration-150"
          >
            <TerminalWindow size={14} className="text-[#EC4899]" aria-hidden="true" />
            <span>{detectedCliCount} CLI</span>
          </button>

          <button
            type="button"
            onClick={() => setSettingsOpen(true)}
            title="Burmese Offline Surya GGUF status"
            className={`cursor-pointer hidden xl:inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-[11px] font-medium transition-colors duration-150 ${
              suryaReady
                ? "border-emerald-500/35 bg-emerald-500/12 text-emerald-300"
                : "border-white/10 bg-white/[0.04] text-[#94A3B8] hover:text-white"
            }`}
          >
            <CloudCheck size={14} aria-hidden="true" />
            <span>{suryaReady ? "Burmese OCR Ready" : "Burmese OCR"}</span>
          </button>

          <button
            type="button"
            onClick={() => setSettingsOpen(true)}
            className="cursor-pointer inline-flex items-center gap-1.5 rounded-lg border border-white/12 bg-[#192134] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#222D46] hover:border-white/20 transition-colors duration-150"
          >
            <GearSix size={15} aria-hidden="true" />
            <span className="hidden sm:inline">Settings</span>
          </button>
        </div>
      </header>

      {/* Main Studio Canvas */}
      <main className="flex-1 mx-auto w-full max-w-[1560px] p-4 lg:p-5">
        {connecting && !settingsData && (
          <div className="mb-4 flex items-center gap-2.5 rounded-xl border border-[#2563EB]/40 bg-[#2563EB]/12 px-4 py-2.5 text-xs text-blue-200">
            <span className="h-2 w-2 rounded-full bg-[#3B82F6] animate-pulse" />
            <span>Connecting to SubForge local engine...</span>
          </div>
        )}

        {!connecting && backendOffline && (
          <div className="mb-4 flex items-center justify-between gap-3 rounded-xl border border-rose-500/45 bg-rose-950/45 px-4 py-2.5 text-xs text-rose-200">
            <span className="inline-flex items-center gap-2">
              <WarningCircle size={16} weight="fill" className="text-rose-400" aria-hidden="true" />
              Local engine not responding ({backendOffline}). Make sure the SubForge backend is running.
            </span>
            <button
              type="button"
              onClick={() => {
                setConnecting(true);
                loadSettings().finally(() => setConnecting(false));
              }}
              className="cursor-pointer rounded-md bg-rose-500/25 px-3 py-1 font-semibold text-white hover:bg-rose-500/40 transition-colors"
            >
              Retry
            </button>
          </div>
        )}

        <div key={activeTab} className="animate-panel-in">
          {activeTab === "flow1" ? (
            <Flow1HardsubPage settingsData={settingsData} />
          ) : (
            <Flow2TranslatePage settingsData={settingsData} />
          )}
        </div>
      </main>

      <SettingsModal
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        data={settingsData}
        onRefresh={async () => {
          await loadSettings();
        }}
      />
    </div>
  );
};

export default App;
