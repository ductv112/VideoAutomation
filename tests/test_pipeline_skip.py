"""Tests for src.pipeline — Stage runner skip logic + force cascade + dry-run.

Per CONTEXT.md D-12..D-15 (skip-if-exists), D-04 (exit codes), D-78..D-80.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.pipeline import (
    STAGES,
    Stage,
    StageContext,
    StageResult,
    expand_force,
    hash_inputs,
    load_run_state,
    run_pipeline,
    save_run_state,
    should_skip,
)


# -------- helpers --------


def _make_ctx(slug_dir: Path, settings) -> StageContext:
    return StageContext(
        slug_dir=slug_dir,
        settings=settings,
        cache=None,
        seed=42,
        quick=True,
        dry_run=False,
        topic="test topic",
    )


def _make_stage(name, depends_on, *, inputs_paths=None, outputs_paths=None):
    return Stage(
        name=name,
        depends_on=depends_on,
        inputs=lambda ctx, _p=inputs_paths or []: list(_p),
        outputs=lambda ctx, _p=outputs_paths or []: list(_p),
        run=lambda ctx: StageResult(success=True, outputs=list(outputs_paths or [])),
    )


# -------- should_skip behavior --------


def test_skip_when_complete_outputs_exist_hash_matches(tmp_path, mock_settings):
    out_file = tmp_path / "scripts.txt"
    out_file.write_text("hello", encoding="utf-8")
    in_file = tmp_path / "input.txt"
    in_file.write_text("seed", encoding="utf-8")

    stage = _make_stage(
        "script",
        [],
        inputs_paths=[in_file],
        outputs_paths=[out_file],
    )
    ctx = _make_ctx(tmp_path, mock_settings)
    h = hash_inputs([in_file], synthetic="test topic42")
    run_state = {
        "stages": {
            "script": {
                "status": "complete",
                "input_hash": h,
                "outputs": [str(out_file)],
            }
        }
    }
    assert should_skip(stage, ctx, run_state, force=set()) is True


def test_no_skip_when_not_complete(tmp_path, mock_settings):
    stage = _make_stage("script", [])
    ctx = _make_ctx(tmp_path, mock_settings)
    run_state = {"stages": {"script": {"status": "pending"}}}
    assert should_skip(stage, ctx, run_state, force=set()) is False


def test_no_skip_when_output_missing(tmp_path, mock_settings):
    """Record says complete but the actual output file is missing."""
    missing = tmp_path / "ghost.txt"  # never created
    stage = _make_stage("script", [], outputs_paths=[missing])
    ctx = _make_ctx(tmp_path, mock_settings)
    run_state = {
        "stages": {"script": {"status": "complete", "input_hash": "abc"}}
    }
    assert should_skip(stage, ctx, run_state, force=set()) is False


def test_no_skip_when_input_hash_changes(tmp_path, mock_settings):
    out_file = tmp_path / "out.txt"
    out_file.write_text("x", encoding="utf-8")
    in_file = tmp_path / "in.txt"
    in_file.write_text("seed", encoding="utf-8")

    stage = _make_stage("script", [], inputs_paths=[in_file], outputs_paths=[out_file])
    ctx = _make_ctx(tmp_path, mock_settings)
    run_state = {
        "stages": {
            "script": {
                "status": "complete",
                "input_hash": "stale-hash-from-old-run",
                "outputs": [str(out_file)],
            }
        }
    }
    assert should_skip(stage, ctx, run_state, force=set()) is False


def test_no_skip_when_stage_in_force_set(tmp_path, mock_settings):
    out_file = tmp_path / "out.txt"
    out_file.write_text("x", encoding="utf-8")
    stage = _make_stage("script", [], outputs_paths=[out_file])
    ctx = _make_ctx(tmp_path, mock_settings)
    run_state = {
        "stages": {
            "script": {
                "status": "complete",
                "input_hash": hash_inputs([], synthetic="test topic42"),
                "outputs": [str(out_file)],
            }
        }
    }
    assert should_skip(stage, ctx, run_state, force={"script"}) is False


# -------- expand_force behavior --------


def test_expand_force_none_returns_empty():
    assert expand_force(None) == set()


def test_expand_force_unknown_raises():
    with pytest.raises(ValueError):
        expand_force("nonexistent-stage")


def test_expand_force_with_fake_stages(monkeypatch):
    """Stage chain: script <- plan <- tts <- render; metadata depends_on=[script]."""
    fake_stages = [
        _make_stage("script", []),
        _make_stage("plan", ["script"]),
        _make_stage("tts", ["plan"]),
        _make_stage("render", ["tts"]),
        _make_stage("metadata", ["script"]),
    ]
    import src.pipeline as p

    monkeypatch.setattr(p, "STAGES", fake_stages)

    # script invalidates everything
    assert p.expand_force("script") == {"script", "plan", "tts", "render", "metadata"}

    # plan invalidates plan + tts + render but NOT metadata
    # (metadata depends on script, not on plan)
    assert p.expand_force("plan") == {"plan", "tts", "render"}

    # metadata invalidates only itself
    assert p.expand_force("metadata") == {"metadata"}

    # tts invalidates tts + render
    assert p.expand_force("tts") == {"tts", "render"}


def test_expand_force_empty_stages_only_self(monkeypatch):
    """When STAGES is empty, expand_force must reject any name with ValueError.

    Other tests that exercise `run_pipeline` may permanently populate the
    module-level STAGES list (Plan 03 wires script/plan/tts/render/metadata),
    so we explicitly empty it here to test the contract — not the residue.
    """
    import src.pipeline as p

    monkeypatch.setattr(p, "STAGES", [])

    # name not in STAGES → ValueError
    with pytest.raises(ValueError):
        p.expand_force("script")


# -------- run_state round-trip --------


def test_save_load_run_state_round_trips(tmp_path):
    slug_dir = tmp_path / "slug"
    slug_dir.mkdir()
    state = {
        "slug": "2026-04-28-test",
        "stages": {"script": {"status": "complete", "input_hash": "abc"}},
    }
    save_run_state(slug_dir, state)
    rt = load_run_state(slug_dir)
    assert rt == state


def test_save_run_state_uses_atomic_replace(tmp_path):
    """save_run_state must use os.replace / Path.replace (no partial writes)."""
    import inspect
    import src.pipeline as p

    src = inspect.getsource(p.save_run_state)
    assert "replace(" in src or "os.replace" in src, (
        "save_run_state should use os.replace or Path.replace for atomicity"
    )


def test_load_run_state_returns_empty_when_no_file(tmp_path):
    slug_dir = tmp_path / "ghost"
    slug_dir.mkdir()
    state = load_run_state(slug_dir)
    # Empty dict is fine; explicit None would also be fine — test for falsy
    assert isinstance(state, dict)


# -------- run_pipeline integration --------


def test_run_pipeline_dry_run_returns_0_no_files_written(tmp_path, mock_settings):
    """Dry run prints PLANNED CALLS, exits 0, and writes NO files."""
    rc = run_pipeline(
        topic="test topic",
        quick=True,
        dry_run=True,
        resume=False,
        force=None,
        from_stage=None,
        seed=42,
        ignore_quota=False,
        settings=mock_settings,
    )
    assert rc == 0
    # No video.mp4 anywhere under output_dir
    assert not list(mock_settings.output_dir.rglob("video.mp4"))
    # No slug dir created (dry-run shouldn't pollute output)
    children = list(mock_settings.output_dir.iterdir())
    # Output dir may be empty or contain only quota log; no slug subdirs
    slug_subdirs = [c for c in children if c.is_dir()]
    assert slug_subdirs == [], f"dry-run created slug dirs: {slug_subdirs}"


def test_run_pipeline_dry_run_prints_planned_calls(tmp_path, mock_settings, capsys):
    rc = run_pipeline(
        topic="test topic",
        quick=True,
        dry_run=True,
        resume=False,
        force=None,
        from_stage=None,
        seed=42,
        ignore_quota=False,
        settings=mock_settings,
    )
    assert rc == 0
    captured = capsys.readouterr()
    assert "PLANNED CALLS" in captured.out


def test_run_pipeline_quota_refusal_returns_3(tmp_path, mock_settings):
    """Pre-populate quota log with > 80% usage; pipeline should refuse with rc=3."""
    quota_path = mock_settings.output_dir / ".quota.jsonl"
    quota_path.parent.mkdir(parents=True, exist_ok=True)
    from datetime import datetime, timezone

    # 21 successful pro calls / 25 limit = 84% > 80%
    today_iso = datetime.now(timezone.utc).isoformat()
    with quota_path.open("w", encoding="utf-8") as f:
        for _ in range(21):
            f.write(
                json.dumps(
                    {
                        "ts": today_iso,
                        "model": "gemini-2.5-pro",
                        "stage": "script",
                        "video_slug": "",
                        "tokens_in": 0,
                        "tokens_out": 0,
                        "chars": 0,
                        "success": True,
                        "error_code": None,
                        "cached": False,
                    }
                )
                + "\n"
            )

    # Patch quota_log path resolution to point at our test file by passing it
    # via the pipeline's default. Pipeline reads from settings.output_dir/.quota.jsonl.
    rc = run_pipeline(
        topic="europa station",
        quick=True,
        dry_run=False,
        resume=False,
        force=None,
        from_stage=None,
        seed=42,
        ignore_quota=False,
        settings=mock_settings,
    )
    assert rc == 3, f"expected exit code 3 (quota refusal), got {rc}"


def test_run_pipeline_ignore_quota_bypasses_refusal(tmp_path, mock_settings):
    """--ignore-quota proceeds even when quota would refuse."""
    quota_path = mock_settings.output_dir / ".quota.jsonl"
    quota_path.parent.mkdir(parents=True, exist_ok=True)
    from datetime import datetime, timezone

    today_iso = datetime.now(timezone.utc).isoformat()
    with quota_path.open("w", encoding="utf-8") as f:
        for _ in range(50):
            f.write(
                json.dumps(
                    {
                        "ts": today_iso,
                        "model": "gemini-2.5-pro",
                        "stage": "script",
                        "video_slug": "",
                        "tokens_in": 0,
                        "tokens_out": 0,
                        "chars": 0,
                        "success": True,
                        "error_code": None,
                        "cached": False,
                    }
                )
                + "\n"
            )

    # With empty STAGES list and ignore_quota=True, pipeline should run through
    # to completion (no stages to fail) and return 0.
    rc = run_pipeline(
        topic="europa station",
        quick=True,
        dry_run=False,
        resume=False,
        force=None,
        from_stage=None,
        seed=42,
        ignore_quota=True,
        settings=mock_settings,
    )
    # Empty STAGES list → no work to do → exit 0
    assert rc == 0
