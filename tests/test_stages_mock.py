"""Tests for src/stages/{script,plan,metadata}.py against the LLMClient mock.

Verifies:
- script stage writes a parseable Script JSON to script.txt
- script stage maps demonetized content to StageResult.error == "CONTENT_SCAN: ..."
- plan stage writes a 5-scene Plan JSON to plan.json (--quick mode)
- metadata stage writes metadata.json with disclosure flags
- variance is deterministic per ctx.seed (same seed → same opening_style + formula)

These tests exercise the mock LLM client (`mock_mode=True`) so they do NOT
hit any real API. The fixture files in `tests/fixtures/mock_responses/`
are the canned canonical responses.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.infra.llm_client import LLMClient
from src.models import Plan, Script
from src.pipeline import StageContext
from src.stages.metadata import METADATA_STAGE
from src.stages.plan import PLAN_STAGE
from src.stages.script import SCRIPT_STAGE


def _make_ctx(slug_dir: Path, settings, *, seed: int = 42, topic: str = "test topic"):
    return StageContext(
        slug_dir=slug_dir,
        settings=settings,
        cache=None,
        seed=seed,
        quick=True,
        dry_run=False,
        topic=topic,
        llm=LLMClient(mock_mode=True),
        tts=None,
    )


# ---------- Script stage ----------


def test_script_stage_writes_script_txt(tmp_path, mock_settings):
    slug_dir = tmp_path / "slug"
    ctx = _make_ctx(slug_dir, mock_settings)
    result = SCRIPT_STAGE.run(ctx)
    assert result.success, f"Script stage failed: {result.error}"
    out = slug_dir / "script.txt"
    assert out.exists()
    script = Script.model_validate_json(out.read_text(encoding="utf-8"))
    assert len(script.acts) == 3, "Script must have 3-act structure"
    assert script.cliffhanger
    assert script.title_seed
    assert script.hook_style in {"cold_open", "teaser", "question_hook"}


def test_script_stage_rejects_demonetized(tmp_path, mock_settings, monkeypatch):
    """Inject a fixture containing a blocklisted word and assert the gate fires."""
    slug_dir = tmp_path / "slug"
    bad_fixture_dir = tmp_path / "bad_fixtures"
    bad_fixture_dir.mkdir()

    # Build a Script-shaped JSON with "blood" in a beat
    bad_script = {
        "title_seed": "europa station",
        "hook_style": "cold_open",
        "acts": [
            {
                "title": "Arrival",
                "beats": [
                    {"text": "There was blood on the wall and I knew we were not alone."}
                ],
            },
            {"title": "Descent", "beats": [{"text": "We went down."}]},
            {"title": "Voices", "beats": [{"text": "We listened."}]},
        ],
        "cliffhanger": "Then the lights began to count us aloud.",
    }
    (bad_fixture_dir / "script_writer.txt").write_text(
        json.dumps(bad_script), encoding="utf-8"
    )

    ctx = _make_ctx(slug_dir, mock_settings)
    ctx.llm = LLMClient(mock_mode=True, fixture_dir=bad_fixture_dir)
    result = SCRIPT_STAGE.run(ctx)
    assert result.success is False
    assert result.error is not None
    assert result.error.startswith("CONTENT_SCAN"), (
        f"expected CONTENT_SCAN prefix, got: {result.error!r}"
    )


# ---------- Plan stage ----------


def test_plan_stage_writes_plan_json(tmp_path, mock_settings):
    slug_dir = tmp_path / "slug"
    ctx = _make_ctx(slug_dir, mock_settings)
    # Run script first to produce script.txt (plan reads it)
    sr = SCRIPT_STAGE.run(ctx)
    assert sr.success, f"prereq script stage failed: {sr.error}"
    pr = PLAN_STAGE.run(ctx)
    assert pr.success, f"plan stage failed: {pr.error}"
    out = slug_dir / "plan.json"
    assert out.exists()
    plan = Plan.model_validate_json(out.read_text(encoding="utf-8"))
    assert len(plan.scenes) == 5, f"expected 5 scenes (--quick), got {len(plan.scenes)}"
    for s in plan.scenes:
        assert s.source_hint in {"nasa", "pexels", "imagen"}


# ---------- Metadata stage ----------


def test_metadata_stage_writes_metadata_json_with_disclosure_flags(
    tmp_path, mock_settings
):
    slug_dir = tmp_path / "slug"
    ctx = _make_ctx(slug_dir, mock_settings)
    # script must run first
    sr = SCRIPT_STAGE.run(ctx)
    assert sr.success
    mr = METADATA_STAGE.run(ctx)
    assert mr.success, f"metadata stage failed: {mr.error}"
    out = slug_dir / "metadata.json"
    assert out.exists()
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["requires_altered_content_disclosure"] is True
    assert data["made_for_kids"] is False
    assert isinstance(data["title"], str) and data["title"], "title must be non-empty"
    assert "tags" in data and "scifi" in data["tags"]
    assert "title_formula_id" in data
    # Description has 3 bullets
    assert data["description"].count("\n") >= 2


# ---------- Variance determinism ----------


def test_variance_seed_is_deterministic(tmp_path, mock_settings):
    """Same seed → same opening_style + same formula picked."""
    from src.stages.metadata import _pick_formula
    from src.stages.script import _variance_knobs

    seed = 12345
    ctx = StageContext(
        slug_dir=tmp_path,
        settings=mock_settings,
        cache=None,
        seed=seed,
        quick=False,
        dry_run=False,
        topic="x",
        llm=None,
        tts=None,
    )
    sc1, op1, _ = _variance_knobs(ctx)
    sc2, op2, _ = _variance_knobs(ctx)
    assert (sc1, op1) == (sc2, op2)

    f1 = _pick_formula(seed)
    f2 = _pick_formula(seed)
    assert f1["id"] == f2["id"]

    # Different seed → likely different choice for at least one of them
    f3 = _pick_formula(seed + 1)
    # Not strictly required to differ on every adjacent seed, so we sample more
    seen = {_pick_formula(s)["id"] for s in range(seed, seed + 50)}
    assert len(seen) >= 2, (
        "Across 50 seeds, expected at least 2 distinct title formulas; "
        f"got {seen}"
    )


# ---------- Integration: 3 stages chained with mock LLM ----------


def test_three_stages_chain_in_mock_mode(tmp_path, mock_settings):
    slug_dir = tmp_path / "slug"
    ctx = _make_ctx(slug_dir, mock_settings)
    for stage in (SCRIPT_STAGE, PLAN_STAGE, METADATA_STAGE):
        r = stage.run(ctx)
        assert r.success, f"{stage.name} failed: {r.error}"
    assert (slug_dir / "script.txt").exists()
    assert (slug_dir / "plan.json").exists()
    assert (slug_dir / "metadata.json").exists()
