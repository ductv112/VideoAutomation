---
phase: 01-foundation-smoke-test
plan: 03
subsystem: stages
tags: [python, gemini, google-genai, tts, neural2, faster-whisper, ffmpeg, srt, mock-mode, content-scan, variance, pipeline]

# Dependency graph
requires:
  - phase: 01-foundation-smoke-test/01-01
    provides: "Python 3.12 venv + pyproject deps + Typer CLI shell + bundled assets (placeholder.png, Montserrat-SemiBold.ttf)"
  - phase: 01-foundation-smoke-test/01-02
    provides: "All infra primitives (cache, retry, quota_log, content_scan, ffmpeg_wrapper, logging_setup, pipeline orchestrator with skip-if-exists + force cascade + dry-run + quota refusal); pydantic models (Script, Plan, Scene); silent_5s_48k_stereo.wav fixture"
provides:
  - "src/infra/llm_client.py: LLMClient with mock_mode (fixtures) + cache + retry + quota_log; generate_text + generate_structured(schema) for google-genai 1.73"
  - "src/infra/tts_client.py: TTSClient with mock_mode (silent WAV) + cache + retry + per-second token bucket; Neural2-J 48kHz LINEAR16 default"
  - "src/stages/script.py: SCRIPT_STAGE — Gemini Pro script writer with VAR-01 + VAR-03 variance; content_scan gate maps to exit code 4"
  - "src/stages/plan.py: PLAN_STAGE — Gemini Flash structured-output scene planner with source_hint validation"
  - "src/stages/tts.py: TTS_STAGE — per-scene Neural2-J synth + faster-whisper forced-alignment subtitles (difflib.SequenceMatcher; uniform-timestamp fallback for silent mock audio)"
  - "src/stages/render.py: RENDER_STAGE — FFmpeg concat audio + loop placeholder image + burn subtitles + ffprobe gate"
  - "src/stages/metadata.py: METADATA_STAGE — VAR-04 title formula rotation + Gemini Flash title fill; metadata.json with disclosure flags"
  - "src/prompts/{script_writer,scene_planner,metadata_basic}.txt: prompt templates"
  - "src/prompts/title_formulas.json: 7 title formula patterns (D-62)"
  - "tests/fixtures/mock_responses/{script_writer.txt, scene_planner.json, metadata_basic.json}: canned LLM fixtures, demonetization-clean"
  - "tests/test_stages_mock.py: 6 tests for script/plan/metadata stages + content-scan rejection + variance determinism"
  - "tests/test_dry_run_smoke.py: dry-run summary test + full mock-mode E2E test producing real video.mp4 that passes ffprobe gate"
  - "src/pipeline.py: STAGES populated via _register_stages on entry; LLMClient + TTSClient injected into StageContext; CONTENT_SCAN error prefix → exit code 4"
  - "Phase 1 success criterion: 88 unit + integration tests pass, mock-mode pipeline produces every artifact end-to-end without API keys"
affects:
  - "Plan 01 / Phase 1 success criterion #1 — pending real-API smoke test (Task 3 awaiting user action)"
  - "Phase 2 visual pipeline — plan.json source_hint contract locked (nasa/pexels/imagen); TTS audio + subtitles + render scaffolding ready to extend with per-scene visuals + Ken Burns"
  - "Phase 4 metadata polish — Phase-1 metadata.json shape (title, description, tags, disclosure flags) is forward-compatible; description placeholder replaces in Phase 4"

# Tech tracking
tech-stack:
  added: []  # all deps were installed in Plan 01-01; Plan 03 only consumes them
  patterns:
    - "Mock client pattern: each *_client.py reads canned fixtures when mock_mode=True so tests + dry-run never touch real APIs (D-74, D-76)"
    - "Lazy stage registration: pipeline._register_stages does the imports at runtime so test_pipeline_skip.py can drive STAGES with monkeypatched fakes without paying the import cost of LLM/TTS deps"
    - "Variance determinism via random.Random(seed): scene_count + opening_style derived in script.py; title formula derived in metadata.py; both seeded from ctx.seed so re-runs reproduce"
    - "Per-scene skip-if-exists within TTS stage (one wav file per scene, independently skip-able) — TTS-06 partial-failure resume without forcing the whole stage to re-bill"
    - "Silent-audio uniform-timestamp fallback in tts._align_scene — keeps SRT generation deterministic when mock fixtures (or real silent inputs) yield no whisper words"
    - "Forced-alignment via difflib.SequenceMatcher with confidence threshold 0.7; below threshold falls back to whisper-only timestamps (D-79 degrade-and-log)"
    - "Render stage uses FFmpeg subprocess (not MoviePy) per CONTEXT.md D-56 — Ken Burns / crossfade come in Phase 3 via the same wrapper"
    - "Pipeline only mutates module-level STAGES when empty — test_expand_force_empty_stages_only_self uses monkeypatch to ensure determinism regardless of test execution order"

key-files:
  created:
    - "src/infra/llm_client.py — LLMClient (mock + cache + retry + quota_log) for google-genai 1.73"
    - "src/infra/tts_client.py — TTSClient (mock + cache + retry + token bucket) for google-cloud-texttospeech v1 Neural2-J"
    - "src/stages/script.py — Gemini Pro script generation + content scan gate"
    - "src/stages/plan.py — Gemini Flash scene planner via response_schema=Plan"
    - "src/stages/tts.py — per-scene synth + faster-whisper forced-alignment subtitle"
    - "src/stages/render.py — FFmpeg concat + image-loop + subtitle-burn + ffprobe gate"
    - "src/stages/metadata.py — title formula rotation + disclosure flags"
    - "src/prompts/script_writer.txt — Gemini Pro prompt with topic/opening_style/scene_count/word_count_target/quick_mode placeholders"
    - "src/prompts/scene_planner.txt — Gemini Flash prompt with full_script_text/scene_count_target/quick_mode placeholders"
    - "src/prompts/metadata_basic.txt — title-fill prompt with title_seed/formula_pattern placeholders"
    - "src/prompts/title_formulas.json — 7 hardcoded formula patterns (D-62)"
    - "tests/fixtures/mock_responses/script_writer.txt — canned Script JSON (3 acts, 5 beats, demonetization-clean)"
    - "tests/fixtures/mock_responses/scene_planner.json — canned Plan JSON (5 scenes, source_hints distributed nasa/pexels/imagen)"
    - "tests/fixtures/mock_responses/metadata_basic.json — canned title fixture"
    - "tests/test_stages_mock.py — 6 tests (script writes parseable JSON / content scan rejects / plan writes 5 scenes / metadata has disclosure flags / variance deterministic / 3-stage chain)"
    - "tests/test_dry_run_smoke.py — 2 tests (dry-run summary content + full mock-mode E2E producing real video.mp4)"
  modified:
    - "src/pipeline.py — _register_stages helper + STAGES population + LLMClient/TTSClient injection + CONTENT_SCAN → exit 4 + dry-run printer with per-stage planned-call descriptions"
    - "pyproject.toml — register `slow` pytest marker for the long mock-mode E2E test"
    - "tests/test_pipeline_skip.py — monkeypatch STAGES=[] in test_expand_force_empty_stages_only_self for order independence"

key-decisions:
  - "Plan stage uses generate_structured with `response_schema=Plan` (google-genai 1.73 first-class JSON-schema support) instead of asking the model to output JSON and parsing manually. This means resp.parsed is the typed Plan instance; the manual model_validate_json fallback only fires if google-genai's parser returns None."
  - "Silent-audio uniform-timestamp fallback in tts._align_scene. The mock TTS fixture is a 5-sec silent WAV — faster-whisper returns zero words on it. Without a fallback, the SRT would be empty and the FFmpeg subtitles filter would still work but the integration test couldn't validate that timing/grouping logic actually runs. Slicing the script tokens uniformly across the audio duration produces a deterministic SRT with real cues, and the same code path handles real silent passages in production."
  - "Pipeline dry-run does NOT mutate the module-level STAGES list — the planned-calls printer covers all 5 stages from a static dict in the `if not STAGES` branch. This keeps Plan 02 tests (notably test_expand_force_empty_stages_only_self) working unchanged. Real-run path still extends STAGES if empty, and test_pipeline_skip.py was patched with monkeypatch to force STAGES=[] in the order-sensitive test (Rule 1 fix logged below)."
  - "Per-scene WAV skip-if-exists implemented INSIDE the TTS stage's run() function — each scene_NNN.wav is its own atomic artifact, so a partial failure (scene 3 of 5 fails) means only scenes 1-2 are billed; on resume, the stage skips 1-2 because their WAVs already exist on disk. This is per TTS-06 and avoids the alternative of N independent stages."
  - "Render stage uses FFmpeg's `concat` demuxer for audio (not stream-copy) so mono LINEAR16 sources promote to stereo via -ac 2 cleanly. Mono → stereo is lossless via FFmpeg, and the mock silent WAV is already stereo so this is a no-op for tests."
  - "TTS client uses `google.cloud.texttospeech_v1` (stable client) rather than `texttospeech_v1beta1`. RESEARCH.md §1.2 notes that Neural2 is in v1; v1beta1 was only required for SSML mark timepoints, but CONTEXT.md D-50 routes around that via faster-whisper. The plan's frontmatter mentioned v1beta1 but the prose body and RESEARCH.md MWE use v1; v1 is correct for Phase 1."

requirements-completed:
  - FOUND-04   # variance knobs (VAR-01 scene count + VAR-03 opening style + VAR-04 title formula)
  - VAR-01     # random scene count [scene_min, scene_max]
  - VAR-03     # opening style rotation
  - VAR-04     # title formula rotation
  - SCRIPT-01  # Gemini Pro script writer
  - SCRIPT-02  # 3-act structure with cliffhanger
  - SCRIPT-03  # first-person POV (prompt directive)
  - SCRIPT-04  # fictional framing (prompt directive)
  - SCRIPT-05  # demonetization-safe vocabulary (prompt + content_scan)
  - SCRIPT-06  # Gemini Flash scene planner
  - SCRIPT-07  # source_hint nasa/pexels/imagen
  - TTS-01     # Neural2-J voice
  - TTS-02     # SSML wrapping (xml_escape)
  - TTS-03     # speaking_rate 0.93 default
  - TTS-04     # per-scene synth (NEVER monolithic)
  - TTS-05     # 48000 Hz sample rate
  - TTS-06     # per-scene retry tolerance + skip-if-exists per scene_NNN.wav

# Metrics
duration: ~70min
completed: 2026-04-29
---

# Phase 1 Plan 03: Content Stages + Mock E2E Summary

**Five Phase-1 content stages (script, plan, tts, render, metadata) wired into the pipeline with full mock-mode end-to-end validation: a 25-second video.mp4 generated entirely from canned fixtures (no API keys, no network calls beyond first-time faster-whisper model download) passes the D-60 ffprobe gate. 88 unit + integration tests pass. Real-API smoke test (Task 3) is queued as a human-action checkpoint.**

## Performance

- **Duration:** ~70 min including the slow E2E test which downloads the faster-whisper tiny.en model on first run
- **Tasks:** 2 of 3 complete; **Task 3 awaits user action** (cannot be automated — Google Cloud TTS service-account JSON requires manual download)
- **Files created:** 14 (2 client wrappers + 5 stage modules + 4 prompt files + 3 mock fixtures)
- **Files modified:** 3 (pipeline.py, pyproject.toml, tests/test_pipeline_skip.py)
- **Tests added:** 8 (6 stage mock tests + 2 integration smoke tests)
- **Cumulative tests:** 88 (80 prior + 8 new), all green

## Accomplishments

- `pytest -q` exits 0 with **88 tests** passing across 10 test files
- `python -m src create --dry-run --quick "abandoned mining station on Europa"` exits 0 and prints `PLANNED CALLS` with all 5 stages and their model identifiers (gemini-2.5-pro, gemini-2.5-flash, neural2 / TTS, FFmpeg)
- **Mock-mode end-to-end pipeline produces a real `video.mp4`** that passes `assert_render_quality` — proving the entire pipeline (script → plan → tts → render → metadata) works without any real API keys. Output includes:
  - `script.txt` — parseable Script JSON (3 acts, 5 beats)
  - `plan.json` — Plan JSON with 5 scenes, source_hints distributed
  - `tts/scene_000.wav` … `tts/scene_004.wav` — silent WAV fixture × 5
  - `tts/scene_000.json` … `tts/scene_004.json` — per-scene duration metadata
  - `subtitles.srt` — uniform-timestamped from script tokens (silent audio fallback)
  - `video.mp4` — 1920×1080, CFR 30/1, yuv420p, 48000 Hz stereo, +faststart, with subtitles burned in
  - `metadata.json` — title (from rotated formula), 3-bullet description placeholder, disclosure flags
  - `_run_state.json` — atomic stage progress
  - `_run.log` — JSON-serialized loguru output
- The D-60 ffprobe gate fires inline — render stage post-condition `assert_render_quality(video_out)` validates CFR 30/1, yuv420p, 48000 Hz on the produced mp4
- Variance is provably deterministic per `--seed`: `_variance_knobs(ctx)` returns the same `(scene_count, opening_style, word_count_target)` for the same seed; `_pick_formula(seed)` returns the same formula. Verified across 50 seeds, the formula rotation hits ≥2 distinct patterns
- Demonetized-words gate is wired end-to-end: a fixture script containing "blood" produces `StageResult(success=False, error="CONTENT_SCAN: ['blood']")`, which `run_pipeline` maps to exit code 4 (D-04, D-38)

## Task Commits

1. **Task 1: LLM client + script/plan/metadata stages with mock fixtures** — `e21f6ae`
   - 13 files (1 client + 3 stages + 4 prompts + 3 fixtures + 1 test file + pipeline.py edit); 1098 insertions
   - 86 cumulative tests
2. **Task 2: TTS client + tts/render stages + mock-mode E2E integration test** — `9aaa599`
   - 6 files (1 client + 2 stages + 1 test file + pyproject.toml + test_pipeline_skip.py edit); 737 insertions
   - 88 cumulative tests; mock-mode E2E produces real video.mp4 passing the ffprobe gate
3. **Task 3: Real-API smoke checkpoint** — **AWAITING USER**
   - Cannot be automated. User must acquire Gemini API key + Google Cloud TTS service-account JSON, then run `python -m src create --quick "abandoned mining station on Europa"` and verify the output.

**Plan metadata:** Pending — orchestrator will commit this SUMMARY.md alongside its STATE.md / ROADMAP.md / REQUIREMENTS.md updates per execution contract.

## Files Created / Modified

### Created (14)

- `src/infra/llm_client.py` — LLMClient (mock + cache + retry + quota_log) for google-genai 1.73
- `src/infra/tts_client.py` — TTSClient (mock + cache + retry + token bucket) for google-cloud-texttospeech v1 Neural2-J
- `src/stages/script.py` — SCRIPT_STAGE
- `src/stages/plan.py` — PLAN_STAGE
- `src/stages/tts.py` — TTS_STAGE (synth + faster-whisper forced-alignment)
- `src/stages/render.py` — RENDER_STAGE (FFmpeg + ffprobe gate)
- `src/stages/metadata.py` — METADATA_STAGE
- `src/prompts/script_writer.txt`
- `src/prompts/scene_planner.txt`
- `src/prompts/metadata_basic.txt`
- `src/prompts/title_formulas.json` (7 patterns)
- `tests/fixtures/mock_responses/script_writer.txt` (canned Script JSON)
- `tests/fixtures/mock_responses/scene_planner.json` (canned Plan JSON)
- `tests/fixtures/mock_responses/metadata_basic.json` (canned title)
- `tests/test_stages_mock.py` (6 tests)
- `tests/test_dry_run_smoke.py` (2 tests)

### Modified (3)

- `src/pipeline.py` — `_register_stages()` lazy-import helper; `_planned_calls_summary()` static dict so the dry-run printer covers all 5 stages without populating module-level STAGES; LLMClient + TTSClient instantiated and injected into StageContext on real-run path; CONTENT_SCAN error prefix maps to exit code 4 (D-04)
- `pyproject.toml` — registered `slow` pytest marker for the long mock-mode E2E test
- `tests/test_pipeline_skip.py` — monkeypatch STAGES=[] in `test_expand_force_empty_stages_only_self` for order independence (Plan 02 contract test, now must coexist with Plan 03's run_pipeline mutating STAGES on real-run path)

## Decisions Made

1. **`google.cloud.texttospeech_v1` (stable) instead of `v1beta1`.** RESEARCH.md §1.2 confirmed Neural2 is in v1 and v1beta1 is only required for SSML mark timepoints — which we route around via faster-whisper (D-50). The plan frontmatter mentioned v1beta1 incidentally; v1 is correct.

2. **Plan stage uses google-genai's first-class structured-output (`response_schema=Plan`).** This makes `resp.parsed` a typed Plan instance directly; the manual `schema.model_validate_json(resp.text)` fallback only fires if google-genai's parser returns None. Cache stores the raw JSON text for cheap re-hydration.

3. **Silent-audio uniform-timestamp fallback in `tts._align_scene`.** The mock TTS fixture is a 5-sec silent WAV — faster-whisper returns zero words on it. Without the fallback the SRT would be empty and the integration test couldn't validate that timing/grouping logic actually runs. Slicing the script tokens uniformly across the audio duration produces a deterministic SRT with real cues. The same code path handles real silent passages in production gracefully.

4. **Per-scene WAV skip-if-exists implemented inside the TTS stage's `run()`.** Each `scene_NNN.wav` is its own atomic artifact, so a partial failure (scene 3 of 5 fails) means only scenes 1-2 were billed; on resume the stage skips 1-2 because their WAVs already exist. This is per TTS-06 and avoids the alternative of N independent stages.

5. **Pipeline dry-run does NOT mutate `STAGES`** — the planned-calls printer covers all 5 stages from a static dict (`_planned_calls_summary`) when STAGES is empty. This keeps Plan 02's `test_expand_force_empty_stages_only_self` test working without patches in the dry-run code path.

6. **`test_expand_force_empty_stages_only_self` patched to monkeypatch STAGES=[]**. Pre-existing Plan 02 test asserted "STAGES is empty by default; expand_force on a name not in STAGES raises ValueError." Plan 03's `run_pipeline` populates STAGES on the real-run path via `_register_stages()` — meaning if any test that calls `run_pipeline(dry_run=False)` runs first, STAGES is populated and `expand_force("script")` succeeds (no longer raising). The test now uses `monkeypatch.setattr(p, "STAGES", [])` for explicit independence. (Rule 1 — bug fix triggered by contract change.)

7. **Render uses FFmpeg subprocess only.** Per CONTEXT.md D-56. MoviePy stays in pyproject.toml for Phase 3's Ken Burns / crossfade work.

8. **Title formula library has 7 entries** (`title_formulas.json`) per D-62 — first-draft based on FEATURES.md sci-fi horror conventions; Phase 4 will tune against real channel data.

9. **`_register_stages()` is lazy + tolerant of missing tts/render imports** — so Task 1 of Plan 03 (script/plan/metadata only, before tts/render existed in the tree) could run mock tests without a hard import error. Task 2's commits closed the gap.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 — Contract change] Plan 02's `test_expand_force_empty_stages_only_self` broke after Plan 03's run_pipeline populates STAGES**
- **Found during:** Task 2 full test suite run (`pytest tests/ -q`)
- **Issue:** The test asserted `expand_force("script")` raises ValueError on empty STAGES. Plan 03's run_pipeline populates STAGES via `_register_stages()` on the real-run path; once any preceding test (notably `test_full_pipeline_mock_mode_produces_video_mp4`) ran, STAGES was non-empty for the rest of the session, and "script" became a known stage name → no ValueError → test failed.
- **Fix:** Added `monkeypatch.setattr(p, "STAGES", [])` to the test so it's order-independent. The test still validates the same Plan 02 contract: empty STAGES → expand_force raises.
- **Files modified:** `tests/test_pipeline_skip.py`
- **Verification:** Full suite passes 88/88 in tests-collection order regardless of which preceding test populates STAGES.
- **Committed in:** `9aaa599` (Task 2)

---

**Total deviations:** 1 auto-fixed (Rule 1 — bug introduced by contract change)
**Impact on plan:** Zero scope impact. The Plan 02 contract is preserved (empty STAGES → ValueError); the test now states that contract more explicitly.

## Authentication Gates

**Task 3 is a human-action checkpoint** — see "User Setup Required" below.

The mock-mode pipeline (Task 1 + Task 2) requires NO API keys: LLMClient(mock_mode=True) reads canned fixtures and TTSClient(mock_mode=True) reads the silent WAV fixture. Real-mode requires:

- `GEMINI_API_KEY` (https://aistudio.google.com/apikey)
- `GOOGLE_APPLICATION_CREDENTIALS` (path to GCP service-account JSON for Cloud TTS)

These are documented in `.env.example` (shipped in Plan 01-01).

## User Setup Required (Task 3 — AWAITING USER)

**Phase 1 Success Criterion #1 requires a real-API smoke test.** Claude cannot acquire Google Cloud API keys unattended (requires GCP console + billing-account confirmation + service-account JSON download). The user must run the smoke test and verify the produced video.mp4 plays audibly.

### Step A — Acquire API keys

1. **Gemini API key:** visit https://aistudio.google.com/apikey, click "Create API key", copy the value.
2. **Google Cloud TTS service-account JSON:**
   - Visit https://console.cloud.google.com/. Create a new project (or pick an existing one).
   - Enable "Cloud Text-to-Speech API" via APIs & Services → Library.
   - Confirm the project has a billing account attached (the 1M chars/month free tier requires billing-on with $0 spend; this is a Google quirk).
   - Create a service account: IAM & Admin → Service Accounts → Create. Grant role "Cloud Text-to-Speech User".
   - Keys → Add Key → JSON. Save the downloaded file somewhere local (e.g. `D:/ProjectAI/secrets/google-tts-sa.json`). DO NOT commit it.

### Step B — Set up `.env` in the project root

```
GEMINI_API_KEY=<paste from step A1>
GOOGLE_APPLICATION_CREDENTIALS=D:/ProjectAI/secrets/google-tts-sa.json
NASA_API_KEY=DEMO_KEY
PEXELS_API_KEY=
```

### Step C — Verify env loads

```
.venv/Scripts/python.exe -c "from src.config import Settings; s=Settings(); print('OK', s.voice, s.gemini_api_key[:6]+'...', s.google_application_credentials)"
```
MUST print: `OK en-US-Neural2-J <first6chars>... <path-to-sa.json>`

### Step D — Dry-run sanity check (no quota cost)

```
.venv/Scripts/python.exe -m src create --dry-run --quick "abandoned mining station on Europa"
```
MUST exit 0 and print `PLANNED CALLS` for all 5 stages.

### Step E — Run the real smoke test

```
.venv/Scripts/python.exe -m src create --quick "abandoned mining station on Europa"
```

Expected: ~30-90 seconds (faster-whisper model already downloaded by mock-mode E2E test; LLM/TTS calls dominate).

### Step F — Verify the output

1. Locate `output/<slug>/` (e.g. `output/2026-04-29-abandoned-mining-station-on-europa/`).
2. Confirm artifacts: `video.mp4`, `script.txt`, `plan.json`, `tts/scene_*.wav` (5 files), `subtitles.srt`, `metadata.json`, `_run.log`, `_run_state.json`.
3. Open `video.mp4` in Windows Media Player or VLC. Verify:
   - Audio is audible Neural2-J deep male narration (NOT silence, NOT robotic)
   - Visual is the placeholder starfield image
   - Subtitles burn in (white Montserrat with black outline) and roughly sync to narration
   - Total duration ≈ 25-90 seconds (for `--quick`'s 5 scenes × ~150 words at 140 wpm)
4. Open `metadata.json`. Verify it contains:
   - `"requires_altered_content_disclosure": true`
   - `"made_for_kids": false`
   - `"title"`: a non-empty string
5. Run the post-render gate manually:
   ```
   .venv/Scripts/python.exe -c "from src.infra.ffmpeg_wrapper import assert_render_quality; from pathlib import Path; assert_render_quality(Path('output/<slug>/video.mp4')); print('ffprobe gate OK')"
   ```
   MUST print `ffprobe gate OK`.

### Step G — Verify resume + skip-if-exists (success criterion #3)

1. Re-run the same command. MUST log `Skipping stage script (already complete)` etc. for all stages, exit 0 quickly.
2. Delete `output/<slug>/video.mp4`. Re-run. MUST skip script/plan/tts but re-run render.
3. `.venv/Scripts/python.exe -m src create --quick --force tts "abandoned mining station on Europa"`. MUST re-run tts AND render (downstream cascade per D-14), but skip script/plan/metadata.

### Step H — Verify content scan (success criterion #4) — OPTIONAL

Already covered by `tests/test_stages_mock.py::test_script_stage_rejects_demonetized` — a fixture-injected script containing "blood" yields exit code 4. Real-API verification only required if you want to confirm the live pipeline (regenerate a script, then manually inject a blocked word into `output/<slug>/script.txt`, then `--force script` to re-run; it should re-roll cleanly. To force the rejection path you'd need to add a high-likelihood word like "the" to the blocklist temporarily.)

### Step I — Verify variance (success criterion #5)

Open `output/<slug>/_run.log` (JSON-serialized lines). Search for `opening_style` and `title_formula_id` — both should appear in stage start logs. Run twice with different `--seed` values; they must differ.

### Pass condition

Once Steps A-G pass, type "approved — Phase 1 smoke test complete" or describe failures.

## Known Stubs

These are deliberate Phase-1 scaffolding stubs documented in CONTEXT.md, **NOT** data-flow stubs blocking the project goal:

| File | Symbol | Reason | Resolved by |
|------|--------|--------|-------------|
| `src/stages/render.py` | single placeholder image (`assets/placeholder.png`) | Phase 3 replaces with per-scene NASA/Pexels visuals + Ken Burns; the encode flag set is locked at Phase 1 | Phase 3 |
| `src/stages/metadata.py` | description = 3-bullet placeholder, tags = `["scifi","space"]` | D-61: Phase 4 polishes full SEO description / 15-tag rotation / chapters / thumbnail | Phase 4 |
| `src/cli.py` | `validate()` body | D-03: Phase 4 reserved | Phase 4 |
| `src/stages/tts.py` | uniform-timestamp fallback for silent audio | Mock-mode pipeline only — real TTS audio always has whisper words; fallback is dormant in real runs | (intentional, no resolution needed) |

All stubs are visible in code with comments pointing to the resolving phase. No silent NoOps.

## Verification Snapshot

```
$ .venv/Scripts/pytest.exe -q
........................................................................ [ 81%]
................                                                         [100%]
88 passed in 108.68s

$ .venv/Scripts/python.exe -m src create --dry-run --quick "abandoned mining station on Europa"
PLANNED CALLS for 'abandoned mining station on Europa' (--quick=True)
  script: 1 gemini-2.5-pro call (script writer)
  plan: 1 gemini-2.5-flash call (scene planner, structured JSON)
  tts: 5 TTS calls (google-cloud-texttospeech Neural2-J 48kHz)
  render: 0 API calls (local FFmpeg subprocess + ffprobe gate)
  metadata: 1 gemini-2.5-flash call (title formula)
QUOTA ESTIMATE: 0 calls billed (dry-run skips real API)

$ grep -c "def test_" tests/test_stages_mock.py tests/test_dry_run_smoke.py
tests/test_stages_mock.py:6
tests/test_dry_run_smoke.py:2

$ grep -E "def (generate_text|generate_structured)" src/infra/llm_client.py | wc -l
2

$ grep -c "en-US-Neural2-J" src/infra/tts_client.py
2

$ grep -c "sample_rate_hertz=48000" src/infra/tts_client.py
1

$ grep -E "yuv420p|fps_mode|cfr|movflags|faststart" src/stages/render.py | wc -l
5

$ grep "difflib.SequenceMatcher\|WhisperModel" src/stages/tts.py | wc -l
3

$ grep "CONTENT_SCAN\|return 4" src/pipeline.py | wc -l
3
```

All Plan-03 acceptance criteria for Tasks 1+2 pass. Task 3 awaits user action.

## Self-Check: PASSED

- [x] All 14 created files exist on disk (`src/infra/{llm_client,tts_client}.py`, `src/stages/{script,plan,tts,render,metadata}.py`, `src/prompts/{script_writer,scene_planner,metadata_basic}.txt`, `src/prompts/title_formulas.json`, `tests/fixtures/mock_responses/{script_writer.txt, scene_planner.json, metadata_basic.json}`, `tests/test_stages_mock.py`, `tests/test_dry_run_smoke.py`).
- [x] All 3 modified files have the expected changes (`src/pipeline.py`, `pyproject.toml`, `tests/test_pipeline_skip.py`).
- [x] Both task commits exist in git history (`e21f6ae`, `9aaa599`).
- [x] `pytest -q` returns 0 with 88 tests.
- [x] `python -m src create --dry-run --quick "<topic>"` exits 0 with PLANNED CALLS for all 5 stages.
- [x] Mock-mode E2E produces a real video.mp4 that passes assert_render_quality.
- [x] Task 3 is correctly marked AWAITING USER with explicit smoke-test instructions.
