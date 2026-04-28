"""Persistent JSONL quota log per CONTEXT.md D-25..D-28.

- `output/.quota.jsonl` is project-wide (NOT per-video).
- One JSON line per API call. Schema (D-26):
    {ts, model, stage, video_slug, tokens_in, tokens_out, chars,
     success, error_code, cached}
- `summarize_today()` filters by today's date prefix and sums per-model.
- `preflight_quota_check()` refuses if any model > threshold of its daily
  free-tier limit (D-27). Failed calls (success=False) are NOT counted —
  most APIs don't bill failures.

Default daily limits track the free tiers documented in research/STACK.md:
- gemini-2.5-pro:        25 req/day
- gemini-2.5-flash:       1500 req/day  (15 RPM ≈ 1500 req/day)
- gemini-2.5-flash-image: 500 req/day  (Nano Banana free tier)
- tts-chars:              33333 chars/day  (1M / 30 days)
"""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Mapping

# Default location — Settings.output_dir / ".quota.jsonl" — but tests pass an
# explicit `path=` argument. Pipeline wires the real default at startup.
_DEFAULT_PATH = Path("output") / ".quota.jsonl"

DEFAULT_LIMITS: dict[str, int] = {
    "gemini-2.5-pro": 25,
    "gemini-2.5-flash": 1500,
    "gemini-2.5-flash-image": 500,
    "tts-chars": 33333,  # 1M chars/month / 30 days
}


def log_call(
    *,
    model: str,
    stage: str,
    video_slug: str = "",
    tokens_in: int = 0,
    tokens_out: int = 0,
    chars: int = 0,
    success: bool = True,
    error_code: str | None = None,
    cached: bool = False,
    path: Path = _DEFAULT_PATH,
) -> None:
    """Append one JSONL record describing an API call (D-25..D-26)."""
    record = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "model": model,
        "stage": stage,
        "video_slug": video_slug,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "chars": chars,
        "success": success,
        "error_code": error_code,
        "cached": cached,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")


def _read_today_records(path: Path) -> list[dict]:
    """Return today's JSONL records (filtered by `ts` ISO date prefix)."""
    if not path.exists():
        return []
    today_prefix = date.today().isoformat()
    out: list[dict] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        ts = rec.get("ts", "")
        if isinstance(ts, str) and ts.startswith(today_prefix):
            out.append(rec)
    return out


def summarize_today(path: Path = _DEFAULT_PATH) -> str:
    """Return a multi-line human-readable summary of today's API usage.

    Gracefully handles missing log file.
    """
    today = date.today().isoformat()
    records = _read_today_records(path)
    if not records:
        return f"No API usage recorded today ({today})."

    # Aggregate per model
    per_model: dict[str, dict[str, int]] = {}
    for rec in records:
        m = rec.get("model", "unknown")
        bucket = per_model.setdefault(
            m, {"calls": 0, "tokens_in": 0, "tokens_out": 0, "chars": 0, "cached": 0}
        )
        bucket["calls"] += 1
        bucket["tokens_in"] += int(rec.get("tokens_in", 0) or 0)
        bucket["tokens_out"] += int(rec.get("tokens_out", 0) or 0)
        bucket["chars"] += int(rec.get("chars", 0) or 0)
        if rec.get("cached"):
            bucket["cached"] += 1

    lines = [f"API usage for {today}:"]
    for model, b in sorted(per_model.items()):
        lines.append(
            f"  {model}: {b['calls']} calls"
            f" (cached: {b['cached']},"
            f" tokens_in: {b['tokens_in']},"
            f" tokens_out: {b['tokens_out']},"
            f" chars: {b['chars']})"
        )
    return "\n".join(lines)


def preflight_quota_check(
    threshold: float = 0.80,
    daily_limits: Mapping[str, int] | None = None,
    path: Path = _DEFAULT_PATH,
) -> tuple[bool, list[str]]:
    """Refuse pipeline start if any model > threshold of its daily limit (D-27).

    Counts ONLY `success=True` records (failed calls don't bill). Returns
    `(ok_to_proceed, warnings)`. `ok=False` means the pipeline should refuse;
    `warnings` lists the offending models with usage percentages.
    """
    limits = daily_limits if daily_limits is not None else DEFAULT_LIMITS
    records = _read_today_records(path)

    # Count successful calls per model
    counts: dict[str, int] = {}
    chars_used = 0
    for rec in records:
        if not rec.get("success"):
            continue
        m = rec.get("model", "unknown")
        counts[m] = counts.get(m, 0) + 1
        chars_used += int(rec.get("chars", 0) or 0)

    warnings: list[str] = []
    for model, limit in limits.items():
        if model == "tts-chars":
            used = chars_used
        else:
            used = counts.get(model, 0)
        if limit <= 0:
            continue
        pct = used / limit
        if pct > threshold:
            warnings.append(
                f"{model}: {used}/{limit} ({pct:.0%}) > threshold {threshold:.0%}"
            )

    ok = len(warnings) == 0
    return ok, warnings
