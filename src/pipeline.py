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


# Empty registry in Plan 02 — Plan 03 appends script/plan/tts/render/metadata.
STAGES: list[Stage] = []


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


def print_dry_run_plan(ctx: StageContext) -> int:
    """Print a planned-call summary; return exit code 0.

    Plan 02 has no stages registered — print a placeholder summary.
    Plan 03 appends concrete stages and this routine prints their planned
    API calls.
    """
    print(f"PLANNED CALLS for {ctx.topic!r} (--quick={ctx.quick})")
    if not STAGES:
        print(
            "  (no stages registered yet — Plan 03 wires script/plan/tts/render/metadata)"
        )
    else:
        for stage in STAGES:
            print(f"  {stage.name}: planned")
    print("QUOTA ESTIMATE: 0 calls planned (dry-run skips real API)")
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

    seed_val = seed if seed is not None else time.time_ns()
    random.seed(seed_val)

    if dry_run:
        # Build a context with a placeholder slug_dir; we never write to it.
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
    from src.infra.logging_setup import setup_logging, teardown_logging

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
