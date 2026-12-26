import React, { useEffect, useRef, useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  ArrowsOutLineVertical,
  ClosedCaptioning,
  CornersIn,
  CornersOut,
  Eye,
  EyeSlash,
  FilmStrip,
  Pause,
  Play,
  SkipBack,
  SkipForward,
  Sparkle,
  UploadSimple,
} from "@phosphor-icons/react";
import { buildMediaUrl, getConnection, renderPreviewFrame } from "../api/client";
import type {
  CoverUpConfig,
  LanguageCode,
  MediaProbeResponse,
  ROIBox,
  SubtitleCue,
  SubtitleStyle,
} from "../types";
import type { BackendConnection } from "../utils/tauri";
import { formatTimecode } from "../utils/time";

export interface SeekRequest {
  time: number;
  autoplay?: boolean;
  seq: number;
}

interface Props {
  video: MediaProbeResponse | null;
  timestamp: number;
  onTimestampChange: (t: number) => void;
  seekRequest?: SeekRequest | null;
  onPickVideo?: () => void;
  onDropVideoFile?: (file: File) => void;
  cues?: SubtitleCue[] | null;
  srtPath?: string | null;
  useTranslated?: boolean;
  style: SubtitleStyle;
  coverUp?: CoverUpConfig | null;
  targetLanguage?: LanguageCode | null;
  autoConvertZawgyi?: boolean;
  defaultShowOverlay?: boolean;
  showRoiSelector?: boolean;
  roi?: ROIBox;
  onRoiChange?: (roi: ROIBox) => void;
}

type DragMode = "move" | "nw" | "ne" | "sw" | "se" | null;

export const VideoPreviewCanvas: React.FC<Props> = ({
  video,
  timestamp,
  onTimestampChange,
  seekRequest,
  onPickVideo,
  onDropVideoFile,
  cues,
  srtPath,
  useTranslated = false,
  style,
  coverUp,
  targetLanguage,
  autoConvertZawgyi = true,
  defaultShowOverlay = true,
  showRoiSelector = false,
  roi,
  onRoiChange,
}) => {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const stageRef = useRef<HTMLDivElement | null>(null);
  const [conn, setConn] = useState<BackendConnection | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [showLiveOverlay, setShowLiveOverlay] = useState(defaultShowOverlay);
  const [dragOver, setDragOver] = useState(false);
  const [accuratePngUrl, setAccuratePngUrl] = useState<string | null>(null);
  const [renderingFrame, setRenderingFrame] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);

  const dragStateRef = useRef<{
    mode: DragMode;
    startX: number;
    startY: number;
    orig: ROIBox;
  } | null>(null);

  useEffect(() => {
    getConnection().then(setConn);
  }, []);

  useEffect(() => {
    return () => {
      if (accuratePngUrl) URL.revokeObjectURL(accuratePngUrl);
    };
  }, [accuratePngUrl]);

  useEffect(() => {
    setAccuratePngUrl(null);
    setPreviewError(null);
    setIsPlaying(false);
  }, [video?.video_path]);

  useEffect(() => {
    const el = videoRef.current;
    if (!el || !video?.native_playable) return;
    if (Math.abs(el.currentTime - timestamp) > 0.15) {
      el.currentTime = timestamp;
    }
  }, [timestamp, video?.native_playable]);

  // Handle explicit seek-and-play requests (e.g. clicking a subtitle cue card)
  useEffect(() => {
    if (!seekRequest || !video) return;
    const clamped = Math.max(0, Math.min(video.duration_sec || 0, seekRequest.time));
    onTimestampChange(clamped);
    setAccuratePngUrl(null);
    const el = videoRef.current;
    if (el && video.native_playable) {
      el.currentTime = clamped;
      if (seekRequest.autoplay) {
        el.play()
          .then(() => setIsPlaying(true))
          .catch(() => {});
      }
    }
  }, [seekRequest?.seq]);

  const togglePlay = () => {
    const el = videoRef.current;
    if (!el) return;
    if (accuratePngUrl) setAccuratePngUrl(null);
    if (el.paused) {
      el.play().catch(() => {});
      setIsPlaying(true);
    } else {
      el.pause();
      setIsPlaying(false);
    }
  };

  const seekTo = (t: number) => {
    const clamped = Math.max(0, Math.min(video?.duration_sec || 0, t));
    onTimestampChange(clamped);
    if (videoRef.current) {
      videoRef.current.currentTime = clamped;
    }
  };

  const handleRenderAccurateFrame = async () => {
    if (!video) return;
    setRenderingFrame(true);
    setPreviewError(null);
    try {
      if (videoRef.current && !videoRef.current.paused) {
        videoRef.current.pause();
        setIsPlaying(false);
      }
      const url = await renderPreviewFrame({
        video_path: video.video_path,
        timestamp_sec: timestamp,
        srt_path: cues && cues.length > 0 ? null : srtPath,
        cues: cues && cues.length > 0 ? cues : null,
        use_translated: useTranslated,
        style,
        cover_up: coverUp || null,
        target_language: targetLanguage || null,
        auto_convert_zawgyi: autoConvertZawgyi,
      });
      setAccuratePngUrl((prev) => {
        if (prev) URL.revokeObjectURL(prev);
        return url;
      });
    } catch (err) {
      setPreviewError(err instanceof Error ? err.message : String(err));
    } finally {
      setRenderingFrame(false);
    }
  };

  // Studio keyboard shortcuts (Space: play/pause, Left/Right: seek, P: FFmpeg accurate frame)
  useEffect(() => {
    if (!video) return;
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable)
      ) {
        return;
      }
      if (e.code === "Space" && video.native_playable) {
        e.preventDefault();
        togglePlay();
      } else if (e.code === "ArrowLeft") {
        e.preventDefault();
        seekTo(timestamp - (e.shiftKey ? 5 : 0.5));
      } else if (e.code === "ArrowRight") {
        e.preventDefault();
        seekTo(timestamp + (e.shiftKey ? 5 : 0.5));
      } else if (e.key.toLowerCase() === "p" && !e.ctrlKey && !e.metaKey) {
        e.preventDefault();
        handleRenderAccurateFrame();
      } else if (e.key.toLowerCase() === "h" && !e.ctrlKey && !e.metaKey) {
        e.preventDefault();
        setShowLiveOverlay((prev) => !prev);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  });

  // Single-pointer accessible ROI adjustments (WCAG 2.2 Dragging Movements compliance)
  const adjustRoi = (dy: number, dh: number) => {
    if (!roi || !onRoiChange) return;
    const h = Math.max(0.06, Math.min(0.6, Number((roi.h + dh).toFixed(4))));
    const y = Math.max(0, Math.min(1 - h, Number((roi.y + dy).toFixed(4))));
    onRoiChange({ ...roi, y, h });
  };

  const startDrag = (mode: DragMode, e: React.PointerEvent) => {
    if (!roi || !onRoiChange) return;
    e.preventDefault();
    e.stopPropagation();
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    dragStateRef.current = {
      mode,
      startX: e.clientX,
      startY: e.clientY,
      orig: { ...roi },
    };
  };

  const handlePointerMove = (e: React.PointerEvent) => {
    const ds = dragStateRef.current;
    const stage = stageRef.current;
    if (!ds || !stage || !onRoiChange) return;
    const rect = stage.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;

    const dx = (e.clientX - ds.startX) / rect.width;
    const dy = (e.clientY - ds.startY) / rect.height;
    let { x, y, w, h } = ds.orig;
    const minSize = 0.05;

    if (ds.mode === "move") {
      x = Math.max(0, Math.min(1 - w, x + dx));
      y = Math.max(0, Math.min(1 - h, y + dy));
    } else if (ds.mode === "nw") {
      const nx = Math.max(0, Math.min(x + w - minSize, x + dx));
      const ny = Math.max(0, Math.min(y + h - minSize, y + dy));
      w = x + w - nx;
      h = y + h - ny;
      x = nx;
      y = ny;
    } else if (ds.mode === "ne") {
      const ny = Math.max(0, Math.min(y + h - minSize, y + dy));
      w = Math.max(minSize, Math.min(1 - x, w + dx));
      h = y + h - ny;
      y = ny;
    } else if (ds.mode === "sw") {
      const nx = Math.max(0, Math.min(x + w - minSize, x + dx));
      w = x + w - nx;
      x = nx;
      h = Math.max(minSize, Math.min(1 - y, h + dy));
    } else if (ds.mode === "se") {
      w = Math.max(minSize, Math.min(1 - x, w + dx));
      h = Math.max(minSize, Math.min(1 - y, h + dy));
    }

    onRoiChange({
      x: Number(x.toFixed(4)),
      y: Number(y.toFixed(4)),
      w: Number(w.toFixed(4)),
      h: Number(h.toFixed(4)),
    });
  };

  const endDrag = () => {
    dragStateRef.current = null;
  };

  const activeCue = cues?.find((c) => timestamp >= c.start_sec && timestamp <= c.end_sec);
  const liveText = activeCue
    ? useTranslated && activeCue.translated_text.trim()
      ? activeCue.translated_text
      : activeCue.original_text
    : "";

  const streamUrl =
    video && conn ? buildMediaUrl(conn, "/api/media/stream", video.video_path) : null;

  const roiPixels =
    video && roi
      ? {
          x: Math.round(roi.x * video.width),
          y: Math.round(roi.y * video.height),
          w: Math.round(roi.w * video.width),
          h: Math.round(roi.h * video.height),
        }
      : null;

  const duration = video?.duration_sec || 0;

  return (
    <div className="studio-card flex flex-col rounded-2xl overflow-hidden">
      {/* Monitor Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 border-b border-white/[0.08] bg-[#0B1120]/80">
        <div className="flex items-center gap-2 text-xs text-[#94A3B8] min-w-0">
          <FilmStrip size={16} weight="duotone" className="text-[#EC4899] shrink-0" aria-hidden="true" />
          {video ? (
            <span className="truncate font-semibold text-white" title={video.video_path}>
              {video.filename}
            </span>
          ) : (
            <span className="font-medium text-[#94A3B8]">Cinema Monitor</span>
          )}
          {video && (
            <span className="shrink-0 rounded-md border border-white/10 bg-white/[0.04] px-2 py-0.5 font-mono text-[11px] text-[#CBD5E1]">
              {video.width}×{video.height} · {video.fps.toFixed(1)}fps · {video.video_codec.toUpperCase()}
            </span>
          )}
        </div>

        <div className="flex items-center gap-2">
          {video && (cues?.length || srtPath) ? (
            <button
              type="button"
              aria-pressed={showLiveOverlay}
              onClick={() => setShowLiveOverlay((prev) => !prev)}
              title="Toggle live subtitle preview overlay (Shortcut: H)"
              className={`cursor-pointer inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition-colors duration-150 ${
                showLiveOverlay
                  ? "border-[#EC4899]/60 bg-[#EC4899]/18 text-pink-100 hover:bg-[#EC4899]/28"
                  : "border-white/12 bg-white/[0.05] text-[#94A3B8] hover:text-white hover:bg-white/[0.1]"
              }`}
            >
              {showLiveOverlay ? (
                <ClosedCaptioning size={14} weight="fill" aria-hidden="true" />
              ) : (
                <EyeSlash size={14} aria-hidden="true" />
              )}
              <span>{showLiveOverlay ? "Overlay: On (H)" : "Overlay: Hidden (H)"}</span>
            </button>
          ) : null}
          {accuratePngUrl && (
            <button
              type="button"
              onClick={() => setAccuratePngUrl(null)}
              className="cursor-pointer rounded-lg border border-white/12 bg-white/[0.06] px-2.5 py-1 text-xs font-medium text-white hover:bg-white/[0.12] transition-colors duration-150"
            >
              Live Video
            </button>
          )}
          <button
            type="button"
            disabled={!video || renderingFrame}
            onClick={handleRenderAccurateFrame}
            className="cursor-pointer inline-flex items-center gap-1.5 rounded-lg bg-[#2563EB] px-3 py-1 text-xs font-semibold text-white shadow-[0_0_12px_rgba(37,99,235,0.35)] hover:bg-[#1D4ED8] disabled:opacity-40 disabled:cursor-not-allowed transition-colors duration-150"
            title="Render this exact frame through FFmpeg libass + cover-up (Shortcut: P)"
          >
            <Eye size={14} weight="bold" aria-hidden="true" />
            <span>{renderingFrame ? "Rendering..." : "Accurate Frame (P)"}</span>
          </button>
        </div>
      </div>

      {/* OLED Black Cinema Stage */}
      <div
        onDragOver={(e) => {
          if (!onDropVideoFile) return;
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragOver(false);
          const f = e.dataTransfer.files?.[0];
          if (f && onDropVideoFile) onDropVideoFile(f);
        }}
        className={`relative flex items-center justify-center bg-[#04060B] min-h-[300px] max-h-[460px] select-none transition-colors ${
          dragOver ? "ring-2 ring-inset ring-[#EC4899] bg-[#EC4899]/10" : ""
        }`}
      >
        {!video ? (
          <button
            type="button"
            onClick={onPickVideo}
            className="cursor-pointer group flex flex-col items-center justify-center gap-3 px-8 py-16 text-center rounded-xl transition-colors"
          >
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl border border-white/10 bg-[#131C30] text-[#EC4899] group-hover:border-[#EC4899]/60 group-hover:shadow-[0_0_24px_rgba(236,72,153,0.28)] transition-all duration-200">
              <UploadSimple size={26} weight="duotone" aria-hidden="true" />
            </div>
            <div>
              <p className="text-sm font-semibold text-white">
                Click to select a video or drop it here
              </p>
              <p className="mt-1 text-xs text-[#94A3B8]">
                Reads MP4, MKV, MOV, AVI, WebM directly from disk with zero cloud uploads
              </p>
            </div>
          </button>
        ) : (
          <div
            ref={stageRef}
            onPointerMove={handlePointerMove}
            onPointerUp={endDrag}
            className="relative inline-flex max-h-[440px] max-w-full items-center justify-center overflow-hidden"
            style={{ aspectRatio: `${video.width} / ${video.height}` }}
          >
            {video.native_playable && streamUrl ? (
              <video
                ref={videoRef}
                src={streamUrl}
                className="h-full w-full object-contain"
                onTimeUpdate={(e) => {
                  const t = e.currentTarget.currentTime;
                  if (Math.abs(t - timestamp) >= 0.08) onTimestampChange(t);
                }}
                onEnded={() => setIsPlaying(false)}
              />
            ) : (
              <div className="flex h-full w-full flex-col items-center justify-center gap-2 bg-[#090D16] p-8 text-center text-xs text-[#94A3B8]">
                <Sparkle size={26} className="text-[#EC4899]" aria-hidden="true" />
                <p className="font-medium text-white">
                  Container ({video.video_codec.toUpperCase()}) uses FFmpeg frame preview
                </p>
                <p>Press &ldquo;Accurate Frame (P)&rdquo; to inspect any timestamp pixel-for-pixel.</p>
              </div>
            )}

            {/* Pixel-exact FFmpeg PNG overlay */}
            {accuratePngUrl && (
              <>
                <img
                  src={accuratePngUrl}
                  alt="FFmpeg accurate frame preview"
                  className="absolute inset-0 h-full w-full object-contain pointer-events-none"
                />
                <span className="pointer-events-none absolute top-2.5 left-2.5 rounded-md border border-emerald-400/40 bg-black/75 px-2 py-0.5 font-mono text-[10px] font-semibold text-emerald-300 backdrop-blur-xs">
                  FFMPEG 1:1 PREVIEW
                </span>
              </>
            )}

            {/* Live Cover-Up Mask Preview when Overlay is On */}
            {!accuratePngUrl &&
              showLiveOverlay &&
              coverUp &&
              (coverUp.mode === "solid_bar" || coverUp.mode === "blur") &&
              coverUp.roi && (
                <div
                  className="pointer-events-none absolute"
                  style={{
                    left: `${coverUp.roi.x * 100}%`,
                    top: `${coverUp.roi.y * 100}%`,
                    width: `${coverUp.roi.w * 100}%`,
                    height: `${coverUp.roi.h * 100}%`,
                    backgroundColor:
                      coverUp.mode === "solid_bar" ? coverUp.color : "rgba(0,0,0,0.12)",
                    opacity: coverUp.mode === "solid_bar" ? coverUp.opacity : 1,
                    backdropFilter:
                      coverUp.mode === "blur" ? `blur(${Math.max(4, Math.round(coverUp.blur_radius * 0.7))}px)` : undefined,
                  }}
                />
              )}

            {/* Lightweight CSS subtitle preview while scrubbing */}
            {!accuratePngUrl && showLiveOverlay && liveText && (
              <div
                className="pointer-events-none absolute inset-x-4 flex justify-center text-center"
                style={{
                  bottom: style.alignment <= 3 ? `${Math.min(40, style.margin_v / 6)}%` : undefined,
                  top: style.alignment >= 7 ? `${Math.min(40, style.margin_v / 6)}%` : undefined,
                }}
              >
                <span
                  className="whitespace-pre-line rounded px-2.5 py-0.5 leading-snug"
                  style={{
                    fontFamily: `"${style.font_name}", "Noto Sans Myanmar", "Noto Sans SC", "Noto Sans JP", sans-serif`,
                    fontSize: `${Math.max(12, Math.round(style.font_size * 0.45))}px`,
                    color: style.primary_color,
                    fontWeight: style.bold ? 700 : 500,
                    fontStyle: style.italic ? "italic" : "normal",
                    backgroundColor:
                      style.box_enabled || coverUp?.mode === "opaque_box"
                        ? `${style.box_color}cc`
                        : "transparent",
                    textShadow: `0 0 ${Math.max(2, style.outline_width)}px ${style.outline_color}, 0 1px 4px #000`,
                  }}
                >
                  {liveText}
                </span>
              </div>
            )}

            {/* Interactive Video-Pink ROI Box (Flow 2) */}
            {showRoiSelector && roi && onRoiChange && (
              <div
                onPointerDown={(e) => startDrag("move", e)}
                className="absolute border-2 border-[#EC4899] bg-[#EC4899]/14 shadow-[0_0_18px_rgba(236,72,153,0.35)] cursor-move"
                style={{
                  left: `${roi.x * 100}%`,
                  top: `${roi.y * 100}%`,
                  width: `${roi.w * 100}%`,
                  height: `${roi.h * 100}%`,
                }}
              >
                <div className="pointer-events-none absolute -top-5 left-0 rounded bg-[#EC4899] px-1.5 py-0.5 font-mono text-[10px] font-bold text-black shadow">
                  ROI {roiPixels ? `${roiPixels.w}×${roiPixels.h}px` : ""}
                </div>
                {(["nw", "ne", "sw", "se"] as const).map((corner) => (
                  <div
                    key={corner}
                    onPointerDown={(e) => startDrag(corner, e)}
                    className={`absolute h-3 w-3 rounded-sm border border-black bg-[#EC4899] ${
                      corner === "nw"
                        ? "-top-1.5 -left-1.5 cursor-nwse-resize"
                        : corner === "ne"
                        ? "-top-1.5 -right-1.5 cursor-nesw-resize"
                        : corner === "sw"
                        ? "-bottom-1.5 -left-1.5 cursor-nesw-resize"
                        : "-bottom-1.5 -right-1.5 cursor-nwse-resize"
                    }`}
                  />
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Studio Transport + Cue Timeline Strip + Accessible ROI Controls */}
      <div className="flex flex-col gap-2.5 px-4 py-3 border-t border-white/[0.08] bg-[#0B1120]/90">
        {/* Visual Cue Marker Track */}
        {video && cues && cues.length > 0 && duration > 0 && (
          <div
            className="relative h-2.5 w-full rounded-full bg-[#090D16] border border-white/[0.06] overflow-hidden"
            title="Click a marker to jump to that subtitle cue"
          >
            {cues.map((c) => {
              const left = Math.max(0, Math.min(100, (c.start_sec / duration) * 100));
              const width = Math.max(0.8, Math.min(100 - left, ((c.end_sec - c.start_sec) / duration) * 100));
              const isActive = timestamp >= c.start_sec && timestamp <= c.end_sec;
              return (
                <button
                  key={c.index}
                  type="button"
                  onClick={() => seekTo(c.start_sec + 0.05)}
                  aria-label={`Jump to cue ${c.index}`}
                  style={{ left: `${left}%`, width: `${width}%` }}
                  className={`cursor-pointer absolute top-0 bottom-0 transition-colors ${
                    isActive ? "bg-[#EC4899]" : "bg-[#2563EB]/75 hover:bg-[#3B82F6]"
                  }`}
                />
              );
            })}
          </div>
        )}

        {/* Scrubber Row */}
        <div className="flex items-center gap-2.5">
          <button
            type="button"
            disabled={!video?.native_playable}
            onClick={togglePlay}
            aria-label={isPlaying ? "Pause video (Space)" : "Play video (Space)"}
            className="cursor-pointer rounded-lg border border-white/10 bg-[#192134] p-1.5 text-white hover:bg-[#232F4A] disabled:opacity-35 transition-colors duration-150"
          >
            {isPlaying ? <Pause size={15} weight="fill" /> : <Play size={15} weight="fill" />}
          </button>
          <button
            type="button"
            disabled={!video}
            onClick={() => seekTo(timestamp - 1)}
            aria-label="Back 1 second"
            className="cursor-pointer rounded-lg border border-white/10 bg-[#192134] p-1.5 text-[#94A3B8] hover:text-white hover:bg-[#232F4A] disabled:opacity-35 transition-colors duration-150"
          >
            <SkipBack size={14} />
          </button>
          <button
            type="button"
            disabled={!video}
            onClick={() => seekTo(timestamp + 1)}
            aria-label="Forward 1 second"
            className="cursor-pointer rounded-lg border border-white/10 bg-[#192134] p-1.5 text-[#94A3B8] hover:text-white hover:bg-[#232F4A] disabled:opacity-35 transition-colors duration-150"
          >
            <SkipForward size={14} />
          </button>

          <input
            type="range"
            min={0}
            max={duration || 1}
            step={0.05}
            value={Math.min(timestamp, duration)}
            disabled={!video}
            onChange={(e) => seekTo(Number(e.target.value))}
            aria-label="Video timeline scrubber"
            className="flex-1 cursor-pointer"
          />

          <span className="shrink-0 font-mono text-xs text-[#CBD5E1] tabular-nums">
            {formatTimecode(timestamp)} <span className="text-[#64748B]">/</span> {formatTimecode(duration)}
          </span>
        </div>

        {/* Accessible Single-Click ROI Toolbar + Keyboard Hint */}
        {showRoiSelector && roi && onRoiChange ? (
          <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-white/[0.06] text-[11px] text-[#94A3B8]">
            <div className="flex flex-wrap items-center gap-1.5">
              <CornersOut size={14} className="text-[#EC4899]" aria-hidden="true" />
              <span className="font-medium text-[#CBD5E1]">Subtitle ROI:</span>
              <button
                type="button"
                onClick={() => adjustRoi(-0.02, 0)}
                aria-label="Move ROI up"
                title="Move ROI up"
                className="cursor-pointer inline-flex items-center gap-1 rounded border border-white/10 bg-[#192134] px-1.5 py-0.5 text-white hover:bg-[#25314D] transition-colors"
              >
                <ArrowUp size={12} aria-hidden="true" />
                Up
              </button>
              <button
                type="button"
                onClick={() => adjustRoi(0.02, 0)}
                aria-label="Move ROI down"
                title="Move ROI down"
                className="cursor-pointer inline-flex items-center gap-1 rounded border border-white/10 bg-[#192134] px-1.5 py-0.5 text-white hover:bg-[#25314D] transition-colors"
              >
                <ArrowDown size={12} aria-hidden="true" />
                Down
              </button>
              <button
                type="button"
                onClick={() => adjustRoi(-0.01, 0.02)}
                aria-label="Increase ROI height"
                title="Make ROI taller"
                className="cursor-pointer inline-flex items-center gap-1 rounded border border-white/10 bg-[#192134] px-1.5 py-0.5 text-white hover:bg-[#25314D] transition-colors"
              >
                <ArrowsOutLineVertical size={12} aria-hidden="true" />
                +H
              </button>
              <button
                type="button"
                onClick={() => adjustRoi(0.01, -0.02)}
                aria-label="Decrease ROI height"
                title="Make ROI shorter"
                className="cursor-pointer inline-flex items-center gap-1 rounded border border-white/10 bg-[#192134] px-1.5 py-0.5 text-white hover:bg-[#25314D] transition-colors"
              >
                <CornersIn size={12} aria-hidden="true" />
                -H
              </button>
            </div>

            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => onRoiChange({ x: 0.05, y: 0.82, w: 0.9, h: 0.14 })}
                className="cursor-pointer rounded border border-white/10 bg-[#192134] px-2 py-0.5 text-white hover:border-[#EC4899]/60 transition-colors"
              >
                Bottom 14%
              </button>
              <button
                type="button"
                onClick={() => onRoiChange({ x: 0.05, y: 0.75, w: 0.9, h: 0.21 })}
                className="cursor-pointer rounded border border-white/10 bg-[#192134] px-2 py-0.5 text-white hover:border-[#EC4899]/60 transition-colors"
              >
                Bottom 21%
              </button>
              <button
                type="button"
                onClick={() => onRoiChange({ x: 0.05, y: 0.04, w: 0.9, h: 0.15 })}
                className="cursor-pointer rounded border border-white/10 bg-[#192134] px-2 py-0.5 text-white hover:border-[#EC4899]/60 transition-colors"
              >
                Top 15%
              </button>
            </div>
          </div>
        ) : (
          video && (
            <div className="flex items-center justify-between text-[11px] text-[#64748B]">
              <span>Shortcuts: Space (Play) · ←/→ (±0.5s) · H (Hide/Show Overlay) · P (FFmpeg 1:1 Frame)</span>
            </div>
          )
        )}

        {previewError && (
          <p className="text-xs text-rose-300 bg-rose-950/45 border border-rose-500/40 rounded-lg px-3 py-1.5">
            {previewError}
          </p>
        )}
      </div>
    </div>
  );
};
