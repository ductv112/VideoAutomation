"""FFmpeg / ffprobe subprocess wrapper per CONTEXT.md D-55..D-60.

- `probe_duration_seconds(path)` — used by TTS stage (D-49) and tests
- `assert_render_quality(video_path)` — D-60 gate (CFR 30/1, yuv420p, 48000 Hz)
- `run_ffmpeg(args)` — list-form subprocess call; shell=False (G15)
- `escape_subtitles_path_windows(p)` — G3 mitigation (libass colon escaping)

Binary discovery (Windows-friendly): try `shutil.which("ffmpeg")` first;
fall back to the WinGet Links directory, which is where Plan 01-01's winget
install lands. Same for ffprobe. This is a Rule 3 deviation — Plan 01-01
verified ffmpeg via the absolute WinGet Links path, but the dir isn't on the
git bash / Python subprocess PATH. Without this fallback, `pytest` cannot run
any ffmpeg-touching test.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Iterable

from loguru import logger

# Known Windows install location for `winget install Gyan.FFmpeg`.
_WINGET_LINKS = Path(os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links"))


def _resolve_binary(name: str) -> str:
    """Return an absolute path to ffmpeg/ffprobe, falling back to WinGet Links."""
    found = shutil.which(name)
    if found:
        return found
    candidate = _WINGET_LINKS / f"{name}.exe"
    if candidate.exists():
        return str(candidate)
    # Last resort: trust PATH at subprocess time (will FileNotFoundError on call).
    return name


def _ffmpeg() -> str:
    return _resolve_binary("ffmpeg")


def _ffprobe() -> str:
    return _resolve_binary("ffprobe")


def run_ffmpeg(args: Iterable[str | os.PathLike], *, cwd: Path | None = None) -> None:
    """Invoke ffmpeg with the given args list (G15: shell=False, list form).

    The first arg may be the literal "ffmpeg" or omitted entirely; this wrapper
    rewrites a leading "ffmpeg" to the resolved absolute path so subprocess
    can locate the binary even when it isn't on the PATH for git bash.

    On non-zero exit: stderr is logged at WARNING and the original
    `subprocess.CalledProcessError` is re-raised (D-80: never swallow).
    """
    arg_list = [str(a) for a in args]
    if arg_list and arg_list[0] in ("ffmpeg", "ffmpeg.exe"):
        arg_list[0] = _ffmpeg()
    elif arg_list and arg_list[0] in ("ffprobe", "ffprobe.exe"):
        arg_list[0] = _ffprobe()

    try:
        subprocess.run(
            arg_list,
            check=True,
            shell=False,
            capture_output=True,
            text=True,
            cwd=str(cwd) if cwd else None,
        )
    except subprocess.CalledProcessError as e:
        logger.warning(f"ffmpeg failed (rc={e.returncode}): {e.stderr}")
        raise


def probe_duration_seconds(path: Path) -> float:
    """Return audio/video container duration in seconds (D-49)."""
    out = subprocess.run(
        [
            _ffprobe(),
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "json",
            str(path),
        ],
        check=True,
        shell=False,
        capture_output=True,
        text=True,
    ).stdout
    return float(json.loads(out)["format"]["duration"])


def _ffprobe_streams(path: Path, *, select: str, entries: str) -> dict:
    """Run ffprobe selecting one stream and returning its parsed first-stream dict."""
    out = subprocess.run(
        [
            _ffprobe(),
            "-v", "error",
            "-select_streams", select,
            "-show_entries", entries,
            "-of", "json",
            str(path),
        ],
        check=True,
        shell=False,
        capture_output=True,
        text=True,
    ).stdout
    streams = json.loads(out).get("streams", [])
    if not streams:
        raise AssertionError(f"No stream matching '{select}' in {path}")
    return streams[0]


def assert_render_quality(video_path: Path) -> None:
    """D-60 gate. Raises AssertionError if any required attribute is wrong.

    Asserts:
      - video stream r_frame_rate == "30/1"
      - video stream pix_fmt == "yuv420p"
      - audio stream sample_rate == "48000"
    """
    v = _ffprobe_streams(video_path, select="v:0", entries="stream=r_frame_rate,pix_fmt")
    if v.get("r_frame_rate") != "30/1":
        raise AssertionError(
            f"Bad r_frame_rate: {v.get('r_frame_rate')} (expected 30/1) for {video_path}"
        )
    if v.get("pix_fmt") != "yuv420p":
        raise AssertionError(
            f"Bad pix_fmt: {v.get('pix_fmt')} (expected yuv420p) for {video_path}"
        )

    a = _ffprobe_streams(video_path, select="a:0", entries="stream=sample_rate")
    if a.get("sample_rate") != "48000":
        raise AssertionError(
            f"Bad sample_rate: {a.get('sample_rate')} (expected 48000) for {video_path}"
        )


def escape_subtitles_path_windows(p: Path) -> str:
    """G3 mitigation — escape colons + use forward slashes in libass paths.

    Example: Path("D:/x/y.srt") → "D\\:/x/y.srt"

    The `subtitles=` filter in FFmpeg parses its argument as a libass filter
    graph; on Windows, an unescaped `C:` is interpreted as a filter separator.
    """
    raw = str(p).replace("\\", "/")
    # Backslash-escape every colon (handles drive letters AND any colons in path).
    return raw.replace(":", r"\:")
