import React from "react";
import { TextAa } from "@phosphor-icons/react";
import type { LanguageCode, SubtitleStyle } from "../types";

interface Props {
  style: SubtitleStyle;
  onChange: (next: SubtitleStyle) => void;
  fonts: string[];
  previewLanguage?: LanguageCode;
}

const SAMPLE_LINES: Record<LanguageCode, string> = {
  en: "SubForge Studio — Crisp Hardsub Preview",
  zh: "字幕渲染效果预览 · 清晰锐利",
  ja: "字幕スタイルプレビュー・くっきり表示",
  my: "မင်္ဂလာပါ — မြန်မာယူနီကုဒ် စာတန်းထိုး စမ်းသပ်ချက်",
};

const COLOR_SWATCHES = [
  { hex: "#FFFFFF", label: "Pure White" },
  { hex: "#FACC15", label: "Cinema Yellow" },
  { hex: "#38BDF8", label: "Sky Cyan" },
  { hex: "#34D399", label: "Studio Mint" },
];

export const StyleEditorPanel: React.FC<Props> = ({
  style,
  onChange,
  fonts,
  previewLanguage = "en",
}) => {
  const update = <K extends keyof SubtitleStyle>(key: K, val: SubtitleStyle[K]) => {
    onChange({ ...style, [key]: val });
  };

  return (
    <div className="studio-card rounded-2xl p-4 space-y-3.5">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.08em] text-[#94A3B8]">
          <TextAa size={15} weight="duotone" className="text-[#EC4899]" aria-hidden="true" />
          <span>Subtitle Typography</span>
        </div>
        <span className="font-mono text-[10px] text-[#64748B]">{style.font_size}px</span>
      </div>

      {/* Live Typography Swatch Preview */}
      <div className="relative flex min-h-[58px] items-center justify-center rounded-xl border border-white/[0.08] bg-gradient-to-b from-[#0C1322] to-[#05080F] px-3 py-2.5 text-center overflow-hidden">
        <span
          className="leading-snug px-2 py-0.5 rounded"
          style={{
            fontFamily: `"${style.font_name}", "Noto Sans Myanmar", "Noto Sans SC", "Noto Sans JP", sans-serif`,
            fontSize: `${Math.max(13, Math.min(24, Math.round(style.font_size * 0.42)))}px`,
            color: style.primary_color,
            fontWeight: style.bold ? 700 : 500,
            fontStyle: style.italic ? "italic" : "normal",
            backgroundColor: style.box_enabled ? `${style.box_color}cc` : "transparent",
            textShadow: `0 0 ${Math.max(2, style.outline_width)}px ${style.outline_color}, 0 1px 3px #000`,
          }}
        >
          {SAMPLE_LINES[previewLanguage]}
        </span>
      </div>

      <div className="grid grid-cols-2 gap-2.5">
        <label className="col-span-2 flex flex-col gap-1 text-xs">
          <span className="text-[#94A3B8]">Font Family</span>
          <select
            value={style.font_name}
            onChange={(e) => update("font_name", e.target.value)}
            className="studio-inset rounded-lg px-2.5 py-1.5 text-xs text-white"
          >
            {fonts.map((f) => (
              <option key={f} value={f} className="bg-[#0F172A]">
                {f}
              </option>
            ))}
          </select>
        </label>

        <label className="flex flex-col gap-1 text-xs">
          <span className="flex justify-between text-[#94A3B8]">
            <span>Size</span>
            <span className="font-mono text-white">{style.font_size}px</span>
          </span>
          <input
            type="range"
            min={18}
            max={96}
            value={style.font_size}
            onChange={(e) => update("font_size", Number(e.target.value))}
            className="cursor-pointer"
          />
        </label>

        <label className="flex flex-col gap-1 text-xs">
          <span className="flex justify-between text-[#94A3B8]">
            <span>Margin V</span>
            <span className="font-mono text-white">{style.margin_v}px</span>
          </span>
          <input
            type="range"
            min={0}
            max={240}
            value={style.margin_v}
            onChange={(e) => update("margin_v", Number(e.target.value))}
            className="cursor-pointer"
          />
        </label>

        {/* Quick Color Swatches + Picker */}
        <div className="col-span-2 flex flex-col gap-1.5 text-xs">
          <div className="flex items-center justify-between text-[#94A3B8]">
            <span>Text &amp; Outline Color</span>
            <div className="flex items-center gap-1.5">
              {COLOR_SWATCHES.map((s) => (
                <button
                  key={s.hex}
                  type="button"
                  onClick={() => update("primary_color", s.hex)}
                  aria-label={`Set text color to ${s.label}`}
                  title={s.label}
                  className={`cursor-pointer h-4 w-4 rounded-full border transition-colors ${
                    style.primary_color.toUpperCase() === s.hex
                      ? "border-[#EC4899] ring-2 ring-[#EC4899]/50"
                      : "border-white/25"
                  }`}
                  style={{ backgroundColor: s.hex }}
                />
              ))}
            </div>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <label className="studio-inset flex items-center gap-2 rounded-lg px-2 py-1 cursor-pointer">
              <input
                type="color"
                value={style.primary_color}
                onChange={(e) => update("primary_color", e.target.value)}
                aria-label="Custom text color"
                className="h-5 w-6 cursor-pointer border-0 bg-transparent p-0"
              />
              <span className="font-mono text-[11px] text-[#CBD5E1]">{style.primary_color}</span>
            </label>
            <label className="studio-inset flex items-center gap-2 rounded-lg px-2 py-1 cursor-pointer">
              <input
                type="color"
                value={style.outline_color}
                onChange={(e) => update("outline_color", e.target.value)}
                aria-label="Custom outline color"
                className="h-5 w-6 cursor-pointer border-0 bg-transparent p-0"
              />
              <span className="font-mono text-[11px] text-[#CBD5E1]">{style.outline_color}</span>
            </label>
          </div>
        </div>

        <label className="flex flex-col gap-1 text-xs">
          <span className="flex justify-between text-[#94A3B8]">
            <span>Outline</span>
            <span className="font-mono text-white">{style.outline_width.toFixed(1)}</span>
          </span>
          <input
            type="range"
            min={0}
            max={8}
            step={0.5}
            value={style.outline_width}
            onChange={(e) => update("outline_width", Number(e.target.value))}
            className="cursor-pointer"
          />
        </label>

        <label className="flex flex-col gap-1 text-xs">
          <span className="text-[#94A3B8]">Alignment</span>
          <select
            value={style.alignment}
            onChange={(e) => update("alignment", Number(e.target.value))}
            className="studio-inset rounded-lg px-2 py-1.5 text-xs text-white"
          >
            <option value={2} className="bg-[#0F172A]">Bottom Center</option>
            <option value={8} className="bg-[#0F172A]">Top Center</option>
            <option value={5} className="bg-[#0F172A]">Middle Center</option>
          </select>
        </label>
      </div>

      <div className="flex flex-wrap items-center gap-2 pt-1 text-xs">
        {(
          [
            { key: "bold", label: "Bold" },
            { key: "italic", label: "Italic" },
            { key: "box_enabled", label: "Opaque Box" },
          ] as const
        ).map((toggle) => {
          const active = style[toggle.key];
          return (
            <button
              key={toggle.key}
              type="button"
              aria-pressed={active}
              onClick={() => update(toggle.key, !active)}
              className={`cursor-pointer rounded-lg border px-2.5 py-1 text-xs font-medium transition-colors duration-150 ${
                active
                  ? "border-[#EC4899]/70 bg-[#EC4899]/18 text-white"
                  : "border-white/10 bg-white/[0.03] text-[#94A3B8] hover:text-white"
              }`}
            >
              {toggle.label}
            </button>
          );
        })}
      </div>
    </div>
  );
};
