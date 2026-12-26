import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  CheckCircle,
  ClockCounterClockwise,
  FileText,
  FilmSlate,
  FloppyDisk,
  Lightning,
  ListChecks,
  MagicWand,
  PlayCircle,
  SlidersHorizontal,
  Trash,
} from "@phosphor-icons/react";
import {
  cancelJob,
  deleteFlow2Draft,
  exportSrtText,
  exportSrtToDisk,
  getFlow2Draft,
  listFlow2Drafts,
  parseSubtitle,
  probeVideo,
  saveFlow2Draft,
  startFlow2Encode,
  startFlow2Extract,
  startFlow2Translate,
  subscribeToJob,
  uploadTempFile,
} from "../api/client";
import { CoverUpControls } from "../components/CoverUpControls";
import { JobProgressBar } from "../components/JobProgressBar";
import { StyleEditorPanel } from "../components/StyleEditorPanel";
import { SubtitleReviewTable } from "../components/SubtitleReviewTable";
import { VideoPreviewCanvas, type SeekRequest } from "../components/VideoPreviewCanvas";
import {
  DEFAULT_ROI,
  DEFAULT_STYLE,
  LANGUAGE_LABELS,
  OCR_ENGINE_LABELS,
  PROVIDER_LABELS,
  type CoverUpConfig,
  type EncoderPreference,
  type Flow2DraftSummary,
  type JobSnapshot,
  type LanguageCode,
  type MediaProbeResponse,
  type OCREngineType,
  type ProviderType,
  type QualityPreset,
  type ROIBox,
  type SettingsResponse,
  type SubtitleCue,
  type SubtitleStyle,
} from "../types";
import {
  isTauriRuntime,
  pickSaveSrtNative,
  pickSaveVideoNative,
  pickSubtitleFileNative,
  pickVideoFileNative,
} from "../utils/tauri";
import { formatBytes, suggestOutputPath } from "../utils/time";

interface Props {
  settingsData: SettingsResponse | null;
}

type Flow2View = "setup" | "review";

const LAST_DRAFT_STORAGE_KEY = "subforge_last_flow2_draft_id";

const LANG_FONT: Record<LanguageCode, string> = {
  en: "Noto Sans",
  zh: "Noto Sans SC",
  ja: "Noto Sans JP",
  my: "Noto Sans Myanmar",
};

function makeLocalDraftId(): string {
  const rand = Math.random().toString(16).slice(2, 10);
  return `draft_${Date.now().toString(36)}_${rand}`;
}

function formatSavedTime(tsSec: number): string {
  if (!tsSec) return "";
  try {
    return new Date(tsSec * 1000).toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  } catch {
    return "";
  }
}

export const Flow2TranslatePage: React.FC<Props> = ({ settingsData }) => {
  const [view, setView] = useState<Flow2View>("setup");
  const [video, setVideo] = useState<MediaProbeResponse | null>(null);
  const [timestamp, setTimestamp] = useState(0);
  const [seekRequest, setSeekRequest] = useState<SeekRequest | null>(null);
  const [roi, setRoi] = useState<ROIBox>(DEFAULT_ROI);
  const [sourceLang, setSourceLang] = useState<LanguageCode>("zh");
  const [targetLang, setTargetLang] = useState<LanguageCode>("my");
  const [ocrEngine, setOcrEngine] = useState<OCREngineType>("auto");
  const [provider, setProvider] = useState<ProviderType>(
    settingsData?.settings.default_translation_provider || "gemini_api"
  );
  const [sampleFps, setSampleFps] = useState(2.5);
  const [preprocessCrops, setPreprocessCrops] = useState(true);
  const [autoMode, setAutoMode] = useState(false);

  const [cues, setCues] = useState<SubtitleCue[]>([]);
  const [coverUp, setCoverUp] = useState<CoverUpConfig>({
    mode: "solid_bar",
    roi: DEFAULT_ROI,
    color: "#000000",
    opacity: 0.9,
    blur_radius: 14,
  });
  const [style, setStyle] = useState<SubtitleStyle>({
    ...DEFAULT_STYLE,
    font_name: LANG_FONT.my,
  });
  const [outputPath, setOutputPath] = useState("");
  const [encoder, setEncoder] = useState<EncoderPreference>(
    settingsData?.settings.encoder_preference || "auto"
  );
  const [quality, setQuality] = useState<QualityPreset>(
    settingsData?.settings.quality_preset || "match_source"
  );

  // Draft persistence & recovery state
  const [draftId, setDraftId] = useState<string | null>(null);
  const [drafts, setDrafts] = useState<Flow2DraftSummary[]>([]);
  const [draftsOpen, setDraftsOpen] = useState(false);
  const [draftSaveStatus, setDraftSaveStatus] = useState<"idle" | "saving" | "saved">("idle");
  const [lastSavedAt, setLastSavedAt] = useState<number>(0);
  const hydratingDraftRef = useRef(false);

  const [job, setJob] = useState<JobSnapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const videoInputRef = useRef<HTMLInputElement | null>(null);
  const srtInputRef = useRef<HTMLInputElement | null>(null);

  const refreshDrafts = useCallback(async (): Promise<Flow2DraftSummary[]> => {
    try {
      const list = await listFlow2Drafts();
      setDrafts(list);
      return list;
    } catch {
      return [];
    }
  }, []);

  const resumeDraft = useCallback(async (id: string) => {
    setError(null);
    setNotice(null);
    hydratingDraftRef.current = true;
    try {
      const draft = await getFlow2Draft(id);
      const meta = await probeVideo(draft.video_path);
      setVideo(meta);
      setDraftId(draft.draft_id);
      setSourceLang(draft.source_language);
      setTargetLang(draft.target_language);
      setOcrEngine(draft.ocr_engine);
      setProvider(draft.translation_provider);
      setRoi(draft.roi);
      setCoverUp(draft.cover_up);
      setStyle(draft.style);
      setOutputPath(draft.output_path || suggestOutputPath(draft.video_path, `translated_${draft.target_language}`));
      setCues(draft.cues);
      setLastSavedAt(draft.updated_at);
      setDraftSaveStatus("saved");
      setDraftsOpen(false);
      localStorage.setItem(LAST_DRAFT_STORAGE_KEY, draft.draft_id);
      if (draft.cues.length > 0) {
        setTimestamp(draft.cues[0].start_sec + 0.05);
        setView("review");
      } else {
        setView("setup");
      }
      setNotice(`Resumed draft "${draft.title}" (${draft.cues.length} cues).`);
    } catch (err) {
      setError(`Could not load draft: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setTimeout(() => {
        hydratingDraftRef.current = false;
      }, 200);
    }
  }, []);

  // On mount: load recent drafts and auto-resume the last active draft if its video exists
  useEffect(() => {
    let cancelled = false;
    (async () => {
      const list = await refreshDrafts();
      if (cancelled || list.length === 0) return;
      const lastId = localStorage.getItem(LAST_DRAFT_STORAGE_KEY);
      const candidate =
        list.find((d) => d.draft_id === lastId && d.video_exists) ||
        list.find((d) => d.video_exists && d.cue_count > 0);
      if (candidate && !cancelled) {
        await resumeDraft(candidate.draft_id);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [refreshDrafts, resumeDraft]);

  // Debounced auto-save to disk whenever cues, styling, ROI, or cover-up change
  useEffect(() => {
    if (hydratingDraftRef.current || !video || cues.length === 0) return;
    const activeId = draftId || makeLocalDraftId();
    if (!draftId) {
      setDraftId(activeId);
      localStorage.setItem(LAST_DRAFT_STORAGE_KEY, activeId);
    }

    setDraftSaveStatus("saving");
    const timer = window.setTimeout(async () => {
      try {
        const saved = await saveFlow2Draft({
          draft_id: activeId,
          title: video.filename,
          video_path: video.video_path,
          source_language: sourceLang,
          target_language: targetLang,
          ocr_engine: ocrEngine,
          translation_provider: provider,
          roi,
          cover_up: { ...coverUp, roi },
          style,
          output_path: outputPath,
          cues,
          created_at: 0,
          updated_at: 0,
        });
        setLastSavedAt(saved.updated_at);
        setDraftSaveStatus("saved");
        localStorage.setItem(LAST_DRAFT_STORAGE_KEY, activeId);
        refreshDrafts();
      } catch {
        setDraftSaveStatus("idle");
      }
    }, 700);

    return () => window.clearTimeout(timer);
  }, [
    video,
    cues,
    coverUp,
    style,
    roi,
    outputPath,
    sourceLang,
    targetLang,
    ocrEngine,
    provider,
    draftId,
    refreshDrafts,
  ]);

  const handleRoiChange = (nextRoi: ROIBox) => {
    setRoi(nextRoi);
    setCoverUp((prev) => ({ ...prev, roi: nextRoi }));
  };

  const handleTargetLangChange = (lang: LanguageCode) => {
    setTargetLang(lang);
    setStyle((prev) => ({ ...prev, font_name: LANG_FONT[lang] }));
  };

  const handleCuePlay = (timeSec: number) => {
    setSeekRequest((prev) => ({
      time: timeSec,
      autoplay: true,
      seq: (prev?.seq || 0) + 1,
    }));
  };

  const loadVideoPath = async (path: string) => {
    setError(null);
    setNotice(null);
    try {
      const meta = await probeVideo(path);
      setVideo(meta);
      setCues([]);
      setDraftId(null);
      setDraftSaveStatus("idle");
      setView("setup");
      setTimestamp(Math.min(2.0, meta.duration_sec * 0.1));
      setOutputPath(suggestOutputPath(path, `translated_${targetLang}`));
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

  const applyImportedSubtitleFile = async (srtPath: string) => {
    setError(null);
    try {
      const parsed = await parseSubtitle(srtPath, true);
      if (parsed.cues.length === 0) {
        setError("Imported subtitle file contained 0 valid cues.");
        return;
      }

      if (cues.length > 0 && cues.length === parsed.cues.length) {
        // Same cue count: populate translated column while keeping existing original OCR text
        setCues((prev) =>
          prev.map((c, idx) => ({
            ...c,
            translated_text: parsed.cues[idx].original_text,
          }))
        );
        setNotice(`Imported ${parsed.cues.length} translated lines into existing cues.`);
      } else {
        // Load fresh cues into both original and translated so user can review & burn immediately
        const imported = parsed.cues.map((c) => ({
          ...c,
          translated_text: c.original_text,
        }));
        setCues(imported);
        setTimestamp(imported[0].start_sec + 0.05);
        setView("review");
        setNotice(
          `Imported ${imported.length} cues${parsed.zawgyi_converted ? " (Zawgyi → Unicode)" : ""}. Auto-saving draft.`
        );
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const handleImportSrt = async () => {
    if (isTauriRuntime()) {
      const selected = await pickSubtitleFileNative();
      if (selected) await applyImportedSubtitleFile(selected);
    } else {
      srtInputRef.current?.click();
    }
  };

  const handleDeleteDraft = async (id: string) => {
    try {
      await deleteFlow2Draft(id);
      if (draftId === id) {
        setDraftId(null);
        localStorage.removeItem(LAST_DRAFT_STORAGE_KEY);
      }
      await refreshDrafts();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const handleExtractAndTranslate = async () => {
    if (!video) return;
    setError(null);
    setNotice(null);
    const out = outputPath.trim() || suggestOutputPath(video.video_path, `translated_${targetLang}`);
    setOutputPath(out);
    try {
      const snap = await startFlow2Extract({
        video_path: video.video_path,
        roi,
        source_language: sourceLang,
        target_language: targetLang,
        ocr_engine: ocrEngine,
        translation_provider: provider,
        sample_fps: sampleFps,
        preprocess_crops: preprocessCrops,
        run_translation: true,
        auto_encode: autoMode,
        output_path: autoMode ? out : null,
        cover_up: coverUp,
        style,
        encoder,
        quality,
      });
      setJob(snap);
      await subscribeToJob(snap.job_id, (update) => {
        setJob(update);
        if (update.status === "completed" && update.result?.cues) {
          const extracted = update.result.cues as SubtitleCue[];
          const returnedDraftId = update.result.draft_id as string | undefined;
          if (returnedDraftId) {
            setDraftId(returnedDraftId);
            localStorage.setItem(LAST_DRAFT_STORAGE_KEY, returnedDraftId);
          }
          setCues(extracted);
          setDraftSaveStatus("saved");
          setLastSavedAt(Date.now() / 1000);
          refreshDrafts();
          setNotice(
            `Extracted ${extracted.length} cues via ${String(update.result.ocr_engine_used || ocrEngine)} (auto-saved draft).`
          );
          if (extracted.length > 0) {
            setTimestamp(extracted[0].start_sec + 0.05);
            setView("review");
          }
        }
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const handleRetranslate = async (indices?: number[]) => {
    if (cues.length === 0) return;
    setError(null);
    try {
      const snap = await startFlow2Translate({
        cues,
        source_language: sourceLang,
        target_language: targetLang,
        provider,
        cue_indices: indices || null,
      });
      setJob(snap);
      await subscribeToJob(snap.job_id, (update) => {
        setJob(update);
        if (update.status === "completed" && update.result?.cues) {
          setCues(update.result.cues as SubtitleCue[]);
        }
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const handleEncodeFinal = async () => {
    if (!video || cues.length === 0) return;
    setError(null);
    const out = outputPath.trim() || suggestOutputPath(video.video_path, `translated_${targetLang}`);
    setOutputPath(out);
    try {
      const snap = await startFlow2Encode({
        video_path: video.video_path,
        cues,
        output_path: out,
        cover_up: { ...coverUp, roi },
        style,
        target_language: targetLang,
        encoder,
        quality,
      });
      setJob(snap);
      await subscribeToJob(snap.job_id, setJob);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const handleExportSrt = async (useTranslated: boolean) => {
    if (cues.length === 0) return;
    const suffix = useTranslated ? targetLang : sourceLang;
    if (isTauriRuntime()) {
      const dest = await pickSaveSrtNative(`subtitles_${suffix}.srt`);
      if (!dest) return;
      await exportSrtToDisk(cues, dest, useTranslated);
      setNotice(`Saved SRT to ${dest}`);
    } else {
      const text = await exportSrtText(cues, useTranslated);
      const blob = new Blob([text], { type: "text/plain;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `subtitles_${suffix}.srt`;
      a.click();
      URL.revokeObjectURL(url);
    }
  };

  const busy = job?.status === "queued" || job?.status === "running";

  return (
    <div className="space-y-4">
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
          await applyImportedSubtitleFile(up.path);
          e.target.value = "";
        }}
      />

      {/* 2-Page Sub-Navigation + Drafts Manager & Auto-Save Indicator */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <div
            role="tablist"
            aria-label="Flow 2 workspace pages"
            className="inline-flex items-center gap-1 rounded-xl border border-white/[0.09] bg-[#0B1120]/90 p-1"
          >
            <button
              type="button"
              role="tab"
              aria-selected={view === "setup"}
              onClick={() => setView("setup")}
              className={`cursor-pointer inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition-colors ${
                view === "setup"
                  ? "bg-[#EC4899]/22 text-white border border-[#EC4899]/50"
                  : "text-[#94A3B8] border border-transparent hover:text-white"
              }`}
            >
              <SlidersHorizontal size={14} aria-hidden="true" />
              <span>1. Setup &amp; Extract</span>
            </button>

            <button
              type="button"
              role="tab"
              aria-selected={view === "review"}
              onClick={() => setView("review")}
              className={`cursor-pointer inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition-colors ${
                view === "review"
                  ? "bg-[#2563EB]/25 text-white border border-[#2563EB]/60"
                  : "text-[#94A3B8] border border-transparent hover:text-white"
              }`}
            >
              <ListChecks size={14} aria-hidden="true" />
              <span>2. Review &amp; Export</span>
              {cues.length > 0 && (
                <span className="rounded-md bg-emerald-500/20 px-1.5 py-0.2 font-mono text-[10px] text-emerald-300">
                  {cues.length}
                </span>
              )}
            </button>
          </div>

          {/* Saved Drafts Drawer Toggle */}
          <button
            type="button"
            aria-expanded={draftsOpen}
            onClick={() => {
              refreshDrafts();
              setDraftsOpen((o) => !o);
            }}
            className={`cursor-pointer inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-semibold transition-colors ${
              draftsOpen
                ? "border-[#EC4899]/60 bg-[#EC4899]/18 text-white"
                : "border-white/10 bg-[#0B1120]/90 text-[#CBD5E1] hover:text-white hover:border-white/20"
            }`}
          >
            <ClockCounterClockwise size={15} className="text-[#EC4899]" aria-hidden="true" />
            <span>Drafts ({drafts.length})</span>
          </button>

          {/* Auto-Save Status Pill */}
          {draftSaveStatus !== "idle" && (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 text-[11px] font-medium text-emerald-300">
              <CheckCircle size={13} weight="fill" aria-hidden="true" />
              {draftSaveStatus === "saving"
                ? "Saving draft..."
                : `Draft auto-saved${lastSavedAt ? ` · ${formatSavedTime(lastSavedAt)}` : ""}`}
            </span>
          )}
        </div>

        {notice && (
          <div className="rounded-lg border border-emerald-500/40 bg-emerald-950/35 px-3 py-1 text-xs text-emerald-200">
            {notice}
          </div>
        )}
      </div>

      {/* Expandable Saved Drafts Manager */}
      {draftsOpen && (
        <div className="studio-card animate-panel-in rounded-2xl p-4 space-y-2.5">
          <div className="flex items-center justify-between">
            <div className="text-xs font-semibold text-white">
              Saved Flow 2 Drafts{" "}
              <span className="ml-1 font-normal text-[#94A3B8]">
                (Stored locally on disk — survives restarts &amp; crashes)
              </span>
            </div>
            <button
              type="button"
              onClick={() => setDraftsOpen(false)}
              className="cursor-pointer text-xs text-[#94A3B8] hover:text-white"
            >
              Close
            </button>
          </div>

          {drafts.length === 0 ? (
            <p className="text-xs text-[#94A3B8] py-2">
              No saved drafts yet. Drafts are created automatically as soon as OCR completes or you import an `.srt`.
            </p>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-2.5 max-h-64 overflow-y-auto">
              {drafts.map((d) => {
                const isCurrent = d.draft_id === draftId;
                return (
                  <div
                    key={d.draft_id}
                    className={`studio-inset rounded-xl p-3 flex flex-col justify-between gap-2 ${
                      isCurrent ? "border-[#EC4899]/60" : ""
                    }`}
                  >
                    <div className="min-w-0">
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate text-xs font-semibold text-white" title={d.video_path}>
                          {d.title}
                        </span>
                        {isCurrent && (
                          <span className="shrink-0 rounded bg-[#EC4899]/20 px-1.5 py-0.5 text-[10px] font-semibold text-pink-200">
                            Active
                          </span>
                        )}
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-1.5 font-mono text-[10px] text-[#94A3B8]">
                        <span>
                          {d.source_language.toUpperCase()} → {d.target_language.toUpperCase()}
                        </span>
                        <span>·</span>
                        <span>
                          {d.translated_count}/{d.cue_count} cues
                        </span>
                        <span>·</span>
                        <span>{formatSavedTime(d.updated_at)}</span>
                      </div>
                      {!d.video_exists && (
                        <div className="mt-1 text-[10px] text-amber-300">
                          Original video file moved/missing
                        </div>
                      )}
                    </div>

                    <div className="flex items-center justify-between gap-2 pt-1">
                      <button
                        type="button"
                        disabled={!d.video_exists}
                        onClick={() => resumeDraft(d.draft_id)}
                        className="cursor-pointer flex-1 rounded-lg bg-[#2563EB]/25 border border-[#2563EB]/50 px-2.5 py-1 text-[11px] font-semibold text-blue-200 hover:bg-[#2563EB]/40 disabled:opacity-40"
                      >
                        Resume Draft
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDeleteDraft(d.draft_id)}
                        aria-label={`Delete draft ${d.title}`}
                        className="cursor-pointer rounded-lg p-1.5 text-[#94A3B8] hover:bg-rose-500/20 hover:text-rose-300"
                      >
                        <Trash size={14} />
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {error && (
        <div className="rounded-xl border border-rose-500/45 bg-rose-950/45 px-3.5 py-2 text-xs text-rose-200">
          {error}
        </div>
      )}

      {/* VIEW 1: SETUP & EXTRACT */}
      {view === "setup" && (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 animate-panel-in">
          {/* Left: Video Picker + ROI Selector + Progress */}
          <div className="xl:col-span-8 space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <button
                type="button"
                onClick={handlePickVideo}
                className={`cursor-pointer md:col-span-2 studio-card flex items-center gap-3 rounded-2xl p-3.5 text-left transition-colors duration-150 ${
                  video ? "border-[#EC4899]/45" : "hover:border-[#EC4899]/60"
                }`}
              >
                <div className="rounded-xl bg-[#EC4899]/18 p-2.5 text-[#F472B6]">
                  <FilmSlate size={22} weight="duotone" aria-hidden="true" />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="text-xs font-semibold text-white truncate">
                    {video ? video.filename : "Select Video with Burned-in Subtitles"}
                  </div>
                  <div className="text-[11px] text-[#94A3B8] truncate">
                    {video
                      ? `${video.width}×${video.height} · ${formatBytes(video.file_size_bytes)}${
                          video.video_bitrate_bps
                            ? ` · ${(video.video_bitrate_bps / 1_000_000).toFixed(1)} Mbps`
                            : ""
                        }`
                      : "Pick or drag-drop MP4, MKV, MOV, WebM"}
                  </div>
                </div>
              </button>

              <button
                type="button"
                disabled={!video}
                onClick={handleImportSrt}
                title="Already have an .srt? Import it straight into Review & Cover-Up without re-running OCR"
                className="cursor-pointer studio-card flex items-center gap-2.5 rounded-2xl p-3.5 text-left hover:border-emerald-400/60 disabled:opacity-45 disabled:cursor-not-allowed transition-colors"
              >
                <div className="rounded-xl bg-emerald-500/15 p-2 text-emerald-300">
                  <FileText size={20} weight="duotone" aria-hidden="true" />
                </div>
                <div className="min-w-0">
                  <div className="text-xs font-semibold text-white">Import .srt</div>
                  <div className="text-[11px] text-[#94A3B8] truncate">Skip OCR &amp; review</div>
                </div>
              </button>
            </div>

            <VideoPreviewCanvas
              video={video}
              timestamp={timestamp}
              onTimestampChange={setTimestamp}
              seekRequest={seekRequest}
              onPickVideo={handlePickVideo}
              onDropVideoFile={handleDropVideo}
              cues={cues}
              useTranslated={true}
              style={style}
              coverUp={{ ...coverUp, roi }}
              targetLanguage={targetLang}
              defaultShowOverlay={false}
              showRoiSelector={true}
              roi={roi}
              onRoiChange={handleRoiChange}
            />

            <JobProgressBar
              job={job}
              onCancel={job ? () => cancelJob(job.job_id) : undefined}
            />
          </div>

          {/* Right: OCR & Translation Settings */}
          <div className="xl:col-span-4 space-y-4">
            <div className="studio-card rounded-2xl p-4 space-y-3 text-xs">
              <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.08em] text-[#94A3B8]">
                <MagicWand size={15} weight="duotone" className="text-[#EC4899]" aria-hidden="true" />
                <span>OCR &amp; Translation Setup</span>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <label className="flex flex-col gap-1">
                  <span className="text-[#94A3B8]">Original Language</span>
                  <select
                    value={sourceLang}
                    onChange={(e) => setSourceLang(e.target.value as LanguageCode)}
                    className="studio-inset rounded-lg px-2 py-1.5 text-xs text-white"
                  >
                    {(Object.keys(LANGUAGE_LABELS) as LanguageCode[]).map((c) => (
                      <option key={c} value={c} className="bg-[#0F172A]">
                        {LANGUAGE_LABELS[c]}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="flex flex-col gap-1">
                  <span className="text-[#94A3B8]">Translate To</span>
                  <select
                    value={targetLang}
                    onChange={(e) => handleTargetLangChange(e.target.value as LanguageCode)}
                    className="studio-inset rounded-lg px-2 py-1.5 text-xs text-white"
                  >
                    {(Object.keys(LANGUAGE_LABELS) as LanguageCode[]).map((c) => (
                      <option key={c} value={c} className="bg-[#0F172A]">
                        {LANGUAGE_LABELS[c]}
                      </option>
                    ))}
                  </select>
                </label>
              </div>

              <label className="flex flex-col gap-1">
                <span className="text-[#94A3B8]">OCR Engine</span>
                <select
                  value={ocrEngine}
                  onChange={(e) => setOcrEngine(e.target.value as OCREngineType)}
                  className="studio-inset rounded-lg px-2 py-1.5 text-xs text-white"
                >
                  {(Object.keys(OCR_ENGINE_LABELS) as OCREngineType[]).map((k) => (
                    <option key={k} value={k} className="bg-[#0F172A]">
                      {OCR_ENGINE_LABELS[k]}
                    </option>
                  ))}
                </select>
              </label>

              <label className="flex flex-col gap-1">
                <span className="text-[#94A3B8]">Translation Provider</span>
                <select
                  value={provider}
                  onChange={(e) => setProvider(e.target.value as ProviderType)}
                  className="studio-inset rounded-lg px-2 py-1.5 text-xs text-white"
                >
                  {(Object.keys(PROVIDER_LABELS) as ProviderType[]).map((k) => (
                    <option key={k} value={k} className="bg-[#0F172A]">
                      {PROVIDER_LABELS[k]}
                    </option>
                  ))}
                </select>
              </label>

              <label className="flex flex-col gap-1">
                <span className="flex justify-between text-[#94A3B8]">
                  <span>Frame Sampling Rate</span>
                  <span className="font-mono text-white">{sampleFps.toFixed(1)} fps</span>
                </span>
                <input
                  type="range"
                  min={1}
                  max={5}
                  step={0.5}
                  value={sampleFps}
                  onChange={(e) => setSampleFps(Number(e.target.value))}
                  className="cursor-pointer"
                />
              </label>

              {(sourceLang === "my" || ocrEngine === "surya_gguf") && (
                <label className="inline-flex items-center gap-2 cursor-pointer text-[#CBD5E1]">
                  <input
                    type="checkbox"
                    checked={preprocessCrops}
                    onChange={(e) => setPreprocessCrops(e.target.checked)}
                    className="accent-emerald-500"
                  />
                  <span>Preprocess Burmese crops for Surya document OCR</span>
                </label>
              )}

              <label className="studio-inset flex items-center justify-between rounded-xl px-3 py-2 cursor-pointer">
                <span className="inline-flex items-center gap-1.5 font-medium text-white">
                  <Lightning size={14} weight="fill" className="text-[#EC4899]" aria-hidden="true" />
                  1-Click Auto Mode (skip review)
                </span>
                <input
                  type="checkbox"
                  checked={autoMode}
                  onChange={(e) => setAutoMode(e.target.checked)}
                  className="accent-[#EC4899]"
                />
              </label>

              <button
                type="button"
                disabled={!video || busy}
                onClick={handleExtractAndTranslate}
                className="cursor-pointer w-full inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-[#DB2777] to-[#EC4899] px-4 py-2.5 text-xs font-semibold text-white shadow-[0_0_18px_rgba(236,72,153,0.35)] hover:opacity-95 disabled:opacity-40 disabled:cursor-not-allowed transition-opacity"
              >
                <MagicWand size={16} weight="fill" aria-hidden="true" />
                <span>{autoMode ? "Run 1-Click OCR + Translate + Burn" : "Extract & Translate Subtitles"}</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* VIEW 2: SIDE-BY-SIDE REVIEW & EXPORT */}
      {view === "review" && (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start animate-panel-in">
          {/* Left: Video Monitor + Cover-Up / Style / Final Export directly beneath */}
          <div className="xl:col-span-7 space-y-4">
            <VideoPreviewCanvas
              video={video}
              timestamp={timestamp}
              onTimestampChange={setTimestamp}
              seekRequest={seekRequest}
              onPickVideo={handlePickVideo}
              onDropVideoFile={handleDropVideo}
              cues={cues}
              useTranslated={true}
              style={style}
              coverUp={{ ...coverUp, roi }}
              targetLanguage={targetLang}
              defaultShowOverlay={false}
              showRoiSelector={false}
              roi={roi}
              onRoiChange={handleRoiChange}
            />

            <JobProgressBar
              job={job}
              onCancel={job ? () => cancelJob(job.job_id) : undefined}
            />

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <CoverUpControls config={{ ...coverUp, roi }} onChange={setCoverUp} />
              <StyleEditorPanel
                style={style}
                onChange={setStyle}
                fonts={settingsData?.fonts || ["Noto Sans Myanmar", "Noto Sans SC", "Noto Sans JP", "Noto Sans", "Arial"]}
                previewLanguage={targetLang}
              />
            </div>

            <div className="studio-card rounded-2xl p-4 space-y-3">
              <div className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#94A3B8]">
                Final Cover-Up &amp; Burn-In Export
              </div>
              <div className="flex flex-col sm:flex-row gap-2">
                <div className="flex flex-1 gap-2 min-w-0">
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
                    onClick={async () => {
                      const p = await pickSaveVideoNative(
                        outputPath || suggestOutputPath(video?.video_path || "", `translated_${targetLang}`)
                      );
                      if (p) setOutputPath(p);
                    }}
                    title="Choose custom save folder & filename"
                    aria-label="Choose output video path"
                    className="cursor-pointer inline-flex items-center gap-1.5 rounded-lg border border-white/12 bg-white/[0.06] px-2.5 text-xs font-medium text-white hover:bg-white/[0.12] transition-colors shrink-0"
                  >
                    <FloppyDisk size={15} aria-hidden="true" />
                    <span>Browse</span>
                  </button>
                </div>

                <select
                  value={encoder}
                  onChange={(e) => setEncoder(e.target.value as EncoderPreference)}
                  aria-label="H.264 encoder"
                  className="studio-inset rounded-lg px-2 py-1.5 text-xs text-white"
                >
                  <option value="auto" className="bg-[#0F172A]">Auto (GPU)</option>
                  {(settingsData?.available_encoders || ["libx264"]).map((enc) => (
                    <option key={enc} value={enc} className="bg-[#0F172A]">
                      {enc}
                    </option>
                  ))}
                </select>

                <select
                  value={quality}
                  onChange={(e) => setQuality(e.target.value as QualityPreset)}
                  aria-label="Quality preset"
                  className="studio-inset rounded-lg px-2 py-1.5 text-xs text-white"
                >
                  <option value="match_source" className="bg-[#0F172A]">Match Source Size</option>
                  <option value="fast" className="bg-[#0F172A]">Fast (Compact)</option>
                  <option value="balanced" className="bg-[#0F172A]">Balanced</option>
                  <option value="high" className="bg-[#0F172A]">High Quality</option>
                </select>
              </div>

              <button
                type="button"
                disabled={!video || cues.length === 0 || busy}
                onClick={handleEncodeFinal}
                className="cursor-pointer w-full inline-flex items-center justify-center gap-2 rounded-xl bg-[#2563EB] px-4 py-2.5 text-sm font-semibold text-white shadow-[0_0_20px_rgba(37,99,235,0.4)] hover:bg-[#1D4ED8] disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
              >
                <PlayCircle size={18} weight="fill" aria-hidden="true" />
                <span>Cover Old Subs &amp; Burn Final Video</span>
              </button>
            </div>
          </div>

          {/* Right: Sticky Full-Height Side-by-Side Subtitle Review Panel */}
          <div className="xl:col-span-5 xl:sticky xl:top-[76px]">
            <SubtitleReviewTable
              cues={cues}
              currentTimestamp={timestamp}
              onChange={setCues}
              onCuePlay={handleCuePlay}
              onRetranslate={handleRetranslate}
              onExportSrt={handleExportSrt}
              onImportSrt={handleImportSrt}
              busy={busy}
            />
          </div>
        </div>
      )}
    </div>
  );
};
