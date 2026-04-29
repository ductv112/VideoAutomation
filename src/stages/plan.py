"""Scene planning stage — Gemini Flash structured output (D-39..D-43, SCRIPT-06..07).

Reads `output/<slug>/script.txt` (Script JSON), sends full script text +
target scene count to Gemini Flash with `response_schema=Plan`, writes the
parsed plan to `output/<slug>/plan.json`.

Validates (per D-42, D-43):
- scene count == 5 in --quick mode (matches script beats)
- each scene has `source_hint` ∈ {"nasa", "pexels", "imagen"}
"""

from __future__ import annotations

import random
from pathlib import Path

from loguru import logger

from src.models import Plan, Script
from src.pipeline import Stage, StageContext, StageResult


_PROMPT_PATH = Path("src/prompts/scene_planner.txt")
_VALID_SOURCE_HINTS = {"nasa", "pexels", "imagen"}


def _inputs(ctx: StageContext) -> list[Path]:
    return [ctx.slug_dir / "script.txt"]


def _outputs(ctx: StageContext) -> list[Path]:
    return [ctx.slug_dir / "plan.json"]


def _scene_count_target(ctx: StageContext) -> int:
    """Match the script-stage variance: --quick → 5, else random in [scene_min, scene_max]."""
    if ctx.quick:
        return 5
    rng = random.Random(ctx.seed)
    return rng.randint(ctx.settings.scene_min, ctx.settings.scene_max)


def _run(ctx: StageContext) -> StageResult:
    script_path = ctx.slug_dir / "script.txt"
    if not script_path.exists():
        return StageResult(
            success=False,
            outputs=[],
            error=f"PLAN: missing prerequisite {script_path}",
        )

    try:
        script = Script.model_validate_json(
            script_path.read_text(encoding="utf-8")
        )
    except Exception as e:
        return StageResult(
            success=False, outputs=[], error=f"PLAN_PARSE_INPUT: {e}"
        )

    target = _scene_count_target(ctx)
    prompt = _PROMPT_PATH.read_text(encoding="utf-8").format(
        full_script_text=script.full_text(),
        scene_count_target=target,
        quick_mode=str(ctx.quick).lower(),
    )

    if ctx.llm is None:
        return StageResult(success=False, outputs=[], error="LLM client not injected")

    try:
        plan = ctx.llm.generate_structured(
            model="gemini-flash-lite-latest",
            prompt=prompt,
            stage="scene_planner",
            schema=Plan,
            seed=int(ctx.seed),
            video_slug=ctx.slug_dir.name,
        )
    except Exception as e:
        logger.exception(f"Plan LLM call failed: {e}")
        return StageResult(success=False, outputs=[], error=f"LLM_CALL: {e}")

    # Validate scene count
    if ctx.quick and len(plan.scenes) != target:
        logger.warning(
            "Plan scene count mismatch (quick): got {}, expected {}",
            len(plan.scenes),
            target,
        )
    elif not ctx.quick:
        if not (
            ctx.settings.scene_min <= len(plan.scenes) <= ctx.settings.scene_max
        ):
            logger.warning(
                "Plan scene count {} outside [{}, {}]",
                len(plan.scenes),
                ctx.settings.scene_min,
                ctx.settings.scene_max,
            )

    # Validate source_hint values
    for s in plan.scenes:
        if s.source_hint not in _VALID_SOURCE_HINTS:
            return StageResult(
                success=False,
                outputs=[],
                error=(
                    f"PLAN_VALIDATION: scene {s.idx} has invalid "
                    f"source_hint={s.source_hint!r}; must be one of {_VALID_SOURCE_HINTS}"
                ),
            )

    out_path = ctx.slug_dir / "plan.json"
    out_path.write_text(plan.model_dump_json(indent=2), encoding="utf-8")
    return StageResult(success=True, outputs=[out_path])


PLAN_STAGE = Stage(
    name="plan",
    depends_on=["script"],
    inputs=_inputs,
    outputs=_outputs,
    run=_run,
)
