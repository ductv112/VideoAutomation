"""Per-video loguru sink lifecycle per CONTEXT.md D-64..D-67.

Each pipeline run:
1. Calls `setup_logging(slug_dir, ...)` — removes the default stderr sink
   (G13), adds a console sink at INFO and a file sink at DEBUG with JSON
   serialization (D-66) into `output/<slug>/_run.log`.
2. Runs stages.
3. Calls `teardown_logging(sink_id)` to remove the file sink so subsequent
   runs in the same process (tests!) don't accumulate sinks.
"""

from __future__ import annotations

import sys
from pathlib import Path

from loguru import logger


def setup_logging(
    slug_dir: Path,
    console_level: str = "INFO",
    file_level: str = "DEBUG",
) -> int:
    """Initialize loguru sinks for one pipeline run; return the file sink ID.

    Caller stores the returned `sink_id` and passes it to `teardown_logging`
    on completion (try/finally in pipeline.run_pipeline). G13 mitigation.

    Args:
        slug_dir: Output directory for this run; `_run.log` is written here.
        console_level: stderr sink level (D-65).
        file_level: file sink level (D-66; JSON-serialized).
    """
    # G13: clear any pre-existing sinks (default stderr at DEBUG, leftover sinks
    # from previous runs in the same process).
    logger.remove()

    # Console sink (colored, human-readable)
    logger.add(
        sys.stderr,
        level=console_level,
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | {message}",
        colorize=True,
    )

    # File sink (JSON-serialized for grepability per D-66)
    slug_dir.mkdir(parents=True, exist_ok=True)
    sink_id = logger.add(
        slug_dir / "_run.log",
        level=file_level,
        rotation="10 MB",
        retention=5,
        serialize=True,
        backtrace=True,
        diagnose=True,
        enqueue=True,
    )
    return sink_id


def teardown_logging(sink_id: int) -> None:
    """Remove the per-video file sink so it doesn't leak across runs."""
    try:
        logger.remove(sink_id)
    except ValueError:
        # Sink already removed (e.g. logger.remove() called elsewhere) — fine.
        pass
