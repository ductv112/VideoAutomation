"""Typer CLI shell for ToolViewYoutube.

Plan 01-01 established the entry-point surface; Plan 01-02 wires the bodies:
- `create` calls `src.pipeline.run_pipeline` (D-01..D-04 exit codes).
- `quota` calls `src.infra.quota_log.summarize_today` (D-28).
- `validate` remains stubbed (D-03 — Phase 4).
"""

from typing import Optional

import typer

app = typer.Typer(no_args_is_help=True, add_completion=False)


@app.command()
def create(
    topic: str = typer.Argument(..., help="Topic seed for the video"),
    quick: bool = typer.Option(False, "--quick", help="60s test video (5 scenes, ~150 words)"),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="No API calls; print plan + quota estimate"
    ),
    resume: bool = typer.Option(False, "--resume", help="Skip already-completed stages"),
    force: Optional[str] = typer.Option(
        None, "--force", help="Re-run named stage and downstream"
    ),
    from_stage: Optional[int] = typer.Option(
        None, "--from-stage", help="Continue from stage N"
    ),
    seed: Optional[int] = typer.Option(
        None, "--seed", help="Variance seed (default: time_ns)"
    ),
    ignore_quota: bool = typer.Option(
        False, "--ignore-quota", help="Override quota refusal (D-27)"
    ),
) -> None:
    """Generate a sci-fi video from a topic seed."""
    from src.pipeline import run_pipeline

    exit_code = run_pipeline(
        topic=topic,
        quick=quick,
        dry_run=dry_run,
        resume=resume,
        force=force,
        from_stage=from_stage,
        seed=seed,
        ignore_quota=ignore_quota,
    )
    raise typer.Exit(code=exit_code)


@app.command()
def validate(slug: str) -> None:
    """Validate a finished video (Phase 4)."""
    typer.echo("validate: deferred to Phase 4 (D-03)")
    raise typer.Exit(code=0)


@app.command()
def quota() -> None:
    """Show today's API usage (D-28)."""
    from src.infra.quota_log import summarize_today

    typer.echo(summarize_today())
    raise typer.Exit(code=0)
