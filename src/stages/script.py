"""Script generation stage — Gemini Pro + content scan (D-34..D-38, SCRIPT-01..05).

Variance knobs (D-29, D-30):
- VAR-01: scene_count = 5 if --quick else random.randint(scene_min, scene_max)
- VAR-03: opening_style = random.choice(["cold_open","teaser","question_hook"])

After generation:
1. Parse JSON via Script.model_validate_json (fail → StageResult.error).
2. Run content_scan.assert_clean against the demonetized blocklist (D-38, SCRIPT-05).
   On hit → StageResult(success=False, error="CONTENT_SCAN: <hits>"). The
   pipeline maps the "CONTENT_SCAN" prefix to exit code 4 (D-04).
3. Write raw JSON to `output/<slug>/script.txt` (parseable by Script.model_validate_json).

Skip-if-exists synthetic input hash mixes topic + seed + scene_count +
opening_style + word_count_target + quick (the pipeline already mixes topic+
seed; we add the variance knobs into the prompt so identical-seed reruns
deterministically match).
"""

from __future__ import annotations

import random
from pathlib import Path

from loguru import logger

from src.infra.content_scan import (
    ContentScanRejected,
    assert_clean,
    load_blocklist,
)
from src.models import Script
from src.pipeline import Stage, StageContext, StageResult


_PROMPT_PATH = Path("src/prompts/script_writer.txt")

_OPENING_STYLES = ["cold_open", "teaser", "question_hook"]


def _inputs(ctx: StageContext) -> list[Path]:
    """Script has no file inputs; topic+seed are mixed via `synthetic` in pipeline."""
    return []


def _outputs(ctx: StageContext) -> list[Path]:
    return [ctx.slug_dir / "script.txt"]


def _variance_knobs(ctx: StageContext) -> tuple[int, str, int]:
    """Deterministically derive (scene_count, opening_style, word_count_target)
    from `ctx.seed` per VAR-01 / VAR-03 (D-29, D-30)."""
    rng = random.Random(ctx.seed)
    if ctx.quick:
        scene_count = 5
        word_count_target = 150
    else:
        scene_count = rng.randint(
            ctx.settings.scene_min,
            ctx.settings.scene_max,
        )
        word_count_target = 3600
    opening_style = rng.choice(_OPENING_STYLES)
    return scene_count, opening_style, word_count_target


def _run(ctx: StageContext) -> StageResult:
    out_path = ctx.slug_dir / "script.txt"
    ctx.slug_dir.mkdir(parents=True, exist_ok=True)

    scene_count, opening_style, word_count_target = _variance_knobs(ctx)
    logger.info(
        "Script variance: scene_count={} opening_style={} word_count_target={}",
        scene_count,
        opening_style,
        word_count_target,
    )

    prompt = _PROMPT_PATH.read_text(encoding="utf-8").format(
        topic=ctx.topic,
        opening_style=opening_style,
        scene_count=scene_count,
        word_count_target=word_count_target,
        quick_mode=str(ctx.quick).lower(),
    )

    if ctx.llm is None:
        return StageResult(success=False, outputs=[], error="LLM client not injected")

    try:
        text = ctx.llm.generate_text(
            # 2026-04-29: gemini-2.0-flash for free-tier reliability.
            # gemini-2.5-pro: 25 RPD limit, often returns 0 RPM in practice.
            # gemini-2.5-flash: frequent 503 UNAVAILABLE (high demand spikes).
            # gemini-2.0-flash: stable, generous quota, sufficient quality
            # for v1 sci-fi storytelling. Upgrade target via config later.
            model="gemini-flash-lite-latest",
            prompt=prompt,
            stage="script_writer",
            seed=int(ctx.seed),
            video_slug=ctx.slug_dir.name,
        )
    except Exception as e:
        logger.exception(f"Script LLM call failed: {e}")
        return StageResult(success=False, outputs=[], error=f"LLM_CALL: {e}")

    # Parse JSON output. Strip markdown code fences if Gemini Flash wrapped it
    # (common behavior even when prompt asks for JSON-only output).
    text_clean = text.strip()
    if text_clean.startswith("```"):
        # Drop opening fence (```json or just ```)
        first_nl = text_clean.find("\n")
        if first_nl != -1:
            text_clean = text_clean[first_nl + 1 :]
        # Drop closing fence
        if text_clean.rstrip().endswith("```"):
            text_clean = text_clean.rstrip()[:-3].rstrip()
    try:
        script = Script.model_validate_json(text_clean)
    except Exception as e:
        logger.error(f"Script JSON parse failed: {e}")
        return StageResult(success=False, outputs=[], error=f"PARSE: {e}")

    # Content scan (D-38, SCRIPT-05)
    try:
        assert_clean(script.full_text(), load_blocklist())
    except ContentScanRejected as e:
        logger.warning(f"Content scan rejected script: hits={e.hits}")
        return StageResult(
            success=False,
            outputs=[],
            error=f"CONTENT_SCAN: {e.hits}",
        )

    out_path.write_text(text, encoding="utf-8")
    return StageResult(success=True, outputs=[out_path])


SCRIPT_STAGE = Stage(
    name="script",
    depends_on=[],
    inputs=_inputs,
    outputs=_outputs,
    run=_run,
)
