"""FFmpeg/FFprobe wrapper for video probing, frame preview, hardware detection, and encoding."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from app.config import get_ffmpeg_path, get_ffprobe_path, get_fonts_dir
from app.models.schemas import (
    CoverUpConfig,
    EncoderPreference,
    LanguageCode,
    MediaProbeResponse,
    QualityPreset,
    SubtitleCue,
    SubtitleStyle,
)
from app.services.job_manager import JobCancelledError, JobContext
from app.services.subtitle_service import generate_ass_content, write_ass_file

_CACHED_ENCODERS: list[str] | None = None


def escape_ffmpeg_filter_path(path: Path) -> str:
    """Escape a filesystem path for use inside an FFmpeg filter argument on Windows/POSIX."""
    posix = path.resolve().as_posix()
    # Inside single-quoted filter values: escape backslash, colon (Windows drive letter), and quote
    return posix.replace("\\", "/").replace(":", r"\:").replace("'", r"\'")


def hex_to_ffmpeg_color(hex_color: str, opacity: float) -> str:
    clean = hex_color.strip().lstrip("#")
    if len(clean) == 3:
        clean = "".join(c * 2 for c in clean)
    if len(clean) != 6:
        clean = "000000"
    op = max(0.0, min(1.0, opacity))
    return f"0x{clean.upper()}@{op:.2f}"


def detect_available_encoders(force_refresh: bool = False) -> list[str]:
    """Detect supported H.264 hardware/software encoders in priority order."""
    global _CACHED_ENCODERS
    if _CACHED_ENCODERS is not None and not force_refresh:
        return list(_CACHED_ENCODERS)

    ffmpeg = get_ffmpeg_path()
    candidates = ["h264_nvenc", "h264_qsv", "h264_amf", "libx264"]
    found: list[str] = []
    try:
        res = subprocess.run(
            [ffmpeg, "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        stdout = res.stdout or ""
        for enc in candidates:
            if enc in stdout:
                found.append(enc)
    except Exception:
        found = ["libx264"]

    if "libx264" not in found:
        found.append("libx264")
    _CACHED_ENCODERS = found
    return list(found)


def choose_encoder(preference: EncoderPreference) -> str:
    available = detect_available_encoders()
    if preference != "auto" and preference in available:
        return preference
    for enc in ("h264_nvenc", "h264_qsv", "h264_amf", "libx264"):
        if enc in available:
            return enc
    return "libx264"


def _encoder_quality_args(
    encoder: str,
    quality: QualityPreset,
    source_bitrate_bps: int | None = None,
) -> list[str]:
    # Compute source-aware target/ceiling bitrates (clamped to sensible video bounds)
    target_kbps: int | None = None
    maxrate_kbps: int | None = None
    bufsize_kbps: int | None = None
    if source_bitrate_bps and source_bitrate_bps > 0:
        src_kbps = max(400, min(40_000, source_bitrate_bps // 1000))
        if quality == "match_source":
            target_kbps = max(450, int(src_kbps * 1.02))
            maxrate_kbps = max(600, int(src_kbps * 1.25))
            bufsize_kbps = max(1200, int(src_kbps * 2.0))
        elif quality == "balanced":
            maxrate_kbps = max(1000, int(src_kbps * 1.40))
            bufsize_kbps = max(2000, int(src_kbps * 2.5))

    if encoder == "h264_nvenc":
        if quality == "match_source" and target_kbps and maxrate_kbps and bufsize_kbps:
            return [
                "-c:v", "h264_nvenc",
                "-preset", "p4",
                "-rc", "vbr",
                "-cq", "25",
                "-spatial-aq", "1",
                "-b:v", f"{target_kbps}k",
                "-maxrate", f"{maxrate_kbps}k",
                "-bufsize", f"{bufsize_kbps}k",
            ]
        preset_map = {"match_source": "p4", "fast": "p2", "balanced": "p4", "high": "p6"}
        cq_map = {"match_source": "25", "fast": "28", "balanced": "25", "high": "21"}
        args = [
            "-c:v", "h264_nvenc",
            "-preset", preset_map[quality],
            "-rc", "vbr",
            "-cq", cq_map[quality],
            "-spatial-aq", "1",
            "-b:v", "0",
        ]
        if maxrate_kbps and bufsize_kbps:
            args += ["-maxrate", f"{maxrate_kbps}k", "-bufsize", f"{bufsize_kbps}k"]
        return args

    if encoder == "h264_qsv":
        q_map = {"match_source": "24", "fast": "27", "balanced": "24", "high": "20"}
        args = ["-c:v", "h264_qsv", "-global_quality", q_map[quality]]
        if maxrate_kbps and bufsize_kbps:
            args += ["-maxrate", f"{maxrate_kbps}k", "-bufsize", f"{bufsize_kbps}k"]
        return args

    if encoder == "h264_amf":
        q_map = {"match_source": "balanced", "fast": "speed", "balanced": "balanced", "high": "quality"}
        args = ["-c:v", "h264_amf", "-quality", q_map[quality]]
        if quality == "match_source" and target_kbps and maxrate_kbps and bufsize_kbps:
            args += ["-b:v", f"{target_kbps}k", "-maxrate", f"{maxrate_kbps}k", "-bufsize", f"{bufsize_kbps}k"]
        return args

    # libx264 CPU fallback
    preset_map = {"match_source": "medium", "fast": "veryfast", "balanced": "medium", "high": "slow"}
    crf_map = {"match_source": "22", "fast": "24", "balanced": "21", "high": "18"}
    args = ["-c:v", "libx264", "-preset", preset_map[quality], "-crf", crf_map[quality]]
    if maxrate_kbps and bufsize_kbps:
        args += ["-maxrate", f"{maxrate_kbps}k", "-bufsize", f"{bufsize_kbps}k"]
    return args


def probe_video(video_path: str | Path) -> MediaProbeResponse:
    """Inspect video metadata via ffprobe."""
    path = Path(video_path)
    if not path.exists():
        raise FileNotFoundError(f"Video file not found: {path}")

    ffprobe = get_ffprobe_path()
    cmd = [
        ffprobe,
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=20, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {res.stderr.strip() or 'unknown error'}")

    data = json.loads(res.stdout)
    streams = data.get("streams", [])
    fmt = data.get("format", {})

    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not v_stream:
        raise RuntimeError("No video stream found in file")
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    width = int(v_stream.get("width", 1280))
    height = int(v_stream.get("height", 720))
    duration = float(fmt.get("duration") or v_stream.get("duration") or 0.0)

    fps = 30.0
    rate_str = v_stream.get("avg_frame_rate") or v_stream.get("r_frame_rate") or "30/1"
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        if float(den) > 0:
            fps = round(float(num) / float(den), 3)
    else:
        fps = float(rate_str)

    video_codec = str(v_stream.get("codec_name", "unknown"))
    audio_codec = str(a_stream.get("codec_name")) if a_stream else None
    file_size = path.stat().st_size

    # Extract video bitrate (prefer stream bit_rate, fallback to container total minus audio)
    video_bitrate_bps: int | None = None
    raw_v_br = v_stream.get("bit_rate")
    if raw_v_br and str(raw_v_br).isdigit():
        video_bitrate_bps = int(raw_v_br)
    else:
        raw_fmt_br = fmt.get("bit_rate")
        total_br = int(raw_fmt_br) if (raw_fmt_br and str(raw_fmt_br).isdigit()) else (
            int((file_size * 8) / duration) if duration > 0 else 0
        )
        raw_a_br = a_stream.get("bit_rate") if a_stream else None
        audio_br = int(raw_a_br) if (raw_a_br and str(raw_a_br).isdigit()) else (128_000 if a_stream else 0)
        if total_br > 0:
            video_bitrate_bps = max(300_000, total_br - audio_br)

    ext = path.suffix.lower()
    native_playable = ext in (".mp4", ".m4v", ".webm", ".mov") and video_codec in (
        "h264",
        "vp8",
        "vp9",
        "av1",
        "hevc",
    )

    return MediaProbeResponse(
        video_path=str(path),
        filename=path.name,
        width=width,
        height=height,
        duration_sec=duration,
        fps=fps,
        video_codec=video_codec,
        audio_codec=audio_codec,
        video_bitrate_bps=video_bitrate_bps,
        file_size_bytes=file_size,
        native_playable=native_playable,
    )


def build_filter_args(
    *,
    ass_path: Path | None,
    width: int,
    height: int,
    cover_up: CoverUpConfig | None = None,
    include_audio: bool = True,
) -> list[str]:
    """Build FFmpeg -vf or -filter_complex args for cover-up + ASS subtitle burn-in."""
    fonts_esc = escape_ffmpeg_filter_path(get_fonts_dir())
    ass_filter = (
        f"ass='{escape_ffmpeg_filter_path(ass_path)}':fontsdir='{fonts_esc}'"
        if ass_path is not None
        else ""
    )

    if cover_up is None or cover_up.mode in ("none", "opaque_box"):
        if not ass_filter:
            return []
        return ["-vf", ass_filter]

    px, py, pw, ph = cover_up.roi.to_pixels(width, height)

    if cover_up.mode == "solid_bar":
        col = hex_to_ffmpeg_color(cover_up.color, cover_up.opacity)
        drawbox = f"drawbox=x={px}:y={py}:w={pw}:h={ph}:color={col}:t=fill"
        chain = f"{drawbox},{ass_filter}" if ass_filter else drawbox
        return ["-vf", chain]

    if cover_up.mode == "blur":
        # Clamp luma/chroma radius so boxblur never fails on small ROI boxes
        max_r = max(1, min(pw // 4, ph // 4))
        radius = max(1, min(cover_up.blur_radius, max_r))
        chroma_r = max(1, radius // 2)
        post = f",{ass_filter}" if ass_filter else ""
        fc = (
            f"[0:v]split=2[base][roi];"
            f"[roi]crop={pw}:{ph}:{px}:{py},boxblur={radius}:1:{chroma_r}:1[blurred];"
            f"[base][blurred]overlay={px}:{py}{post}[outv]"
        )
        args = ["-filter_complex", fc, "-map", "[outv]"]
        if include_audio:
            args += ["-map", "0:a?"]
        return args

    return ["-vf", ass_filter] if ass_filter else []


def render_preview_frame(
    *,
    video_path: str | Path,
    timestamp_sec: float,
    cues: list[SubtitleCue] | None,
    use_translated: bool,
    style: SubtitleStyle,
    cover_up: CoverUpConfig | None = None,
    target_language: LanguageCode | None = None,
) -> bytes:
    """Render a single accurate PNG preview frame via FFmpeg with cover-up + libass."""
    meta = probe_video(video_path)
    ts = max(0.0, min(timestamp_sec, max(0.0, meta.duration_sec - 0.05)))

    with tempfile.TemporaryDirectory(prefix="subforge_prev_") as tmpdir:
        ass_path: Path | None = None
        if cues:
            # Shift cue timestamps relative to -ss fast seek OR use accurate post-input -ss.
            # Using post-input -ss for short seek or shifting timestamps keeps fast seek + accurate ASS timing!
            shifted_cues = [
                c.model_copy(
                    update={
                        "start_sec": max(0.0, c.start_sec - ts),
                        "end_sec": max(0.0, c.end_sec - ts),
                    }
                )
                for c in cues
                if c.end_sec >= ts and c.start_sec <= ts + 2.0
            ]
            # Always include at least a sample cue if none active at this exact timestamp?
            # No — show accurate timestamp state so users see exact timing.
            if shifted_cues:
                ass_content = generate_ass_content(
                    shifted_cues,
                    video_width=meta.width,
                    video_height=meta.height,
                    style=style,
                    use_translated=use_translated,
                    target_language=target_language,
                    cover_up=cover_up,
                )
                ass_path = write_ass_file(ass_content, Path(tmpdir) / "preview.ass")

        filter_args = build_filter_args(
            ass_path=ass_path,
            width=meta.width,
            height=meta.height,
            cover_up=cover_up,
            include_audio=False,
        )
        cmd = [
            get_ffmpeg_path(),
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{ts:.3f}",
            "-i",
            str(video_path),
            *filter_args,
            "-an",
            "-frames:v",
            "1",
            "-f",
            "image2pipe",
            "-vcodec",
            "png",
            "-",
        ]
        res = subprocess.run(cmd, capture_output=True, timeout=30, check=False)
        if res.returncode != 0 or not res.stdout:
            raise RuntimeError(f"FFmpeg preview failed: {res.stderr.decode('utf-8', errors='replace')}")
        return res.stdout


async def encode_video_with_subtitles(
    ctx: JobContext,
    *,
    video_path: str | Path,
    cues: list[SubtitleCue],
    output_path: str | Path,
    style: SubtitleStyle,
    use_translated: bool = False,
    target_language: LanguageCode | None = None,
    cover_up: CoverUpConfig | None = None,
    encoder_pref: EncoderPreference = "auto",
    quality: QualityPreset = "match_source",
    progress_start: float = 0.0,
    progress_end: float = 100.0,
) -> dict[str, Any]:
    """Encode final video with styled subtitles (and optional Flow 2 cover-up), streaming progress."""
    ctx.check_cancelled()
    meta = await asyncio.to_thread(probe_video, video_path)
    encoder = choose_encoder(encoder_pref)
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="subforge_enc_") as tmpdir:
        ass_content = generate_ass_content(
            cues,
            video_width=meta.width,
            video_height=meta.height,
            style=style,
            use_translated=use_translated,
            target_language=target_language,
            cover_up=cover_up,
        )
        ass_path = write_ass_file(ass_content, Path(tmpdir) / "subtitles.ass")

        # Try chosen hardware encoder first; fallback cleanly to libx264 if NVENC init fails
        encoders_to_try = [encoder] if encoder == "libx264" else [encoder, "libx264"]
        last_error = ""

        for enc in encoders_to_try:
            ctx.check_cancelled()
            ctx.update(
                stage=f"Encoding ({enc})",
                progress=progress_start,
                message=f"Encoding with {enc}...",
            )
            filter_args = build_filter_args(
                ass_path=ass_path,
                width=meta.width,
                height=meta.height,
                cover_up=cover_up,
            )
            cmd = [
                get_ffmpeg_path(),
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(video_path),
                *filter_args,
                *_encoder_quality_args(enc, quality, meta.video_bitrate_bps),
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "copy",
                "-movflags",
                "+faststart",
                "-progress",
                "pipe:1",
                "-nostats",
                str(out),
            ]

            creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                creationflags=creationflags,
            )
            ctx.register_process(proc)
            start_wall = time.monotonic()
            current_fps: float | None = None

            try:
                assert proc.stdout is not None
                while True:
                    line_bytes = await proc.stdout.readline()
                    if not line_bytes:
                        break
                    ctx.check_cancelled()
                    line = line_bytes.decode("utf-8", errors="ignore").strip()
                    if line.startswith("fps="):
                        try:
                            current_fps = float(line.split("=", 1)[1])
                        except ValueError:
                            pass
                    elif line.startswith("out_time_us="):
                        try:
                            out_sec = int(line.split("=", 1)[1]) / 1_000_000.0
                            if meta.duration_sec > 0:
                                ratio = max(0.0, min(1.0, out_sec / meta.duration_sec))
                                pct = progress_start + ratio * (progress_end - progress_start)
                                elapsed = time.monotonic() - start_wall
                                eta = (elapsed / ratio - elapsed) if ratio > 0.02 else None
                                ctx.update(
                                    stage=f"Encoding ({enc})",
                                    progress=pct,
                                    fps=current_fps,
                                    eta_sec=eta,
                                    message=f"Encoded {out_sec:.1f}s / {meta.duration_sec:.1f}s",
                                )
                        except ValueError:
                            pass

                stderr_bytes = await proc.stderr.read() if proc.stderr else b""
                ret = await proc.wait()
            except JobCancelledError:
                ctx.kill_processes()
                raise
            finally:
                ctx.unregister_process(proc)

            if ret == 0 and out.exists() and out.stat().st_size > 0:
                return {
                    "output_path": str(out),
                    "encoder_used": enc,
                    "duration_sec": meta.duration_sec,
                    "file_size_bytes": out.stat().st_size,
                }

            last_error = stderr_bytes.decode("utf-8", errors="replace").strip()
            # If hardware encoder failed (e.g. driver issue), retry with libx264
            if enc != "libx264":
                ctx.update(message=f"{enc} failed, falling back to libx264...")
                continue
            raise RuntimeError(f"FFmpeg encoding failed ({enc}): {last_error}")

        raise RuntimeError(f"FFmpeg encoding failed: {last_error}")
