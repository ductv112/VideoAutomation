"""Tests for src.infra.logging_setup — per-video loguru sink lifecycle (D-64..D-67)."""

from __future__ import annotations

from pathlib import Path

from loguru import logger

from src.infra.logging_setup import setup_logging, teardown_logging


def test_setup_logging_writes_to_per_video_log(tmp_path):
    slug_dir = tmp_path / "slug"
    slug_dir.mkdir()
    sid = setup_logging(slug_dir, "INFO", "DEBUG")
    assert sid is not None
    logger.info("hello world")
    teardown_logging(sid)
    log_file = slug_dir / "_run.log"
    assert log_file.exists()
    content = log_file.read_text(encoding="utf-8")
    assert "hello world" in content


def test_teardown_logging_removes_sink(tmp_path):
    slug_dir = tmp_path / "slug"
    slug_dir.mkdir()
    sid = setup_logging(slug_dir, "INFO", "DEBUG")
    logger.info("first message")
    teardown_logging(sid)
    log_file = slug_dir / "_run.log"
    # capture line count before second logger.info
    n_before = len(log_file.read_text(encoding="utf-8").splitlines())
    # After teardown, further logger.info calls must NOT append to the file
    logger.info("after teardown")
    n_after = len(log_file.read_text(encoding="utf-8").splitlines())
    assert n_after == n_before


def test_two_setup_teardown_cycles_no_sink_leak(tmp_path):
    """Repeated setup/teardown cycles must not leak sinks across runs (G13)."""
    import json

    slug1 = tmp_path / "slug1"
    slug1.mkdir()
    slug2 = tmp_path / "slug2"
    slug2.mkdir()

    sid1 = setup_logging(slug1, "INFO", "DEBUG")
    logger.info("MSG-ONE-UNIQUE")
    teardown_logging(sid1)

    sid2 = setup_logging(slug2, "INFO", "DEBUG")
    logger.info("MSG-TWO-UNIQUE")
    teardown_logging(sid2)

    # Each _run.log is JSONL with one record per line. Count records by
    # parsing the `record.message` field — substring counts are unreliable
    # because serialize=True writes the message in both `text` and `record`.
    def _messages(log_path: Path) -> list[str]:
        return [
            json.loads(line)["record"]["message"]
            for line in log_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    msgs1 = _messages(slug1 / "_run.log")
    msgs2 = _messages(slug2 / "_run.log")

    # Exactly one record per file; no cross-contamination = no sink leak.
    assert msgs1 == ["MSG-ONE-UNIQUE"], f"slug1 got {msgs1!r}"
    assert msgs2 == ["MSG-TWO-UNIQUE"], f"slug2 got {msgs2!r}"
