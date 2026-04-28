# Phase 1: Foundation + Smoke Test - Context

**Gathered:** 2026-04-28
**Status:** Ready for planning
**Mode:** Auto-generated (`--auto` — Claude picked recommended defaults)

<domain>
## Phase Boundary

Prove the file-based skip-if-exists pipeline end-to-end by producing a watchable 60-second video from a single topic seed. This phase delivers:

1. **CLI scaffold** (`python -m src create "topic"`) with `--quick`, `--dry-run`, `--resume`, `--force <stage>` flags
2. **Stage runner** with file-based skip-if-exists (artifacts in `output/<slug>/`)
3. **Infrastructure primitives**: layered config, content-addressed cache, retry wrapper, persistent quota log, per-video log, Windows-safe slug derivation
4. **Variance knobs scaffolded**: random scene count (100-150), opening style toggle, title formula rotation
5. **First content stages**: Script (Gemini Pro), Plan (Gemini Flash), TTS (Neural2-J), minimal Render (1 placeholder image), basic Metadata
6. **Subtitle generation** via faster-whisper forced-alignment of TTS output
7. **Demonetized-words content scan** to reject gore-laden scripts before TTS billing

The phase ends when `python -m src create --quick "abandoned mining station on Europa"` produces a 60-second `output/<slug>/video.mp4` with audible Neural2-J narration, forced-aligned burned-in subtitles, and a complete `metadata.json` with `requires_altered_content_disclosure: true`.

**NOT in scope for this phase** (locked to later phases):
- Real visual sourcing (NASA/Pexels/Imagen) — Phase 2
- Audio mix with BGM ducking — Phase 2
- Ken Burns effect, crossfade, full-length render — Phase 3
- Thumbnail generation, full metadata polish, `--validate` checklist — Phase 4

</domain>

<decisions>
## Implementation Decisions

### CLI Structure (auto: Typer with single `create` subcommand)
- **D-01**: Single subcommand `python -m src create "<topic>"` (Typer)
- **D-02**: Flags on `create`: `--quick` (60s test), `--dry-run` (no API calls, print plan + quota estimate), `--resume` (skip already-completed stages), `--force <stage>` (re-run named stage), `--from-stage <n>` (continue from stage)
- **D-03**: Subcommand `python -m src validate <slug>` reserved for Phase 4 (define entry point now, body deferred)
- **D-04**: Exit codes: 0 = success, 1 = pipeline error, 2 = config/setup error, 3 = quota refusal, 4 = content-scan rejection

### Project Layout (auto: as recommended in research/ARCHITECTURE.md)
- **D-05**: Module layout:
  ```
  src/
    __init__.py
    __main__.py            # python -m src entry
    cli.py                 # Typer CLI
    pipeline.py            # stage orchestrator
    config.py              # pydantic-settings
    slug.py                # Windows-safe slug
    models.py              # pydantic data models (Scene, Script, Plan)
    stages/
      __init__.py
      script.py            # Gemini Pro script writer
      plan.py              # Gemini Flash scene planner
      tts.py               # Google Cloud TTS Neural2-J + forced-alignment
      render.py            # Minimal 1-image render (placeholder for Phase 3)
      metadata.py          # Basic title/tags (full polish in Phase 4)
    infra/
      __init__.py
      llm_client.py        # google-genai wrapper
      tts_client.py        # google-cloud-texttospeech wrapper
      ffmpeg_wrapper.py    # subprocess wrapper
      cache.py             # diskcache content-addressed
      retry.py             # tenacity decorator
      quota_log.py         # JSONL persistent quota tracking
      content_scan.py      # demonetized-words scan
    prompts/
      script_writer.txt    # Gemini Pro prompt template
      scene_planner.txt    # Gemini Flash prompt template
      metadata_basic.txt   # Phase 1 minimal metadata prompt
  tests/
    test_slug.py
    test_config.py
    test_cache.py
    test_quota_log.py
  pyproject.toml
  config.yaml              # default settings
  .env.example             # API keys template
  README.md
  ```
- **D-06**: Code style: Type hints everywhere; pydantic models for all stage I/O; pure functions where possible; async only where needed (file I/O is sync, API calls are async via httpx where sensible)
- **D-07**: Python target: 3.11 or 3.12 (NOT 3.13 — MoviePy 2.x classifiers don't list it)

### Configuration Layering (auto: pydantic-settings standard)
- **D-08**: Priority (highest to lowest): CLI args → environment variables → `config.yaml` → `.env` → pydantic-settings defaults
- **D-09**: API keys ONLY in `.env` (never in `config.yaml`): `GEMINI_API_KEY`, `GOOGLE_APPLICATION_CREDENTIALS` (path to TTS service account JSON), `NASA_API_KEY`, `PEXELS_API_KEY`
- **D-10**: `config.yaml` schema includes: `voice` (default: en-US-Neural2-J), `speaking_rate` (default: 0.93), `quick_duration_sec` (default: 60), `target_duration_sec` (default: 1500), `output_dir` (default: ./output), `cache_dir` (default: ./cache), `quota_warn_threshold` (default: 0.80), variance ranges
- **D-11**: First run: if `.env` missing critical keys, exit code 2 with helpful message pointing to `.env.example`

### Stage Runner & Skip-If-Exists (auto: file-based per-stage manifest)
- **D-12**: Each stage produces named artifacts in `output/<slug>/`:
  - `script.txt` (script stage output)
  - `plan.json` (scene plan with timing)
  - `tts/scene_NNN.wav` + `tts/scene_NNN.json` (per-scene audio + metadata)
  - `subtitles.srt` (forced-aligned)
  - `_temp_clips/scene_NNN.mp4` (Phase 3 — but `_temp_clips/` dir created in Phase 1 for placeholder render)
  - `video.mp4` (final)
  - `metadata.json` (title/desc/tags)
  - `_run.log` (loguru log)
  - `_run_state.json` (which stages completed, timestamp, hash of inputs)
- **D-13**: Skip rule: a stage skips if `_run_state.json` records it complete AND its output artifacts exist AND inputs hash unchanged
- **D-14**: `--force <stage>` invalidates that stage's record AND all downstream stages (forces re-run of dependents)
- **D-15**: `--resume` is implicit when output dir exists; `--force` overrides skip-if-exists

### Cache Strategy (auto: diskcache content-addressed)
- **D-16**: Cache key: `sha256(prompt + model_name + model_version + temperature + seed + stage_name)` truncated to 16 chars
- **D-17**: Cache lives in `./cache/` (separate from `./output/`) — global across runs
- **D-18**: Cache TTL: 30 days (configurable). Manual invalidation via `python -m src cache clear`
- **D-19**: TTS audio cached by `sha256(text + voice + speaking_rate)` — keyed independently from LLM cache

### Retry & Rate Limiting (auto: tenacity exp backoff)
- **D-20**: Retry only on `429` and `5xx`. NOT on `400/401/403` (these are bugs, not transient)
- **D-21**: Backoff: exponential, base 1s, max 60s, max attempts 5
- **D-22**: Token-bucket rate limiter for Gemini Pro (5 RPM safe-rate target, below 25 RPD ceiling)
- **D-23**: Token-bucket for Gemini Flash (15 RPM target)
- **D-24**: TTS has its own per-second limiter (default: 5/sec)

### Quota Tracking (auto: JSONL append-only log)
- **D-25**: `output/.quota.jsonl` (project-wide, not per-video) appends one line per API call
- **D-26**: Each line: `{ts, model, stage, video_slug, tokens_in, tokens_out, chars, success, error_code}`
- **D-27**: Pre-flight check: sum today's usage by model. If any model > 80% of daily free-tier limit (configurable), refuse pipeline start with exit code 3 unless `--ignore-quota` passed
- **D-28**: `python -m src quota` subcommand shows today's usage (defined now, body trivial)

### Variance Knobs (auto: random within ranges, deterministic per run via seed)
- **D-29**: VAR-01 — Scene count uniformly sampled from `[scene_min=100, scene_max=150]` per run (--quick uses fixed 5 scenes)
- **D-30**: VAR-03 — Opening style uniformly sampled from `["cold_open", "teaser", "question_hook"]` per run; passed to script writer prompt as variable
- **D-31**: VAR-04 — Title formula uniformly sampled from 7 patterns per run; passed to metadata prompt
- **D-32**: VAR-02 (BGM rotation) and VAR-05 (diversity audit) deferred to Phase 2 / Phase 4
- **D-33**: Optional `--seed N` flag for reproducibility (debugging); default seed from `time_ns()`

### Script Generation (auto: Gemini 2.5 Pro with strict prompt template)
- **D-34**: Model: `gemini-2.5-pro` (free 25 RPD)
- **D-35**: Output JSON schema (validated by pydantic): `{title_seed, hook_style, acts: [{title, beats: [{text, scene_hint}]}], cliffhanger}`
- **D-36**: Prompt enforces: 3,400-3,800 words, 3-act structure, mid-roll cliffhanger ~12-13 min, first-person POV, fictional framing, demonetization-safe vocabulary
- **D-37**: `--quick` mode produces 5-scene ~150-word miniature with same structure (so smoke test exercises all stages)
- **D-38**: Demonetized-words scan runs AFTER script generation, BEFORE TTS billing. If failure, exit code 4 with the offending words listed.

### Scene Planning (auto: Gemini 2.5 Flash with structured output)
- **D-39**: Model: `gemini-2.5-flash`
- **D-40**: Input: full script text + scene count target
- **D-41**: Output JSON schema: `{scenes: [{idx, text, image_prompt, mood, duration_sec_estimate, source_hint}]}`
- **D-42**: `source_hint` values: `nasa` (most space scenes), `pexels` (B-roll, transitions), `imagen` (specific custom scenes — humans, alien artifacts)
- **D-43**: `duration_sec_estimate` derived from word count at 140 wpm — actual duration determined by TTS in Phase 1 (TTS-as-truth)

### TTS (auto: Neural2-J per-scene synthesis)
- **D-44**: Voice: `en-US-Neural2-J` (deep male, full SSML support)
- **D-45**: Speaking rate: 0.93 (configurable)
- **D-46**: Per-scene synthesis (NEVER monolithic) — each scene gets its own `.wav` + per-scene retry
- **D-47**: SSML: wrap each scene in `<speak>...</speak>`; insert `<break time="500ms"/>` between sentences (every 3-5 sentences)
- **D-48**: Sample rate: 48000 Hz stereo (force via `audioConfig.sampleRateHertz: 48000`)
- **D-49**: Each scene's actual audio duration measured via FFprobe and written to `tts/scene_NNN.json` — this becomes the canonical scene timing for downstream stages

### Subtitles (auto: faster-whisper forced-alignment)
- **D-50**: Library: `faster-whisper` (NOT openai-whisper, NOT whisper.cpp)
- **D-51**: Model: `tiny.en` for `--quick` runs, `base.en` for production runs (configurable)
- **D-52**: Compute type: `int8` (CPU-friendly)
- **D-53**: Approach: transcribe-and-align — transcribe TTS audio, then align tokens against original script via difflib for highest accuracy. Fall back to raw transcription if alignment confidence low.
- **D-54**: Output: `subtitles.srt` (single file for full video — concat per-scene SRTs)

### Render (Phase 1 minimal — Phase 3 upgrades this)
- **D-55**: Phase 1 render = single placeholder image (shipped in `assets/placeholder.png`, e.g., starfield) + concat audio + burn subtitles
- **D-56**: FFmpeg subprocess via `infra/ffmpeg_wrapper.py`
- **D-57**: Output: 1920x1080, 30fps, MP4 with `libx264 -pix_fmt yuv420p -movflags +faststart` (full encode flags from RENDER-07 — establish them now)
- **D-58**: Force CFR via `-fps_mode cfr -r 30`; force 48000 Hz audio
- **D-59**: Burn subtitles via FFmpeg `subtitles=` filter using `assets/fonts/Montserrat-SemiBold.ttf` (shipped)
- **D-60**: Post-render `ffprobe` validation gate (asserts `r_frame_rate == 30/1`, `sample_rate == 48000`, `pix_fmt == yuv420p`) — implemented in Phase 1, used by all phases

### Metadata (Phase 1 minimal — Phase 4 upgrades this)
- **D-61**: Phase 1 generates: `title` (single Gemini Flash call from rotated formula), `description` (3-bullet placeholder), `tags` (placeholder ["scifi", "space"]), `requires_altered_content_disclosure: true`, `made_for_kids: false`
- **D-62**: Title formula library hardcoded in `src/prompts/title_formulas.json` (7 patterns)
- **D-63**: Full description / chapters / 15-tag SEO / thumbnail in Phase 4

### Logging (auto: loguru with structured fields)
- **D-64**: Per-video log at `output/<slug>/_run.log` (loguru sink)
- **D-65**: Console log: INFO level, with rich progress bars per stage
- **D-66**: File log: DEBUG level, JSON-serialized for grepability
- **D-67**: Each stage start/end logged with duration; each API call logged with model, tokens, duration; each cache hit/miss logged

### Slug Derivation (auto: python-slugify with adversarial-input tests)
- **D-68**: Library: `python-slugify`
- **D-69**: Algorithm: lowercase ASCII, replace non-ASCII via unicode normalization, replace whitespace+special with `-`, collapse repeated `-`, max 60 chars, prefix with date `YYYY-MM-DD-` for natural ordering
- **D-70**: Reject Windows reserved names (`con`, `aux`, `nul`, `prn`, `com1-9`, `lpt1-9`) — append numeric suffix
- **D-71**: Tests cover: emoji input, all-special-chars input, very long input, Windows reserved name input, duplicate slugs (auto-append `-2`, `-3`)

### Test Strategy (auto: pytest, target Phase 1 components only)
- **D-72**: pytest with no extra plugins for Phase 1
- **D-73**: Unit tests for `slug.py`, `cache.py`, `quota_log.py`, `content_scan.py`, `config.py`
- **D-74**: One integration smoke test: `--dry-run --quick` produces expected planned-API-call summary without invoking real APIs (mocked clients)
- **D-75**: NO end-to-end test of `--quick` against real APIs in Phase 1 — that's manual smoke verification (run it, watch the output)
- **D-76**: TTS / LLM clients have a `mock_mode` config that returns canned fixtures (used by tests + `--dry-run`)

### Error Handling Philosophy (auto: fail-fast except for cached + retry-able)
- **D-77**: Hard-fail on: missing API keys, missing FFmpeg, malformed config, content-scan rejection, ffprobe gate failure
- **D-78**: Retry+continue on: 429, 5xx (per D-20), TTS per-scene transient failure
- **D-79**: Degrade-and-log on: subtitle alignment confidence < 0.7 (warn, write best-effort SRT, continue)
- **D-80**: NEVER swallow exceptions silently — every except logs at WARNING+ and either re-raises or returns a typed Result

### Claude's Discretion
- Exact JSON schemas for `plan.json`, `script.txt` metadata header, `_run_state.json` — Claude designs based on D-12, D-35, D-41 needs.
- Exact prompt wording for script writer / scene planner / title formula prompts — Claude drafts based on FEATURES.md cold-open hook + 3-act + fictional framing constraints.
- Internal helper function organization within each module.
- Specific exception classes (e.g., `QuotaExceededError`, `ContentScanRejectedError`) — Claude designs.
- Exact rich.progress styling.
- Specific demonetized-words list contents — Claude drafts conservative starter list (~30 words) based on YouTube demonetization-safe writing guides.
- Title formula library wording — Claude drafts 7 formulas based on FEATURES.md sci-fi horror examples.

### Folded Todos
None — no pending todos in repo.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project context
- `.planning/PROJECT.md` — Project vision, core value, constraints, key decisions
- `.planning/REQUIREMENTS.md` — All 59 v1 requirements with REQ-IDs
- `.planning/ROADMAP.md` — 4-phase structure, success criteria per phase
- `.planning/STATE.md` — Project memory and progress

### Research (locked decisions)
- `.planning/research/SUMMARY.md` — Synthesis: stack, table stakes, strategic risks, conflicts resolved (TTS voice → Neural2-J; image → Nano Banana ≤10/video; subtitles → faster-whisper)
- `.planning/research/STACK.md` — Specific package versions, install commands, anti-patterns
- `.planning/research/ARCHITECTURE.md` — File-based pipeline pattern, two-pass render, parallel fork TTS+Visuals
- `.planning/research/FEATURES.md` — Industry-locked numbers (140 wpm, LUFS levels, subtitle specs, title formulas)
- `.planning/research/PITFALLS.md` — 22 pitfalls with phase mapping (foundation: skip-if-exists, slug safety, quota log, retry; content: demonetized-words scan, fictional framing)

### External (referenced from research)
- google-genai SDK migration guide: https://ai.google.dev/gemini-api/docs/migrate
- Google Cloud TTS Neural2 docs: https://cloud.google.com/text-to-speech/docs/voices
- pydantic-settings layered config: https://docs.pydantic.dev/latest/concepts/pydantic_settings/
- diskcache: https://grantjenks.com/docs/diskcache/
- tenacity: https://github.com/jd/tenacity

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
None — greenfield project. Phase 1 establishes all primitives.

### Established Patterns
None yet. This phase establishes them: file-based stage artifacts, content-addressed cache, retry decorator, quota log, structured logging.

### Integration Points
- `python -m src` entry point: `src/__main__.py` calls `cli.app()`
- Stage interface (defined here, used by all later phases): `def run(slug: str, ctx: PipelineContext) -> StageResult`
- All stages receive same `PipelineContext` (paths, config, cache, quota_log, logger)

</code_context>

<specifics>
## Specific Ideas

- **Smoke test target topic** for hand-testing: `"abandoned mining station on Europa"` (used in Phase 1 success criterion)
- **Placeholder image** for Phase 1: a 1920x1080 PNG of a distant starfield (find a public-domain NASA image and ship as `assets/placeholder.png`); irrelevant to content but proves the pipeline
- **Default fonts** to ship in `assets/fonts/`:
  - Montserrat-SemiBold.ttf (subtitles, per FEATURES.md)
  - Anton-Regular.ttf (Phase 4 thumbnail, but ship now to avoid surprise)
- **Demonetized-words starter list:** Based on YouTube advertiser-friendly guidelines, conservative ~30 words covering graphic violence, slurs, suicide language. Easy to extend in Phase 4 with more nuance.

</specifics>

<deferred>
## Deferred Ideas

- **Title formula curation** — Phase 4 reviews real YouTube channel titles and tunes the 7 formulas; Phase 1 ships first-draft formulas
- **Demonetized-words sophistication** — Phase 4 considers context (e.g., "kill" in "kill the engines" is fine but "kill him" is risky); Phase 1 is exact-match conservative
- **Mock TTS fixture audio quality** — Phase 1 uses 5-second silent WAV stub; if dev iteration speed becomes a pain, generate cached real fixtures later
- **`python -m src list`** subcommand to enumerate `output/` entries — nice-to-have, deferred
- **Cache GC** — diskcache has built-in eviction; manual GC subcommand deferred to Phase 4 if needed
- **--analyze CLI flag** to dump quota/cache stats per video — deferred

</deferred>

---

*Phase: 01-foundation-smoke-test*
*Context gathered: 2026-04-28*
