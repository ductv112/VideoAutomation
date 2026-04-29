"""Metadata stage — Phase 1 minimal title + disclosure flags (D-61..D-63).

Phase 1 produces a tiny metadata.json:
- title — single Gemini Flash call against a randomly-rotated formula
  pattern from `src/prompts/title_formulas.json` (VAR-04 per D-31).
- description — 3-bullet placeholder (first beat of each act per D-61).
- tags — placeholder ["scifi","space"] (D-61).
- requires_altered_content_disclosure: true  (D-61, COMP-04).
- made_for_kids: false  (D-61, COMP-04).

Phase 4 will replace the description / tags / chapters with full SEO output.
"""

from __future__ import annotations

import json
import random
from pathlib import Path

from loguru import logger

from src.models import Script
from src.pipeline import Stage, StageContext, StageResult


_PROMPT_PATH = Path("src/prompts/metadata_basic.txt")
_FORMULAS_PATH = Path("src/prompts/title_formulas.json")


def _inputs(ctx: StageContext) -> list[Path]:
    return [ctx.slug_dir / "script.txt"]


def _outputs(ctx: StageContext) -> list[Path]:
    return [ctx.slug_dir / "metadata.json"]


def _pick_formula(seed: int) -> dict:
    """Deterministic VAR-04 formula choice from ctx.seed (D-31)."""
    formulas = json.loads(_FORMULAS_PATH.read_text(encoding="utf-8"))
    rng = random.Random(seed)
    return rng.choice(formulas)


def _three_bullet_description(script: Script) -> str:
    """First beat of each of the three acts — sane Phase-1 default per D-61.

    If a script ever has fewer than 3 acts (shouldn't, per the prompt), pad
    with cliffhanger text rather than crashing.
    """
    bullets: list[str] = []
    for act in script.acts:
        if act.beats:
            bullets.append(f"- {act.beats[0].text}")
    while len(bullets) < 3:
        bullets.append(f"- {script.cliffhanger}")
    return "\n".join(bullets[:3])


def _run(ctx: StageContext) -> StageResult:
    script_path = ctx.slug_dir / "script.txt"
    if not script_path.exists():
        return StageResult(
            success=False,
            outputs=[],
            error=f"METADATA: missing prerequisite {script_path}",
        )
    try:
        script = Script.model_validate_json(
            script_path.read_text(encoding="utf-8")
        )
    except Exception as e:
        return StageResult(
            success=False, outputs=[], error=f"METADATA_PARSE_INPUT: {e}"
        )

    formula = _pick_formula(int(ctx.seed))
    logger.info(
        "Metadata variance: title_formula_id={} pattern={!r}",
        formula["id"],
        formula["pattern"],
    )

    prompt = _PROMPT_PATH.read_text(encoding="utf-8").format(
        title_seed=script.title_seed,
        formula_pattern=formula["pattern"],
    )

    if ctx.llm is None:
        return StageResult(success=False, outputs=[], error="LLM client not injected")

    try:
        title = ctx.llm.generate_text(
            model="gemini-flash-lite-latest",
            prompt=prompt,
            stage="metadata_basic",
            seed=int(ctx.seed),
            video_slug=ctx.slug_dir.name,
        ).strip()
    except Exception as e:
        logger.exception(f"Metadata LLM call failed: {e}")
        return StageResult(success=False, outputs=[], error=f"LLM_CALL: {e}")

    if not title:
        return StageResult(
            success=False, outputs=[], error="METADATA: empty title from LLM"
        )

    metadata = {
        "title": title,
        "description": _three_bullet_description(script),
        "tags": ["scifi", "space"],
        "requires_altered_content_disclosure": True,
        "made_for_kids": False,
        "title_formula_id": formula["id"],
    }

    out_path = ctx.slug_dir / "metadata.json"
    out_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return StageResult(success=True, outputs=[out_path])


METADATA_STAGE = Stage(
    name="metadata",
    depends_on=["script"],
    inputs=_inputs,
    outputs=_outputs,
    run=_run,
)
