"""Phase-1 minimal render stage — placeholder image + concat audio + burn subtitles.

Per CONTEXT.md D-55..D-60 + RESEARCH.md §3.1:
- Step 1: concat per-scene `.wav` files into `_narration.wav` (LINEAR16,
  48kHz, stereo) via FFmpeg concat demuxer.
- Step 2: loop `assets/placeholder.png` to narration duration; burn
  `subtitles.srt` via FFmpeg `subtitles=` filter using
  `assets/fonts/Montserrat-SemiBold.ttf`; encode with the full Phase-1
  flag set (yuv420p, CFR 30, +faststart, 48kHz stereo AAC).
- Step 3: post-render `assert_render_quality(video.mp4)` (D-60 gate).

Phase 3 will replace this with per-scene image + Ken Burns; the encode
flags here are the locked Phase-1+ standard.
"""

from __future__ import annotations

from pathlib import Path

from loguru import logger

from src.infra.ffmpeg_wrapper import (
    assert_render_quality,
    escape_subtitles_path_windows,
    run_ffmpeg,
)
from src.pipeline import Stage, StageContext, StageResult


_PLACEHOLDER_IMAGE = Path("assets/placeholder.png")
_FONTS_DIR = Path("assets/fonts")


def _inputs(ctx: StageContext) -> list[Path]:
    """Subtitles + per-scene WAVs are the inputs whose changes invalidate render."""
    tts_dir = ctx.slug_dir / "tts"
    inputs: list[Path] = [ctx.slug_dir / "subtitles.srt"]
    if tts_dir.exists():
        inputs.extend(sorted(tts_dir.glob("scene_*.wav")))
    return inputs


def _outputs(ctx: StageContext) -> list[Path]:
    return [ctx.slug_dir / "video.mp4"]


def _run(ctx: StageContext) -> StageResult:
    slug_dir = ctx.slug_dir

    # ---- Step 1: concat per-scene audio into one narration.wav ----
    wavs = sorted((slug_dir / "tts").glob("scene_*.wav"))
    if not wavs:
        return StageResult(
            success=False, outputs=[], error="RENDER: no per-scene WAVs found"
        )

    concat_list = slug_dir / "_concat_audio.txt"
    concat_list.write_text(
        "\n".join(f"file '{p.resolve().as_posix()}'" for p in wavs),
        encoding="utf-8",
    )
    narration = slug_dir / "_narration.wav"
    try:
        run_ffmpeg(
            [
                "ffmpeg",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_list),
                # Re-encode (rather than stream-copy) so that mono fixture +
                # mono real synth both promote to stereo 48k cleanly. The
                # source files are already 48k LINEAR16 so this is lossless.
                "-c:a",
                "pcm_s16le",
                "-ar",
                "48000",
                "-ac",
                "2",
                str(narration),
            ]
        )
    except Exception as e:
        logger.exception(f"Render concat failed: {e}")
        return StageResult(success=False, outputs=[], error=f"RENDER_CONCAT: {e}")

    # ---- Step 2: loop image + burn subtitles + encode video.mp4 ----
    img_path = _PLACEHOLDER_IMAGE.resolve().as_posix()
    sub_escaped = escape_subtitles_path_windows(
        (slug_dir / "subtitles.srt").resolve()
    )
    font_dir_escaped = escape_subtitles_path_windows(_FONTS_DIR.resolve())

    vf = (
        "scale=1920:1080:force_original_aspect_ratio=decrease,"
        "pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black,"
        f"subtitles='{sub_escaped}':fontsdir='{font_dir_escaped}':"
        "force_style='FontName=Montserrat SemiBold,FontSize=24,"
        "PrimaryColour=&HFFFFFF&,OutlineColour=&H000000&,"
        "Outline=2,Alignment=2,MarginV=80'"
    )

    video_out = slug_dir / "video.mp4"
    try:
        run_ffmpeg(
            [
                "ffmpeg",
                "-y",
                # Input 0: looped image at 30fps
                "-loop",
                "1",
                "-framerate",
                "30",
                "-i",
                img_path,
                # Input 1: narration audio (sets the duration via -shortest)
                "-i",
                str(narration),
                "-vf",
                vf,
                "-shortest",
                # Video encode flags (D-57, D-58, RENDER-07)
                "-c:v",
                "libx264",
                "-preset",
                "fast",
                "-crf",
                "23",
                "-pix_fmt",
                "yuv420p",
                "-color_range",
                "tv",
                "-profile:v",
                "high",
                "-level",
                "4.0",
                "-r",
                "30",
                "-fps_mode",
                "cfr",
                # Audio encode flags
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-ar",
                "48000",
                "-ac",
                "2",
                # YouTube-friendly muxing
                "-movflags",
                "+faststart",
                str(video_out),
            ]
        )
    except Exception as e:
        logger.exception(f"Render encode failed: {e}")
        return StageResult(success=False, outputs=[], error=f"RENDER_ENCODE: {e}")

    # ---- Step 3: D-60 ffprobe gate ----
    try:
        assert_render_quality(video_out)
    except AssertionError as e:
        logger.error(f"FFprobe quality gate failed: {e}")
        return StageResult(
            success=False, outputs=[], error=f"FFPROBE_GATE: {e}"
        )

    return StageResult(success=True, outputs=[video_out])


RENDER_STAGE = Stage(
    name="render",
    depends_on=["tts"],
    inputs=_inputs,
    outputs=_outputs,
    run=_run,
)
