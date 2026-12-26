import React from "react";
import { CheckCircle, FolderOpen, StopCircle, WarningCircle } from "@phosphor-icons/react";
import type { JobSnapshot } from "../types";
import { revealInExplorer } from "../utils/tauri";

interface Props {
  job: JobSnapshot | null;
  onCancel?: () => void;
}

export const JobProgressBar: React.FC<Props> = ({ job, onCancel }) => {
  if (!job) return null;

  const isRunning = job.status === "queued" || job.status === "running";
  const outputPath =
    (job.result?.output_path as string | undefined) ||
    ((job.result?.encode_result as Record<string, unknown> | undefined)?.output_path as
      | string
      | undefined);

  return (
    <div
      role="status"
      aria-live="polite"
      className="studio-card rounded-2xl p-4 space-y-2.5 animate-panel-in"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-xs font-semibold">
          {job.status === "completed" ? (
            <CheckCircle size={18} weight="fill" className="text-emerald-400" aria-hidden="true" />
          ) : job.status === "failed" ? (
            <WarningCircle size={18} weight="fill" className="text-rose-400" aria-hidden="true" />
          ) : (
            <span className="h-2.5 w-2.5 rounded-full bg-[#EC4899] shadow-[0_0_10px_#EC4899] animate-pulse" />
          )}
          <span className="text-white">{job.stage || job.kind}</span>
          {job.fps ? (
            <span className="rounded-md border border-emerald-500/30 bg-emerald-500/12 px-1.5 py-0.5 font-mono text-[11px] text-emerald-300">
              {job.fps.toFixed(1)} fps
            </span>
          ) : null}
          {job.eta_sec != null && isRunning ? (
            <span className="font-mono text-[11px] text-[#94A3B8]">
              ETA ~{Math.ceil(job.eta_sec)}s
            </span>
          ) : null}
        </div>

        <div className="flex items-center gap-2">
          <span className="font-mono text-xs font-semibold text-white tabular-nums">
            {Math.round(job.progress)}%
          </span>
          {isRunning && onCancel && (
            <button
              type="button"
              onClick={onCancel}
              className="cursor-pointer inline-flex items-center gap-1 rounded-lg border border-rose-500/50 bg-rose-500/15 px-2.5 py-1 text-xs font-semibold text-rose-200 hover:bg-rose-500/30 transition-colors"
            >
              <StopCircle size={14} weight="fill" aria-hidden="true" />
              Cancel
            </button>
          )}
          {job.status === "completed" && outputPath && (
            <button
              type="button"
              onClick={() => revealInExplorer(outputPath)}
              className="cursor-pointer inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1 text-xs font-semibold text-white hover:bg-emerald-500 transition-colors"
            >
              <FolderOpen size={14} weight="fill" aria-hidden="true" />
              Open Folder
            </button>
          )}
        </div>
      </div>

      <div className="h-2 w-full overflow-hidden rounded-full bg-[#090D16] border border-white/[0.06]">
        <div
          className={`h-full transition-all duration-200 ${
            job.status === "failed"
              ? "bg-rose-500"
              : job.status === "completed"
              ? "bg-emerald-500"
              : "bg-gradient-to-r from-[#2563EB] to-[#EC4899]"
          }`}
          style={{ width: `${Math.max(2, Math.min(100, job.progress))}%` }}
        />
      </div>

      {job.message && <p className="text-xs text-[#94A3B8] truncate">{job.message}</p>}
      {outputPath && job.status === "completed" && (
        <p className="font-mono text-[11px] text-emerald-300 truncate">Saved: {outputPath}</p>
      )}
      {job.error && (
        <p className="text-xs text-rose-200 bg-rose-950/45 border border-rose-500/40 rounded-lg p-2.5 whitespace-pre-wrap">
          {job.error}
        </p>
      )}
    </div>
  );
};
