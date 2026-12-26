import React from "react";
import { DropHalfBottom, Prohibit, Rectangle, Textbox } from "@phosphor-icons/react";
import type { CoverUpConfig, CoverUpMode } from "../types";

interface Props {
  config: CoverUpConfig;
  onChange: (next: CoverUpConfig) => void;
}

const MODES: {
  value: CoverUpMode;
  label: string;
  desc: string;
  Icon: React.ComponentType<{ size?: number; className?: string }>;
}[] = [
  { value: "solid_bar", label: "Solid / Tinted Bar", desc: "Covers old subtitle strip cleanly", Icon: Rectangle },
  { value: "blur", label: "Gaussian Blur", desc: "Blurs only inside the ROI box", Icon: DropHalfBottom },
  { value: "opaque_box", label: "Opaque ASS Box", desc: "Visible only during active cues", Icon: Textbox },
  { value: "none", label: "No Mask", desc: "Draw new subtitles directly", Icon: Prohibit },
];

export const CoverUpControls: React.FC<Props> = ({ config, onChange }) => {
  return (
    <div className="studio-card rounded-2xl p-4 space-y-3">
      <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.08em] text-[#94A3B8]">
        <Rectangle size={15} weight="duotone" className="text-[#EC4899]" aria-hidden="true" />
        <span>Old Subtitle Cover-Up Mask</span>
      </div>

      <div className="grid grid-cols-2 gap-2">
        {MODES.map(({ value, label, desc, Icon }) => {
          const active = config.mode === value;
          return (
            <button
              key={value}
              type="button"
              aria-pressed={active}
              onClick={() => onChange({ ...config, mode: value })}
              className={`cursor-pointer rounded-xl border px-2.5 py-2 text-left transition-colors duration-150 ${
                active
                  ? "border-[#EC4899]/80 bg-[#EC4899]/16 text-white shadow-[0_0_12px_rgba(236,72,153,0.18)]"
                  : "border-white/[0.08] bg-[#090D16]/75 text-[#94A3B8] hover:border-white/20 hover:text-white"
              }`}
            >
              <div className="flex items-center gap-1.5 text-xs font-semibold">
                <Icon size={14} className={active ? "text-[#EC4899]" : "text-[#64748B]"} />
                <span>{label}</span>
              </div>
              <div className="mt-0.5 text-[11px] text-[#94A3B8]">{desc}</div>
            </button>
          );
        })}
      </div>

      {(config.mode === "solid_bar" || config.mode === "opaque_box") && (
        <div className="grid grid-cols-2 gap-2.5 pt-1">
          <label className="flex flex-col gap-1 text-xs">
            <span className="text-[#94A3B8]">Mask Color</span>
            <div className="studio-inset flex items-center gap-2 rounded-lg px-2 py-1">
              <input
                type="color"
                value={config.color}
                onChange={(e) => onChange({ ...config, color: e.target.value })}
                className="h-5 w-7 cursor-pointer border-0 bg-transparent p-0"
              />
              <span className="font-mono text-[11px] text-[#CBD5E1]">{config.color}</span>
            </div>
          </label>
          <label className="flex flex-col gap-1 text-xs">
            <span className="flex justify-between text-[#94A3B8]">
              <span>Opacity</span>
              <span className="font-mono text-white">{Math.round(config.opacity * 100)}%</span>
            </span>
            <input
              type="range"
              min={0.2}
              max={1}
              step={0.05}
              value={config.opacity}
              onChange={(e) => onChange({ ...config, opacity: Number(e.target.value) })}
              className="cursor-pointer"
            />
          </label>
        </div>
      )}

      {config.mode === "blur" && (
        <label className="flex flex-col gap-1 text-xs pt-1">
          <span className="flex justify-between text-[#94A3B8]">
            <span>Blur Radius</span>
            <span className="font-mono text-white">{config.blur_radius}px</span>
          </span>
          <input
            type="range"
            min={4}
            max={36}
            step={1}
            value={config.blur_radius}
            onChange={(e) => onChange({ ...config, blur_radius: Number(e.target.value) })}
            className="cursor-pointer"
          />
        </label>
      )}
    </div>
  );
};
