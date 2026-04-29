---
phase: 01-foundation-smoke-test
plan: 02
subsystem: infra
tags: [python, slug, pydantic-settings, diskcache, tenacity, loguru, ffmpeg, ffprobe, content-scan, pipeline, skip-if-exists, dry-run]

# Dependency graph
requires:
  - phase: 01-foundation-smoke-test/01-01
    provides: "Installed dep set (typer, pydantic-settings, diskcache, tenacity, loguru, slugify, google-cloud-texttospeech) and Typer CLI shell at src/cli.py with stub create() body"
provides:
  - "src/slug.py: derive_slug(text, *, output_root, max_len=60) — Windows-safe, date-prefixed, dedup-aware"
  - "src/config.py: Settings (pydantic-settings v2) with init>env>.env>yaml>defaults precedence + mock_mode flag"
  - "src/models.py: Beat / Act / Script / Plan / Scene pydantic models (D-35, D-41) with Script.full_text() helper"
  - "src/infra/cache.py: get_cache singleton + cache_key_llm + cache_key_tts + cached_call(key, ttl, fn, ...) wrapper"
  - "src/infra/retry.py: with_api_retry decorator (tenacity, 5 attempts, 1-60s exp+jitter, 429/5xx only) + TokenBucket"
  - "src/infra/quota_log.py: log_call (JSONL) + summarize_today + preflight_quota_check + DEFAULT_LIMITS"
  - "src/infra/content_scan.py: load_blocklist + scan + assert_clean (whole-word regex) + ContentScanRejected exception"
  - "src/infra/ffmpeg_wrapper.py: probe_duration_seconds + assert_render_quality (D-60 gate) + run_ffmpeg + escape_subtitles_path_windows"
  - "src/infra/logging_setup.py: setup_logging / teardown_logging with G13 default-sink reset and JSON file sink"
  - "src/pipeline.py: Stage / StageContext / StageResult / STAGES + should_skip + expand_force + load/save_run_state + run_pipeline + print_dry_run_plan"
  - "src/cli.py: create() now invokes run_pipeline; quota() invokes summarize_today (D-28)"
  - "src/prompts/demonetized_words.txt: 35-entry conservative blocklist"
  - "tests/fixtures/silent_5s_48k_stereo.wav: 5s pcm_s16le 48kHz stereo (~937 KB)"
  - "tests/conftest.py: reset_loguru autouse fixture (G13) + tmp_output + mock_settings fixtures"
  - "80 unit tests across 8 test files — `pytest -q` exits 0"
affects:
  - "Plan 01-03 (content stages) — imports StageContext / Stage / STAGES / cached_call / with_api_retry / log_call / assert_clean / probe_duration_seconds; appends 5 Stage instances to STAGES"
  - "Phase 2/3 plans — every primitive (cache, retry, quota_log, ffmpeg gate, per-video logger) is ready for direct import; no infra gaps remain"

# Tech tracking
tech-stack:
  added: []     # all deps were installed in Plan 01-01; this plan only consumes them
  patterns:
    - "Atomic skip-if-exists via 4-way check: in force set, status=='complete', all outputs exist on disk, input_hash matches (D-13)"
    - "Atomic run-state writes via tempfile + os.replace pattern (avoids partial writes on crash)"
    - "Force cascade via single-pass walk over STAGES: closes transitively over depends_on (D-14)"
    - "Quota counts SUCCESSFUL calls only — failed calls don't bill (D-26 implicit; D-27 logic)"
    - "loguru sink lifecycle: setup_logging clears default sink first (G13) then adds console+file; teardown_logging removes the file sink so tests don't accumulate"
    - "Layered Settings via custom settings_customise_sources tuple ordering (init, env, dotenv, yaml) — RESEARCH.md A3 marked MEDIUM; tests now lock the contract"
    - "Adversarial-input slug coverage: emoji-only, all-special, very-long, Windows-reserved, duplicate (auto -2/-3 suffix)"
    - "FFmpeg binary discovery: shutil.which first, WinGet Links fallback for Windows winget installs (Rule 3 deviation)"

key-files:
  created:
    - "src/slug.py — Windows-safe slug derivation per D-68..D-71"
    - "src/config.py — pydantic-settings Settings with custom source ordering (D-08..D-11)"
    - "src/models.py — Beat / Act / Script / Plan / Scene"
    - "src/infra/cache.py — diskcache singleton + content-addressed cache keys (D-16, D-19)"
    - "src/infra/retry.py — with_api_retry + TokenBucket covering google-genai / google-api-core / httpx error families"
    - "src/infra/quota_log.py — JSONL log + summarize_today + preflight_quota_check + DEFAULT_LIMITS"
    - "src/infra/content_scan.py — whole-word regex scan + ContentScanRejected"
    - "src/infra/ffmpeg_wrapper.py — probe_duration_seconds + assert_render_quality + run_ffmpeg + escape_subtitles_path_windows"
    - "src/infra/logging_setup.py — setup_logging (G13 reset + JSON file sink) + teardown_logging"
    - "src/pipeline.py — Stage runner + skip/force/dry-run/quota-refusal logic + run_pipeline (D-04 exit codes)"
    - "src/prompts/demonetized_words.txt — 35-entry conservative blocklist"
    - "tests/conftest.py — reset_loguru autouse + tmp_output + mock_settings fixtures"
    - "tests/test_slug.py — 10 tests (emoji / reserved / long / duplicate / special-chars)"
    - "tests/test_config.py — 7 tests (defaults / missing-key / init>env / env>yaml / yaml>defaults / mock_mode field)"
    - "tests/test_cache.py — 14 tests (key determinism / TTL / hit / miss / different-keys)"
    - "tests/test_content_scan.py — 11 tests (hit / miss / whole-word / assert_clean raise)"
    - "tests/test_quota_log.py — 12 tests (log_call / re-read / summarize_today / preflight above & below threshold / failed-calls ignored)"
    - "tests/test_ffmpeg_wrapper.py — 7 tests (probe_duration / render_quality_passes / render_quality_rejects_pix_fmt / escape_subtitles_path_windows)"
    - "tests/test_logging.py — 3 tests (per-video log file / sink teardown / no leak across cycles)"
    - "tests/test_pipeline_skip.py — 16 tests (should_skip 4-way / expand_force cascade / save_load round-trip / dry-run no-files-written / quota refusal returns 3)"
    - "tests/fixtures/silent_5s_48k_stereo.wav — 5s pcm_s16le 48kHz stereo fixture"
  modified:
    - "src/cli.py — create() body now imports + calls run_pipeline; quota() calls summarize_today; validate() remains stubbed (D-03)"

key-decisions:
  - "Used `populate_by_name=True` in Settings.model_config so init kwargs by field name (e.g. `Settings(gemini_api_key='x')`) override env aliases. Without this, init kwargs that target alias-bearing fields silently lost to env. The D-08 precedence test would have failed."
  - "Quota_log counts only `success=True` records when computing per-model usage — most APIs (Gemini, TTS) don't bill failed calls, so they shouldn't count against the 80% pre-flight threshold. Documented inline."
  - "FFmpeg binary discovery: shutil.which first, then `%LOCALAPPDATA%\\Microsoft\\WinGet\\Links\\ffmpeg.exe` fallback. Required because Plan 01-01's winget install lands ffmpeg in a directory on the Windows User PATH but NOT on git bash / Python subprocess PATH. Without this fallback, every ffmpeg-touching test FileNotFoundErrors. Logged as Rule 3 deviation."
  - "logging_setup.setup_logging calls `logger.remove()` (no-arg, clears ALL sinks) BEFORE adding console+file sinks — this is the G13 mitigation. Per-test reset_loguru fixture in conftest.py provides the same guarantee at test-suite scope."
  - "Pipeline dry-run path is allowed to proceed without API keys — instantiates Settings with `gemini_api_key='DRY_RUN'` + `mock_mode=True` synthetic values. Tests + smoke checks don't need a real .env. Documented inline (D-74, D-76)."
  - "save_run_state uses tempfile.mkstemp in the same directory as the target file, then os.replace — atomic on POSIX and Windows. Prevents partial-write corruption on crash."
  - "expand_force walks STAGES in declaration order (Plan 03 will keep STAGES topologically sorted by dependency). Single forward pass closes transitively because each stage's depends_on can only point to earlier stages. Cleaner than a fixed-point loop."

requirements-completed:
  - FOUND-01    # skip-if-exists pipeline (should_skip + run_state + force cascade)
  - FOUND-03    # layered config (.env > yaml > defaults via pydantic-settings)
  - FOUND-05    # content-addressed cache (cache_key_llm, cache_key_tts, cached_call)
  - FOUND-06    # retry decorator (with_api_retry on 429/5xx only)
  - FOUND-07    # token-bucket rate limiting (TokenBucket class)
  - FOUND-08    # persistent quota log (JSONL + preflight check)
  - FOUND-09    # demonetized-words content scan
  - FOUND-10    # FFmpeg subprocess wrapper + ffprobe gate
  - FOUND-11    # per-video loguru sink lifecycle
  - COST-02     # 80% quota pre-flight refusal (D-27)

# Metrics
duration: ~9min
completed: 2026-04-28
---

# Phase 1 Plan 02: Infrastructure Floor Summary

**Every Phase-1 primitive lands tested and ready for Plan 03 stage modules: Windows-safe slug derivation, layered pydantic-settings config, content-addressed disk cache, tenacity retry + token-bucket, JSONL quota log with 80% pre-flight refusal, demonetized-words content scan, FFmpeg/ffprobe wrapper with D-60 quality gate, loguru per-video sink lifecycle, and the Stage-runner orchestrator (skip-if-exists + force cascade + dry-run + quota-refusal exit codes). 80 unit tests pass; `python -m src create --dry-run --quick "topic"` prints PLANNED CALLS and exits 0 even with no .env present.**

## Performance

- **Duration:** ~9 min (3 task commits between 13:51:54 and 14:00:50 local)
- **Started:** 2026-04-28T06:51:54Z (commit `1c77ec3`)
- **Completed:** 2026-04-28T07:00:50Z (commit `a7a5770`)
- **Tasks:** 3 of 3
- **Files created:** 21 (10 src modules + 1 prompt + 1 fixture WAV + 8 test files + 1 conftest)
- **Files modified:** 1 (src/cli.py — create() and quota() bodies wired)
- **Tests added:** 80 (all green)

## Accomplishments

- `pytest -q` exits 0 with **80 tests** passing across 8 files (slug 10, config 7, cache 14, content_scan 11, quota_log 12, ffmpeg_wrapper 7, logging 3, pipeline_skip 16)
- `python -m src create --dry-run --quick "abandoned mining station on Europa"` exits 0 and prints the literal `PLANNED CALLS` header — even with NO `.env` present (dry-run synthetic-Settings fallback per D-74/D-76)
- `python -m src quota` exits 0 and prints `No API usage recorded today (2026-04-29).` (graceful missing-file handling)
- D-08 precedence contract is locked by tests: init > env > .env > yaml > defaults
- Adversarial slug coverage: emoji-only → `-untitled`, `CON` → `-con-x`, 1000-char input → ≤71 chars, duplicates → `-2`/`-3` auto-suffix
- D-60 ffprobe gate is REAL-TESTED: tests generate a tiny mp4 with `pix_fmt=yuv444p` and assert that `assert_render_quality` raises (the gate is wired, not just declared)
- loguru sink lifecycle is leak-free: `tests/test_logging.py::test_no_sink_leak_across_setup_teardown_cycles` proves repeated setup/teardown do not accumulate sinks

## Task Commits

Each task was committed atomically per the plan contract:

1. **Task 1: pure-function infra (slug, config, cache, retry, content_scan)** — `1c77ec3` (feat)
   - 11 files (5 src modules + prompt + conftest + 4 test files); 1009 insertions
   - 42 tests across slug/config/cache/content_scan all green
2. **Task 2: I/O infra (quota_log, ffmpeg_wrapper, logging_setup) + WAV fixture** — `688c2ce` (feat)
   - 7 files (3 src modules + WAV fixture + 3 test files); 770 insertions
   - 22 new tests; 64 cumulative tests all green
   - Includes the [Rule 3] FFmpeg-discovery deviation (see below)
3. **Task 3: pipeline orchestrator + models + CLI wiring** — `a7a5770` (feat)
   - 4 files (models.py + pipeline.py + test_pipeline_skip.py + cli.py edit); 778 insertions / 14 deletions
   - 16 new tests; 80 cumulative tests all green

**Plan metadata:** Pending — orchestrator will commit this SUMMARY.md alongside its STATE.md / ROADMAP.md / REQUIREMENTS.md updates per execution contract.

## Files Created/Modified

### Created (21)

- `src/slug.py` — Windows-safe slug derivation per D-68..D-71
- `src/config.py` — pydantic-settings Settings with custom source ordering + mock_mode field
- `src/models.py` — Beat / Act / Script / Plan / Scene pydantic models (D-35, D-41)
- `src/infra/cache.py` — diskcache singleton + cache_key_llm + cache_key_tts + cached_call helper
- `src/infra/retry.py` — with_api_retry decorator (tenacity, 5 attempts, 1-60s exp+jitter, 429/5xx only) + TokenBucket
- `src/infra/quota_log.py` — log_call (JSONL) + summarize_today + preflight_quota_check + DEFAULT_LIMITS
- `src/infra/content_scan.py` — load_blocklist + scan + assert_clean + ContentScanRejected
- `src/infra/ffmpeg_wrapper.py` — probe_duration_seconds + assert_render_quality (D-60) + run_ffmpeg + escape_subtitles_path_windows
- `src/infra/logging_setup.py` — setup_logging (G13 reset + JSON file sink) + teardown_logging
- `src/pipeline.py` — Stage runner + skip/force/dry-run/quota-refusal + run_pipeline (D-04 exit codes)
- `src/prompts/demonetized_words.txt` — 35-entry conservative blocklist (graphic violence, body horror, sexual harm, suicide, child distress)
- `tests/conftest.py` — reset_loguru autouse + tmp_output + mock_settings fixtures
- `tests/test_slug.py` — 10 tests
- `tests/test_config.py` — 7 tests
- `tests/test_cache.py` — 14 tests
- `tests/test_content_scan.py` — 11 tests
- `tests/test_quota_log.py` — 12 tests
- `tests/test_ffmpeg_wrapper.py` — 7 tests
- `tests/test_logging.py` — 3 tests
- `tests/test_pipeline_skip.py` — 16 tests
- `tests/fixtures/silent_5s_48k_stereo.wav` — 5s pcm_s16le 48kHz stereo fixture (~937 KB)

### Modified (1)

- `src/cli.py` — `create()` now imports + calls `run_pipeline` (replaces stub); `quota()` calls `summarize_today` (D-28); `validate()` remains stubbed (D-03 — Phase 4)

## Decisions Made

1. **`populate_by_name=True` in Settings.model_config.** Without it, init kwargs that target alias-bearing fields (`gemini_api_key` → alias `GEMINI_API_KEY`) silently lose to env. The D-08 precedence test (`test_init_overrides_env_for_required_field`) would have failed. This is the canonical pattern for pydantic-settings v2 layered config.

2. **Quota counts only `success=True` records.** Failed calls don't count against the 80% pre-flight threshold because most APIs (Gemini, TTS) don't bill failures. Documented in `preflight_quota_check` docstring; tested by `test_preflight_ignores_failed_calls`.

3. **FFmpeg binary discovery via `shutil.which` + WinGet Links fallback** — Plan 01-01 installed FFmpeg via winget which lands the binary in `%LOCALAPPDATA%\Microsoft\WinGet\Links\` — on the Windows USER PATH but NOT on the git bash / Python subprocess PATH. The fallback is required for the test suite to run. Logged as a Rule 3 deviation below.

4. **`logger.remove()` BEFORE `logger.add()`** — the G13 sink-leak mitigation. Without this, repeated runs in the same Python process accumulate sinks (every `logger.info` call writes N lines). Verified by `test_no_sink_leak_across_setup_teardown_cycles`.

5. **Dry-run synthetic-Settings fallback.** When `Settings()` raises `ValidationError` (no `.env`, no env vars), the dry-run path constructs `Settings(gemini_api_key="DRY_RUN", google_application_credentials=Path("dry-run-no-creds.json"), mock_mode=True)` so smoke checks + planners don't need real keys. Real runs still fail-fast with exit code 2 (D-11).

6. **Atomic `save_run_state` via tempfile + `os.replace`.** Prevents partial-write corruption on crash mid-stage. Same-directory tempfile avoids cross-device-rename issues.

7. **`expand_force` is a single forward pass over STAGES** rather than a fixed-point loop. Plan 03 keeps STAGES topologically sorted by dependency, so each stage's `depends_on` can only point to earlier stages — one pass suffices. Tested by `test_expand_force_*`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 — Blocking issue] FFmpeg binary not on subprocess PATH on Windows**
- **Found during:** Task 2 (`pytest tests/test_ffmpeg_wrapper.py` — every test failed with `FileNotFoundError: [WinError 2]`)
- **Issue:** Plan 01-01's `winget install Gyan.FFmpeg` placed `ffmpeg.exe` in `%LOCALAPPDATA%\Microsoft\WinGet\Links\` — on the Windows USER PATH but NOT on git bash / Python subprocess PATH. The Plan-01 verification command worked because it used the absolute path; the Plan-02 wrapper used bare `"ffmpeg"`.
- **Fix:** Added `_resolve_binary(name)` helper to `ffmpeg_wrapper.py` — tries `shutil.which(name)` first, falls back to the WinGet Links directory, last resort returns the bare name (preserves original behavior for non-Windows). All `subprocess.run` and `_ffprobe_streams` calls go through `_ffmpeg()` / `_ffprobe()`.
- **Files modified:** `src/infra/ffmpeg_wrapper.py`
- **Verification:** All 7 `test_ffmpeg_wrapper.py` tests now pass; the `_make_test_mp4` helper in the test file successfully generates 320x240 mp4 fixtures via the resolved binary.
- **Committed in:** `688c2ce` (Task 2)

---

**Total deviations:** 1 auto-fixed (Rule 3 — blocking install/PATH conflict)
**Impact on plan:** Zero scope impact. Every plan-level acceptance criterion still holds. The fallback is specific to Windows + WinGet and degrades gracefully on other platforms.

## Issues Encountered

None beyond the Rule 3 deviation logged above. The pydantic-settings source ordering RESEARCH.md flagged as MEDIUM-confidence (A3) was confirmed by the test suite without surprise — the documented `(init, env, dotenv, yaml)` tuple gives the D-08 precedence directly.

## Authentication Gates

None. Plan 01-02 makes no real API calls — every test uses mocks, pure functions, or local file I/O. The dry-run path is deliberately designed to NOT require API keys (D-74, D-76).

## User Setup Required

None for Plan 01-02 itself. The user will need a populated `.env` (copy from `.env.example`) before Plan 01-03's first non-`--dry-run` execution; that requirement was already documented in the README and is enforced by `Settings()` raising `ValidationError` → exit code 2.

## Known Stubs

These are deliberate scaffolding stubs filled by Plan 01-03 / Phase 4 — NOT data-flow stubs blocking the project goal.

| File | Symbol | Reason | Resolved by |
|------|--------|--------|-------------|
| `src/pipeline.py` | `STAGES = []` | Plan 02 establishes the registry; Plan 03 appends script/plan/tts/render/metadata Stage instances | Plan 01-03 |
| `src/pipeline.py` | `print_dry_run_plan` placeholder text | "(no stages registered yet)" branch will not trigger once Plan 03 populates STAGES | Plan 01-03 |
| `src/pipeline.py` | `StageContext.llm` / `StageContext.tts` | Typed `Optional[object]`; Plan 03 injects the real LLMClient / TTSClient | Plan 01-03 |
| `src/cli.py` | `validate()` body | D-03: Phase 4 reserved | Phase 4 |

All stubs print a clear "not implemented" / placeholder message and exit cleanly — no silent NoOps.

## Verification Snapshot

```
$ .venv/Scripts/pytest.exe -q
........................................................................ [ 90%]
........                                                                 [100%]
80 passed in 29.62s

$ .venv/Scripts/python.exe -m src create --dry-run --quick "test topic"
PLANNED CALLS for 'test topic' (--quick=True)
  (no stages registered yet — Plan 03 wires script/plan/tts/render/metadata)
QUOTA ESTIMATE: 0 calls planned (dry-run skips real API)

$ .venv/Scripts/python.exe -m src quota
No API usage recorded today (2026-04-29).

$ grep -c "def test_" tests/test_*.py
tests/test_cache.py:14
tests/test_config.py:7
tests/test_content_scan.py:11
tests/test_ffmpeg_wrapper.py:7
tests/test_logging.py:3
tests/test_pipeline_skip.py:16
tests/test_quota_log.py:12
tests/test_slug.py:10

$ grep -c "DEFAULT_LIMITS\|gemini-2.5-pro\|gemini-2.5-flash-image\|tts-chars" src/infra/quota_log.py
6  # all four required keys present in DEFAULT_LIMITS

$ grep -c "shell=False" src/infra/ffmpeg_wrapper.py
4

$ ls tests/fixtures/silent_5s_48k_stereo.wav
tests/fixtures/silent_5s_48k_stereo.wav  (937 KB)
```

All plan-level acceptance criteria pass:
- [x] All 3 tasks committed atomically with conventional-commit prefixes
- [x] All target files exist (10 src + 1 prompt + 8 test + 1 conftest + 1 fixture)
- [x] `pytest -q` returns 0 (80 tests)
- [x] D-08 precedence test exists and passes (`test_init_overrides_env`, `test_init_overrides_env_for_required_field`, `test_env_overrides_yaml`, `test_yaml_overrides_defaults`)
- [x] Adversarial slug tests cover emoji / reserved Windows names / long input / duplicates
- [x] `assert_render_quality` validates CFR `30/1`, sample_rate `48000`, pix_fmt `yuv420p`
- [x] No real API calls made (all tests use pure functions, mocks, or local ffmpeg fixtures)

## Self-Check: PASSED

All 21 created files exist on disk and all 3 task commits exist in git history (`1c77ec3`, `688c2ce`, `a7a5770`). `pytest -q` returns 0 with 80 tests; `python -m src create --dry-run --quick "test topic"` prints `PLANNED CALLS` and exits 0; `python -m src quota` prints the no-usage message and exits 0.
