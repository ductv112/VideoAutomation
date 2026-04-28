"""Typer CLI shell for ToolViewYoutube.

Plan 01-01 (Phase 1): Defines the entry-point surface only. Bodies are stubs
that print "not implemented" and exit 0. Plan 01-03 wires `create` to the
real pipeline runner.

CLI shape is fixed by CONTEXT.md decisions D-01..D-04:
- One subcommand `create <topic>` with the full Phase-1 flag set (D-02)
- `validate` reserved for Phase 4 (D-03)
- `quota` shows today's API usage (D-28)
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
    typer.echo(f"create stub: topic={topic!r} quick={quick} dry_run={dry_run}")
    # Plan 01-03 wires this to src.pipeline.run_pipeline(...)
    raise typer.Exit(code=0)


@app.command()
def validate(slug: str) -> None:
    """Validate a finished video (Phase 4)."""
    typer.echo("validate: deferred to Phase 4 (D-03)")
    raise typer.Exit(code=0)


@app.command()
def quota() -> None:
    """Show today's API usage."""
    typer.echo("quota stub: Plan 02 wires this to infra.quota_log.summarize_today")
    raise typer.Exit(code=0)
