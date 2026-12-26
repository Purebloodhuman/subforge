import React, { useMemo, useState } from "react";
import {
  ArrowsClockwise,
  DownloadSimple,
  MagnifyingGlass,
  Play,
  Trash,
  UploadSimple,
} from "@phosphor-icons/react";
import type { SubtitleCue } from "../types";
import { formatTimecode } from "../utils/time";

interface Props {
  cues: SubtitleCue[];
  currentTimestamp?: number;
  onChange: (next: SubtitleCue[]) => void;
  onCuePlay: (t: number) => void;
  onRetranslate: (indices?: number[]) => void;
  onExportSrt: (useTranslated: boolean) => void;
  onImportSrt?: () => void;
  busy?: boolean;
}

export const SubtitleReviewTable: React.FC<Props> = ({
  cues,
  currentTimestamp = -1,
  onChange,
  onCuePlay,
  onRetranslate,
  onExportSrt,
  onImportSrt,
  busy = false,
}) => {
  const [query, setQuery] = useState("");

  const filteredCues = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return cues;
    return cues.filter(
      (c) =>
        c.original_text.toLowerCase().includes(q) ||
        c.translated_text.toLowerCase().includes(q) ||
        String(c.index) === q
    );
  }, [cues, query]);

  const translatedCount = useMemo(
    () => cues.filter((c) => c.translated_text.trim().length > 0).length,
    [cues]
  );

  const updateCue = (index: number, patch: Partial<SubtitleCue>) => {
    onChange(cues.map((c) => (c.index === index ? { ...c, ...patch } : c)));
  };

  const removeCue = (index: number) => {
    onChange(
      cues
        .filter((c) => c.index !== index)
        .map((c, i) => ({ ...c, index: i + 1 }))
    );
  };

  return (
    <div className="studio-card flex flex-col rounded-2xl overflow-hidden xl:h-[calc(100vh-146px)] max-h-[820px]">
      {/* Compact Sticky Header */}
      <div className="shrink-0 space-y-2.5 border-b border-white/[0.08] bg-[#0B1120]/90 px-3.5 py-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="text-xs font-semibold text-white">Subtitles</span>
            <span className="rounded-md border border-white/10 bg-white/[0.05] px-2 py-0.5 font-mono text-[11px] text-[#CBD5E1]">
              {cues.length}
            </span>
            {cues.length > 0 && (
              <span className="rounded-md border border-emerald-500/30 bg-emerald-500/12 px-2 py-0.5 font-mono text-[11px] text-emerald-300">
                {translatedCount}/{cues.length}
              </span>
            )}
          </div>

          <div className="flex items-center gap-1.5">
            <button
              type="button"
              disabled={busy || cues.length === 0}
              onClick={() => onRetranslate(undefined)}
              title="Re-translate all cues"
              className="cursor-pointer inline-flex items-center gap-1 rounded-lg border border-[#2563EB]/60 bg-[#2563EB]/20 px-2 py-1 text-[11px] font-semibold text-blue-200 hover:bg-[#2563EB]/35 disabled:opacity-40 transition-colors"
            >
              <ArrowsClockwise size={13} aria-hidden="true" />
              Re-translate
            </button>
            {onImportSrt && (
              <button
                type="button"
                disabled={busy}
                onClick={onImportSrt}
                title="Import an .srt or .ass file into this review session"
                className="cursor-pointer inline-flex items-center gap-1 rounded-lg border border-[#EC4899]/50 bg-[#EC4899]/16 px-2 py-1 text-[11px] font-semibold text-pink-100 hover:bg-[#EC4899]/28 disabled:opacity-40 transition-colors"
              >
                <UploadSimple size={13} aria-hidden="true" />
                Import
              </button>
            )}
            <button
              type="button"
              disabled={cues.length === 0}
              onClick={() => onExportSrt(false)}
              title="Export original SRT"
              className="cursor-pointer inline-flex items-center gap-1 rounded-lg border border-white/12 bg-white/[0.05] px-2 py-1 text-[11px] font-medium text-white hover:bg-white/[0.1] disabled:opacity-40 transition-colors"
            >
              <DownloadSimple size={13} aria-hidden="true" />
              Orig
            </button>
            <button
              type="button"
              disabled={cues.length === 0}
              onClick={() => onExportSrt(true)}
              title="Export translated SRT"
              className="cursor-pointer inline-flex items-center gap-1 rounded-lg border border-emerald-500/50 bg-emerald-500/18 px-2 py-1 text-[11px] font-semibold text-emerald-200 hover:bg-emerald-500/30 disabled:opacity-40 transition-colors"
            >
              <DownloadSimple size={13} aria-hidden="true" />
              Trans
            </button>
          </div>
        </div>

        {cues.length > 0 && (
          <label className="relative flex items-center">
            <MagnifyingGlass
              size={13}
              className="pointer-events-none absolute left-2.5 text-[#64748B]"
              aria-hidden="true"
            />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search original or translated line... (click any card to play)"
              aria-label="Filter subtitle cues"
              className="studio-inset w-full rounded-lg py-1.5 pl-7 pr-2.5 text-xs text-white placeholder:text-[#64748B]"
            />
          </label>
        )}
      </div>

      {/* Scrollable Click-to-Play Cue Cards */}
      {cues.length === 0 ? (
        <div className="flex flex-1 items-center justify-center p-8 text-center text-xs text-[#94A3B8]">
          No extracted subtitles yet. Switch to Setup &amp; Extract to run OCR and translation.
        </div>
      ) : (
        <div className="flex-1 overflow-y-auto p-2.5 space-y-2">
          {filteredCues.map((cue) => {
            const isActive =
              currentTimestamp >= cue.start_sec && currentTimestamp <= cue.end_sec;

            return (
              <div
                key={cue.index}
                onClick={() => onCuePlay(cue.start_sec + 0.02)}
                className={`cursor-pointer group rounded-xl border p-2.5 space-y-2 transition-colors duration-150 ${
                  isActive
                    ? "border-[#EC4899]/80 bg-[#EC4899]/12 shadow-[0_0_16px_rgba(236,72,153,0.16)]"
                    : "border-white/[0.07] bg-[#0B1120]/70 hover:border-white/20 hover:bg-[#111A2E]"
                }`}
              >
                {/* Card top strip: index + playable timecode + quick actions */}
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="font-mono text-[11px] font-semibold text-[#64748B]">
                      #{cue.index}
                    </span>
                    <span
                      className={`inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 font-mono text-[11px] ${
                        isActive
                          ? "bg-[#EC4899]/25 text-pink-200"
                          : "bg-white/[0.05] text-blue-300 group-hover:bg-[#2563EB]/25"
                      }`}
                    >
                      <Play size={10} weight="fill" aria-hidden="true" />
                      {formatTimecode(cue.start_sec)} → {formatTimecode(cue.end_sec)}
                    </span>
                  </div>

                  <div
                    className="flex items-center gap-1"
                    onClick={(e) => e.stopPropagation()}
                  >
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => onRetranslate([cue.index])}
                      title="Re-translate this line"
                      aria-label={`Re-translate cue ${cue.index}`}
                      className="cursor-pointer rounded-md p-1 text-[#94A3B8] hover:bg-[#2563EB]/25 hover:text-blue-200 disabled:opacity-40 transition-colors"
                    >
                      <ArrowsClockwise size={13} />
                    </button>
                    <button
                      type="button"
                      onClick={() => removeCue(cue.index)}
                      title="Delete cue"
                      aria-label={`Delete cue ${cue.index}`}
                      className="cursor-pointer rounded-md p-1 text-[#94A3B8] hover:bg-rose-500/20 hover:text-rose-300 transition-colors"
                    >
                      <Trash size={13} />
                    </button>
                  </div>
                </div>

                {/* Original & Translated stacked cleanly */}
                <div className="space-y-1.5">
                  <textarea
                    rows={2}
                    value={cue.original_text}
                    onChange={(e) => updateCue(cue.index, { original_text: e.target.value })}
                    onClick={(e) => {
                      e.stopPropagation();
                      onCuePlay(cue.start_sec + 0.02);
                    }}
                    aria-label={`Original subtitle ${cue.index}`}
                    placeholder="Original..."
                    className="studio-inset w-full rounded-lg px-2.5 py-1.5 text-xs leading-relaxed text-[#CBD5E1] resize-none focus:text-white"
                  />
                  <textarea
                    rows={2}
                    value={cue.translated_text}
                    onChange={(e) => updateCue(cue.index, { translated_text: e.target.value })}
                    onClick={(e) => {
                      e.stopPropagation();
                      onCuePlay(cue.start_sec + 0.02);
                    }}
                    aria-label={`Translated subtitle ${cue.index}`}
                    placeholder="Translation..."
                    className="w-full rounded-lg border border-emerald-500/20 bg-[#08131A]/80 px-2.5 py-1.5 text-xs leading-relaxed text-emerald-100 resize-none focus:border-emerald-400/60"
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
