"""Stage orchestrator + skip-if-exists + force cascade + dry-run plan printer.

Per CONTEXT.md D-12..D-15 (skip rules), D-04 (exit codes), D-77..D-80
(error handling). Plan 03 will append concrete Stage instances to STAGES;
this module is intentionally infrastructure-only.

Public surface (used by Plan 03 + CLI):
    Stage, StageContext, StageResult, STAGES,
    should_skip, expand_force, hash_inputs,
    load_run_state, save_run_state,
    run_pipeline, print_dry_run_plan
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import random
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from loguru import logger


# ---------- Stage / Context dataclasses ----------


@dataclass
class StageContext:
    """Per-run context handed to every stage's `run()` callable."""

    slug_dir: Path
    settings: Any  # Settings instance (typed loose to avoid import cycle)
    cache: Any  # diskcache.Cache (None until run_pipeline initializes it)
    seed: int
    quick: bool
    dry_run: bool
    topic: str
    llm: Optional[object] = None  # Plan 03 injects LLMClient
    tts: Optional[object] = None  # Plan 03 injects TTSClient


@dataclass
class StageResult:
    """Return value of `Stage.run()`."""

    success: bool
    outputs: list[Path]
    error: Optional[str] = None


@dataclass
class Stage:
    """One stage in the pipeline.

    `inputs` returns Path list for input-hash invalidation.
    `outputs` returns Path list for skip-if-exists check.
    `run` is the actual side-effecting work; returns StageResult.
    """

    name: str
    depends_on: list[str]
    inputs: Callable[[StageContext], list[Path]]
    outputs: Callable[[StageContext], list[Path]]
    run: Callable[[StageContext], StageResult]


# Stage registry. Empty by default; populated by `_register_stages` at
# pipeline-entry time (Plan 03 wires script/plan/tts/render/metadata).
# Tests that drive `STAGES` directly (test_pipeline_skip.py) keep working
# because the registry is mutated in place via `extend` rather than rebound.
STAGES: list[Stage] = []


def _register_stages() -> list[Stage]:
    """Lazy import + registration of Phase-1 stage instances.

    Imported lazily so that:
    - Plan 02 unit tests (test_pipeline_skip.py) can import this module
      without triggering import of LLM/TTS dependencies.
    - Tests that monkeypatch STAGES are not surprised by import-time effects.

    Order is the dependency-topological order:
        script -> plan -> tts -> render -> metadata
    (metadata depends on script alone but is sequenced last so that all
    script-derived artifacts are produced together.)
    """
    from src.stages.script import SCRIPT_STAGE
    from src.stages.plan import PLAN_STAGE
    from src.stages.metadata import METADATA_STAGE

    stages: list[Stage] = [SCRIPT_STAGE, PLAN_STAGE]
    try:
        from src.stages.tts import TTS_STAGE  # noqa: F401
        from src.stages.render import RENDER_STAGE  # noqa: F401

        stages.extend([TTS_STAGE, RENDER_STAGE])
    except ImportError:
        # Task 1 of Plan 03 lands script/plan/metadata; tts + render arrive
        # in Task 2. Tolerate their absence so test_stages_mock.py works
        # before Task 2 commits.
        pass
    stages.append(METADATA_STAGE)
    return stages


# ---------- helpers ----------


def hash_inputs(paths: list[Path], synthetic: str = "") -> str:
    """Stable hash of stage inputs for skip-if-exists invalidation (D-13).

    `synthetic` lets the caller mix in non-file inputs (e.g. topic + seed).
    """
    h = hashlib.sha256()
    h.update(synthetic.encode("utf-8"))
    for p in sorted(paths, key=lambda x: x.name):
        h.update(p.name.encode("utf-8"))
        if p.exists() and p.is_file():
            h.update(p.read_bytes())
    return h.hexdigest()


def should_skip(
    stage: Stage,
    ctx: StageContext,
    run_state: dict,
    force: set[str],
) -> bool:
    """D-13: skip iff complete + outputs exist + input hash matches + not forced."""
    if stage.name in force:
        return False
    record = run_state.get("stages", {}).get(stage.name, {})
    if record.get("status") != "complete":
        return False
    # All declared outputs must exist on disk
    for out in stage.outputs(ctx):
        if not out.exists():
            return False
    # Input hash must match
    current_hash = hash_inputs(
        stage.inputs(ctx),
        synthetic=f"{ctx.topic}{ctx.seed}",
    )
    if record.get("input_hash") != current_hash:
        return False
    return True


def expand_force(force: Optional[str]) -> set[str]:
    """D-14: --force <stage> invalidates that stage AND all downstream.

    Walk STAGES; any stage whose `depends_on` intersects the invalidated set
    is itself invalidated. `force` must reference a known stage (or be None).
    """
    if not force:
        return set()
    known = {s.name for s in STAGES}
    if force not in known:
        raise ValueError(
            f"Unknown stage for --force: {force!r}. Known stages: {sorted(known)}"
        )

    invalidated = {force}
    # Walk forward through STAGES; transitively close over depends_on.
    # Single pass is enough because STAGES is in dependency order.
    for stage in STAGES:
        if stage.name in invalidated:
            continue
        if any(dep in invalidated for dep in stage.depends_on):
            invalidated.add(stage.name)
    return invalidated


# ---------- run_state persistence ----------


def load_run_state(slug_dir: Path) -> dict:
    """Return the persisted run state, or an empty dict if missing/corrupt."""
    p = slug_dir / "_run_state.json"
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        logger.warning(f"Could not read {p}; treating as fresh run")
        return {}


def save_run_state(slug_dir: Path, state: dict) -> None:
    """Atomic write: write to .tmp then os.replace into place (D-13)."""
    slug_dir.mkdir(parents=True, exist_ok=True)
    target = slug_dir / "_run_state.json"
    # tempfile in same dir for cross-device safety
    fd, tmp_name = tempfile.mkstemp(
        dir=str(slug_dir), prefix="_run_state_", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
        os.replace(tmp_name, target)
    except Exception:
        # best-effort cleanup of orphaned temp file
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


# ---------- dry-run printer ----------


def _planned_calls_summary(ctx: StageContext) -> dict[str, str]:
    """Return per-stage planned-API-call descriptions for dry-run output.

    Strings include the model name so the dry-run integration test can grep
    for `gemini-2.5-pro` / `gemini-2.5-flash` / TTS keywords (D-74 / RESEARCH
    §4.5).
    """
    if ctx.quick:
        scene_count = 5
    else:
        scene_count = ctx.settings.scene_min  # lower bound for the estimate
    return {
        "script": "1 gemini-2.5-pro call (script writer)",
        "plan": "1 gemini-2.5-flash call (scene planner, structured JSON)",
        "tts": (
            f"{scene_count} TTS calls "
            f"(google-cloud-texttospeech Neural2-J 48kHz)"
        ),
        "render": "0 API calls (local FFmpeg subprocess + ffprobe gate)",
        "metadata": "1 gemini-2.5-flash call (title formula)",
    }


def print_dry_run_plan(ctx: StageContext) -> int:
    """Print a planned-call summary; return exit code 0.

    Plan 03 populates STAGES via `_register_stages`; this routine prints
    one line per registered stage with its planned API call counts.
    """
    print(f"PLANNED CALLS for {ctx.topic!r} (--quick={ctx.quick})")
    summary = _planned_calls_summary(ctx)
    if not STAGES:
        # Fallback for callers that haven't populated STAGES yet (mostly
        # Plan 02-era tests). Still print every known stage description.
        for name, desc in summary.items():
            print(f"  {name}: {desc}")
    else:
        for stage in STAGES:
            desc = summary.get(stage.name, "planned")
            print(f"  {stage.name}: {desc}")
    print("QUOTA ESTIMATE: 0 calls billed (dry-run skips real API)")
    return 0


# ---------- main entry ----------


def run_pipeline(
    *,
    topic: str,
    quick: bool,
    dry_run: bool,
    resume: bool,
    force: Optional[str],
    from_stage: Optional[int],
    seed: Optional[int],
    ignore_quota: bool,
    settings: Optional[Any] = None,
) -> int:
    """Pipeline entry. Returns exit code per D-04:
    0 success, 1 pipeline error, 2 config/setup error, 3 quota refusal.

    Wiring is intentionally minimal in Plan 02 (STAGES is empty); Plan 03
    populates the stage registry.
    """
    # 1. Load Settings (D-11: missing keys → exit 2)
    if settings is None:
        try:
            from src.config import Settings

            settings = Settings()
        except Exception as e:
            # Dry-run is allowed to proceed without API keys (D-74, D-76):
            # tests + planners use dry-run as a smoke check before real run.
            if dry_run:
                from src.config import Settings  # re-import for clarity

                settings = Settings(
                    gemini_api_key="DRY_RUN",
                    google_application_credentials=Path("dry-run-no-creds.json"),
                    mock_mode=True,
                )
            else:
                print(
                    f"Config error: {e}\nSee .env.example for required keys.",
                    file=sys.stderr,
                )
                return 2

    # 2. Derive slug + build context (slug derivation is deterministic per day,
    # but in dry-run we DO NOT touch disk — just compute for display).
    from src.slug import derive_slug

    # Gemini's generation_config.seed is INT32 (max 2_147_483_647) — clamp the
    # default time_ns() seed into that range. random.seed() accepts any int.
    seed_val = seed if seed is not None else (time.time_ns() & 0x7FFFFFFF)
    random.seed(seed_val)

    if dry_run:
        # Don't mutate the module-level STAGES list in dry-run — the
        # planned-calls printer already covers every Phase-1 stage in its
        # `if not STAGES` fallback branch (covers ALL stage names even when
        # the registry is empty). This keeps Plan 02 tests that depend on
        # `STAGES = []` working, including
        # `test_expand_force_empty_stages_only_self`.
        ctx = StageContext(
            slug_dir=Path(),  # never used in dry-run
            settings=settings,
            cache=None,
            seed=seed_val,
            quick=quick,
            dry_run=True,
            topic=topic,
        )
        return print_dry_run_plan(ctx)

    # 3. Real run — derive slug against the output directory
    slug = derive_slug(topic, output_root=settings.output_dir)
    slug_dir = settings.output_dir / slug

    # 4. Quota pre-flight (D-27)
    if not ignore_quota:
        from src.infra.quota_log import preflight_quota_check

        quota_path = settings.output_dir / ".quota.jsonl"
        ok, warnings = preflight_quota_check(
            threshold=settings.quota_warn_threshold,
            path=quota_path,
        )
        if not ok:
            print(
                "Quota refused — pipeline would exceed daily limits:",
                file=sys.stderr,
            )
            for w in warnings:
                print(f"  - {w}", file=sys.stderr)
            print(
                "Use --ignore-quota to override (call costs will still be billed).",
                file=sys.stderr,
            )
            return 3

    # 5. Real execution
    slug_dir.mkdir(parents=True, exist_ok=True)
    from src.infra.cache import get_cache
    from src.infra.llm_client import LLMClient
    from src.infra.logging_setup import setup_logging, teardown_logging

    # Populate STAGES (skip if monkeypatched fake stages are already present —
    # tests use `monkeypatch.setattr(p, "STAGES", [...])` which rebinds the
    # attribute; if the list is non-empty AND the names look fake we leave it
    # alone). Standard heuristic: register if STAGES is currently empty.
    if not STAGES:
        try:
            STAGES.extend(_register_stages())
        except Exception as e:
            logger.warning(f"Stage registration failed: {e}")

    # Try to import TTSClient (Plan 03 Task 2). Tolerate absence so Task 1's
    # mock-mode tests for script/plan/metadata can run before tts is wired.
    tts_client = None
    try:
        from src.infra.tts_client import TTSClient

        tts_client = TTSClient(mock_mode=getattr(settings, "mock_mode", False))
    except ImportError:
        logger.debug("TTSClient not yet available (Task 2 of Plan 03)")

    llm_client = LLMClient(
        mock_mode=getattr(settings, "mock_mode", False),
        api_key=settings.gemini_api_key,
    )

    sink_id = setup_logging(
        slug_dir,
        settings.log_level_console,
        settings.log_level_file,
    )
    try:
        ctx = StageContext(
            slug_dir=slug_dir,
            settings=settings,
            cache=get_cache(settings.cache_dir),
            seed=seed_val,
            quick=quick,
            dry_run=False,
            topic=topic,
            llm=llm_client,
            tts=tts_client,
        )
        run_state = load_run_state(slug_dir)
        force_set = expand_force(force) if force else set()

        for idx, stage in enumerate(STAGES):
            if from_stage is not None and idx < from_stage:
                continue
            if should_skip(stage, ctx, run_state, force_set):
                logger.info(f"Skipping stage {stage.name} (already complete)")
                continue
            logger.info(f"Running stage {stage.name}")
            t0 = time.time()
            try:
                result = stage.run(ctx)
            except Exception as e:
                logger.exception(f"Stage {stage.name} crashed: {e}")
                return 1
            duration_sec = time.time() - t0
            if not result.success:
                logger.error(f"Stage {stage.name} failed: {result.error}")
                # D-04: content-scan rejection maps to exit code 4. The
                # script stage reports this with an error string starting
                # "CONTENT_SCAN:" (see src/stages/script.py).
                if result.error and result.error.startswith("CONTENT_SCAN"):
                    return 4
                return 1
            run_state.setdefault("stages", {})[stage.name] = {
                "status": "complete",
                "completed_at": dt.datetime.now(dt.timezone.utc).isoformat(),
                "input_hash": hash_inputs(
                    stage.inputs(ctx),
                    synthetic=f"{topic}{seed_val}",
                ),
                "outputs": [
                    str(p.relative_to(slug_dir)) if slug_dir in p.parents else str(p)
                    for p in result.outputs
                ],
                "duration_sec": duration_sec,
            }
            save_run_state(slug_dir, run_state)
        return 0
    except Exception as e:
        logger.exception(f"Pipeline error: {e}")
        return 1
    finally:
        teardown_logging(sink_id)
