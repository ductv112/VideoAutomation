"""Integration smoke tests — dry-run + full mock-mode end-to-end pipeline.

D-74, D-75, D-76: One integration test (`--dry-run --quick`) prints the
PLANNED CALLS summary without invoking real APIs. A second mock-mode test
runs the full pipeline (script → plan → tts → render → metadata) using
canned LLM fixtures and the silent WAV TTS fixture, producing a real
video.mp4 that passes `assert_render_quality`.

The mock-mode end-to-end test takes ~10-30 seconds because:
- faster-whisper downloads `tiny.en` model on first run (~75 MB cached after)
- FFmpeg encodes a ~25-second video (5 × 5-sec silent WAV concatenated)

Both are acceptable for CI per RESEARCH.md §4.5 / 6 wave 17.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.pipeline import run_pipeline


# ---------- Dry-run summary ----------


def test_dry_run_quick_produces_planned_call_summary(mock_settings, capsys):
    """`--dry-run --quick` prints PLANNED CALLS for all five stages and exits 0."""
    rc = run_pipeline(
        topic="test topic",
        quick=True,
        dry_run=True,
        resume=False,
        force=None,
        from_stage=None,
        seed=42,
        ignore_quota=True,
        settings=mock_settings,
    )
    assert rc == 0, f"Dry-run returned {rc}"
    captured = capsys.readouterr()
    out = captured.out
    assert "PLANNED CALLS" in out
    assert "gemini-2.5-pro" in out
    assert "gemini-2.5-flash" in out
    assert "neural2" in out.lower() or "tts" in out.lower()
    assert "QUOTA ESTIMATE" in out

    # No artifacts written
    slug_dirs = [p for p in mock_settings.output_dir.iterdir() if p.is_dir()]
    assert not any((d / "video.mp4").exists() for d in slug_dirs), (
        "dry-run must not write video.mp4"
    )


# ---------- Full mock-mode end-to-end ----------


@pytest.mark.slow
def test_full_pipeline_mock_mode_produces_video_mp4(mock_settings, capsys):
    """Full pipeline in mock_mode produces every Phase-1 artifact.

    Uses canned LLM fixtures for script/plan/metadata and the silent 5s WAV
    fixture for TTS. faster-whisper transcribes silence → no words →
    uniform-timestamp fallback for the SRT (mock-friendly path documented in
    src/stages/tts.py::_align_scene).
    """
    rc = run_pipeline(
        topic="abandoned mining station on Europa",
        quick=True,
        dry_run=False,
        resume=False,
        force=None,
        from_stage=None,
        seed=42,
        ignore_quota=True,
        settings=mock_settings,
    )
    assert rc == 0, f"Full mock-mode pipeline returned {rc}"

    slug_dirs = sorted(
        [p for p in mock_settings.output_dir.iterdir() if p.is_dir()]
    )
    assert len(slug_dirs) == 1, f"expected one slug dir, got {slug_dirs}"
    d = slug_dirs[0]

    # All Phase-1 artifacts present
    assert (d / "script.txt").exists()
    assert (d / "plan.json").exists()
    assert (d / "tts" / "scene_000.wav").exists()
    assert (d / "tts" / "scene_004.wav").exists()  # 5 scenes total (--quick)
    assert (d / "subtitles.srt").exists()
    assert (d / "video.mp4").exists()
    assert (d / "metadata.json").exists()
    assert (d / "_run_state.json").exists()

    # ffprobe gate must pass on the produced mp4
    from src.infra.ffmpeg_wrapper import assert_render_quality

    assert_render_quality(d / "video.mp4")  # must not raise

    # Metadata sanity
    meta = json.loads((d / "metadata.json").read_text(encoding="utf-8"))
    assert meta["requires_altered_content_disclosure"] is True
    assert meta["made_for_kids"] is False
    assert meta["title"]
