import { describe, expect, it } from "vitest";
import { formatBytes, formatTimecode, suggestOutputPath } from "./time";

describe("time & path utilities", () => {
  it("formats timecodes cleanly", () => {
    expect(formatTimecode(0)).toBe("00:00.000");
    expect(formatTimecode(65.25)).toBe("01:05.250");
    expect(formatTimecode(3661.5)).toBe("01:01:01.500");
  });

  it("formats file sizes cleanly", () => {
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(1024 * 1024 * 12.5)).toBe("12.5 MB");
  });

  it("derives output MP4 paths cleanly", () => {
    expect(suggestOutputPath("C:\\Videos\\clip.mkv", "hardsub")).toBe("C:\\Videos\\clip_hardsub.mp4");
    expect(suggestOutputPath("clip.mp4", "translated_my")).toBe("clip_translated_my.mp4");
  });
});
