import React, { useRef, useState } from "react";
import {
  CheckCircle,
  FileText,
  FilmSlate,
  FloppyDisk,
  PlayCircle,
  Sparkle,
} from "@phosphor-icons/react";
import {
  cancelJob,
  parseSubtitle,
  probeVideo,
  startFlow1Encode,
  subscribeToJob,
  uploadTempFile,
} from "../api/client";
import { JobProgressBar } from "../components/JobProgressBar";
import { StyleEditorPanel } from "../components/StyleEditorPanel";
import { VideoPreviewCanvas } from "../components/VideoPreviewCanvas";
import {
  DEFAULT_STYLE,
  LANGUAGE_LABELS,
  type EncoderPreference,
  type JobSnapshot,
  type LanguageCode,
  type MediaProbeResponse,
  type ParseSubtitleResponse,
  type QualityPreset,
  type SettingsResponse,
  type SubtitleStyle,
} from "../types";
import {
  isTauriRuntime,
  pickSaveVideoNative,
  pickSubtitleFileNative,
  pickVideoFileNative,
} from "../utils/tauri";
import { formatBytes, suggestOutputPath } from "../utils/time";

interface Props {
  settingsData: SettingsResponse | null;
}

const LANG_FONT: Record<LanguageCode, string> = {
  en: "Noto Sans",
  zh: "Noto Sans SC",
  ja: "Noto Sans JP",
  my: "Noto Sans Myanmar",
};

export const Flow1HardsubPage: React.FC<Props> = ({ settingsData }) => {
  const [video, setVideo] = useState<MediaProbeResponse | null>(null);
  const [subInfo, setSubInfo] = useState<ParseSubtitleResponse | null>(null);
  const [timestamp, setTimestamp] = useState(0);
  const [targetLang, setTargetLang] = useState<LanguageCode>("en");
  const [autoZawgyi, setAutoZawgyi] = useState(true);
  const [style, setStyle] = useState<SubtitleStyle>(DEFAULT_STYLE);
  const [outputPath, setOutputPath] = useState("");
  const [encoder, setEncoder] = useState<EncoderPreference>(
    settingsData?.settings.encoder_preference || "auto"
  );
  const [quality, setQuality] = useState<QualityPreset>(
    settingsData?.settings.quality_preset || "match_source"
  );
  const [job, setJob] = useState<JobSnapshot | null>(null);
  const [error, setError] = useState<string | null>(null);

  const videoInputRef = useRef<HTMLInputElement | null>(null);
  const srtInputRef = useRef<HTMLInputElement | null>(null);

  const loadVideoPath = async (path: string) => {
    setError(null);
    try {
      const meta = await probeVideo(path);
      setVideo(meta);
      setTimestamp(0);
      setOutputPath((prev) => prev || suggestOutputPath(path, "hardsub"));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const loadSubtitlePath = async (path: string, convertZg = autoZawgyi) => {
    setError(null);
    try {
      const parsed = await parseSubtitle(path, convertZg);
      setSubInfo(parsed);
      if (parsed.zawgyi_detected || parsed.cues.some((c) => /[\u1000-\u109F]/.test(c.original_text))) {
        setTargetLang("my");
        setStyle((s) => ({ ...s, font_name: "Noto Sans Myanmar" }));
      }
      if (parsed.cues.length > 0) {
        setTimestamp(parsed.cues[0].start_sec + 0.1);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const handlePickVideo = async () => {
    if (isTauriRuntime()) {
      const selected = await pickVideoFileNative();
      if (selected) await loadVideoPath(selected);
    } else {
      videoInputRef.current?.click();
    }
  };

  const handleDropVideo = async (file: File) => {
    const up = await uploadTempFile(file);
    await loadVideoPath(up.path);
  };

  const handlePickSrt = async () => {
    if (isTauriRuntime()) {
      const selected = await pickSubtitleFileNative();
      if (selected) await loadSubtitlePath(selected);
    } else {
      srtInputRef.current?.click();
    }
  };

  const handlePickOutput = async () => {
    const selected = await pickSaveVideoNative(
      outputPath || suggestOutputPath(video?.video_path || "", "hardsub")
    );
    if (selected) setOutputPath(selected);
  };

  const handleLanguageChange = (lang: LanguageCode) => {
    setTargetLang(lang);
    setStyle((prev) => ({ ...prev, font_name: LANG_FONT[lang] }));
  };

  const handleEncode = async () => {
    if (!video || !subInfo) return;
    const out = outputPath.trim() || suggestOutputPath(video.video_path, "hardsub");
    setOutputPath(out);
    setError(null);
    try {
      const snap = await startFlow1Encode({
        video_path: video.video_path,
        srt_path: subInfo.srt_path,
        cues: subInfo.cues,
        output_path: out,
        style,
        target_language: targetLang,
        auto_convert_zawgyi: autoZawgyi,
        encoder,
        quality,
      });
      setJob(snap);
      await subscribeToJob(snap.job_id, setJob);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const busy = job?.status === "queued" || job?.status === "running";

  const steps = [
    { label: "1. Load Video", done: Boolean(video) },
    { label: "2. Load SRT / ASS", done: Boolean(subInfo) },
    { label: "3. Style & Preview", done: Boolean(video && subInfo) },
    { label: "4. Burn-in MP4", done: job?.status === "completed" },
  ];

  return (
    <div className="space-y-4">
      {/* Workflow Stepper Strip */}
      <div className="flex flex-wrap items-center gap-2 text-xs">
        {steps.map((s) => (
          <div
            key={s.label}
            className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 font-medium ${
              s.done
                ? "border-emerald-500/40 bg-emerald-500/12 text-emerald-300"
                : "border-white/10 bg-white/[0.03] text-[#94A3B8]"
            }`}
          >
            <CheckCircle
              size={14}
              weight={s.done ? "fill" : "regular"}
              className={s.done ? "text-emerald-400" : "text-[#475569]"}
              aria-hidden="true"
            />
            <span>{s.label}</span>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        {/* Hidden browser fallbacks */}
        <input
          ref={videoInputRef}
          type="file"
          accept="video/*"
          className="hidden"
          onChange={async (e) => {
            const f = e.target.files?.[0];
            if (!f) return;
            await handleDropVideo(f);
          }}
        />
        <input
          ref={srtInputRef}
          type="file"
          accept=".srt,.ass,.ssa"
          className="hidden"
          onChange={async (e) => {
            const f = e.target.files?.[0];
            if (!f) return;
            const up = await uploadTempFile(f);
            await loadSubtitlePath(up.path);
          }}
        />

        {/* Left: Media pickers + Cinema Monitor + Progress */}
        <div className="xl:col-span-8 space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <button
              type="button"
              onClick={handlePickVideo}
              className={`cursor-pointer studio-card flex items-center gap-3 rounded-2xl p-3.5 text-left transition-colors duration-150 ${
                video ? "border-[#2563EB]/45" : "hover:border-[#2563EB]/60"
              }`}
            >
              <div className="rounded-xl bg-[#2563EB]/18 p-2.5 text-[#60A5FA]">
                <FilmSlate size={22} weight="duotone" aria-hidden="true" />
              </div>
              <div className="min-w-0 flex-1">
                <div className="text-xs font-semibold text-white truncate">
                  {video ? video.filename : "Select Video File"}
                </div>
                <div className="text-[11px] text-[#94A3B8] truncate">
                  {video
                    ? `${video.width}×${video.height} · ${formatBytes(video.file_size_bytes)}${
                        video.video_bitrate_bps
                          ? ` · ${(video.video_bitrate_bps / 1_000_000).toFixed(1)} Mbps`
                          : ""
                      }`
                    : "MP4, MKV, MOV, AVI, WebM"}
                </div>
              </div>
            </button>

            <button
              type="button"
              onClick={handlePickSrt}
              className={`cursor-pointer studio-card flex items-center gap-3 rounded-2xl p-3.5 text-left transition-colors duration-150 ${
                subInfo ? "border-emerald-500/45" : "hover:border-[#EC4899]/60"
              }`}
            >
              <div className="rounded-xl bg-[#EC4899]/18 p-2.5 text-[#F472B6]">
                <FileText size={22} weight="duotone" aria-hidden="true" />
              </div>
              <div className="min-w-0 flex-1">
                <div className="text-xs font-semibold text-white truncate">
                  {subInfo ? `${subInfo.cue_count} subtitle cues loaded` : "Select Subtitle (.srt / .ass)"}
                </div>
                <div className="text-[11px] text-[#94A3B8] truncate">
                  {subInfo
                    ? `${subInfo.detected_encoding}${subInfo.zawgyi_converted ? " · Zawgyi → Unicode" : ""}`
                    : "UTF-8, GBK, Shift-JIS, Burmese Unicode & Zawgyi"}
                </div>
              </div>
            </button>
          </div>

          {subInfo?.zawgyi_detected && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-400/35 bg-amber-500/12 px-3.5 py-2.5 text-xs text-amber-100">
              <span className="inline-flex items-center gap-2">
                <Sparkle size={15} weight="fill" className="text-amber-300" aria-hidden="true" />
                Zawgyi Burmese detected — automatically converted to standard Myanmar Unicode.
              </span>
              <label className="inline-flex items-center gap-1.5 cursor-pointer font-medium">
                <input
                  type="checkbox"
                  checked={autoZawgyi}
                  onChange={(e) => {
                    setAutoZawgyi(e.target.checked);
                    if (subInfo) loadSubtitlePath(subInfo.srt_path, e.target.checked);
                  }}
                  className="accent-amber-400"
                />
                <span>Auto-convert</span>
              </label>
            </div>
          )}

          <VideoPreviewCanvas
            video={video}
            timestamp={timestamp}
            onTimestampChange={setTimestamp}
            onPickVideo={handlePickVideo}
            onDropVideoFile={handleDropVideo}
            cues={subInfo?.cues}
            srtPath={subInfo?.srt_path}
            style={style}
            targetLanguage={targetLang}
            autoConvertZawgyi={autoZawgyi}
          />

          {error && (
            <div className="rounded-xl border border-rose-500/45 bg-rose-950/45 px-3.5 py-2.5 text-xs text-rose-200">
              {error}
            </div>
          )}

          <JobProgressBar
            job={job}
            onCancel={job ? () => cancelJob(job.job_id) : undefined}
          />
        </div>

        {/* Right: Language preset, Style inspector, Export */}
        <div className="xl:col-span-4 space-y-4">
          <div className="studio-card rounded-2xl p-4 space-y-2.5">
            <div className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#94A3B8]">
              Subtitle Language Preset
            </div>
            <div className="grid grid-cols-2 gap-2">
              {(Object.keys(LANGUAGE_LABELS) as LanguageCode[]).map((code) => (
                <button
                  key={code}
                  type="button"
                  aria-pressed={targetLang === code}
                  onClick={() => handleLanguageChange(code)}
                  className={`cursor-pointer rounded-xl border px-2.5 py-1.5 text-xs font-semibold transition-colors duration-150 ${
                    targetLang === code
                      ? "border-[#EC4899]/80 bg-[#EC4899]/18 text-white"
                      : "border-white/[0.08] bg-[#090D16]/75 text-[#94A3B8] hover:text-white"
                  }`}
                >
                  {LANGUAGE_LABELS[code]}
                </button>
              ))}
            </div>
          </div>

          <StyleEditorPanel
            style={style}
            onChange={setStyle}
            fonts={settingsData?.fonts || ["Noto Sans Myanmar", "Noto Sans SC", "Noto Sans JP", "Noto Sans", "Arial"]}
            previewLanguage={targetLang}
          />

          <div className="studio-card rounded-2xl p-4 space-y-3">
            <div className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#94A3B8]">
              Output &amp; Hardware Encoding
            </div>

            <div className="flex gap-2">
              <input
                type="text"
                value={outputPath}
                onChange={(e) => setOutputPath(e.target.value)}
                placeholder="Output MP4 path..."
                aria-label="Output MP4 file path"
                className="studio-inset flex-1 min-w-0 rounded-lg px-2.5 py-1.5 text-xs font-mono text-white"
              />
              <button
                type="button"
                onClick={handlePickOutput}
                title="Choose custom save folder & filename"
                aria-label="Choose output path"
                className="cursor-pointer inline-flex items-center gap-1.5 rounded-lg border border-white/12 bg-white/[0.06] px-2.5 text-xs font-medium text-white hover:bg-white/[0.12] transition-colors shrink-0"
              >
                <FloppyDisk size={15} aria-hidden="true" />
                <span>Browse</span>
              </button>
            </div>

            <div className="grid grid-cols-2 gap-2 text-xs">
              <label className="flex flex-col gap-1">
                <span className="text-[#94A3B8]">Encoder</span>
                <select
                  value={encoder}
                  onChange={(e) => setEncoder(e.target.value as EncoderPreference)}
                  className="studio-inset rounded-lg px-2 py-1.5 text-xs text-white"
                >
                  <option value="auto" className="bg-[#0F172A]">Auto (GPU First)</option>
                  {(settingsData?.available_encoders || ["libx264"]).map((enc) => (
                    <option key={enc} value={enc} className="bg-[#0F172A]">
                      {enc}
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-[#94A3B8]">Quality</span>
                <select
                  value={quality}
                  onChange={(e) => setQuality(e.target.value as QualityPreset)}
                  className="studio-inset rounded-lg px-2 py-1.5 text-xs text-white"
                >
                  <option value="match_source" className="bg-[#0F172A]">Match Source Size</option>
                  <option value="fast" className="bg-[#0F172A]">Fast (Compact)</option>
                  <option value="balanced" className="bg-[#0F172A]">Balanced</option>
                  <option value="high" className="bg-[#0F172A]">High Quality</option>
                </select>
              </label>
            </div>

            <button
              type="button"
              disabled={!video || !subInfo || busy}
              onClick={handleEncode}
              className="cursor-pointer w-full inline-flex items-center justify-center gap-2 rounded-xl bg-[#2563EB] px-4 py-2.5 text-sm font-semibold text-white shadow-[0_0_20px_rgba(37,99,235,0.4)] hover:bg-[#1D4ED8] disabled:opacity-40 disabled:cursor-not-allowed transition-colors duration-150"
            >
              <PlayCircle size={18} weight="fill" aria-hidden="true" />
              <span>{busy ? "Encoding Video..." : "Burn Subtitles into Video"}</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
