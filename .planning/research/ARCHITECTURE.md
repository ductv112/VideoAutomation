# Architecture Research

**Domain:** AI YouTube video production pipeline (long-form, faceless, Ken Burns + voiceover)
**Researched:** 2026-04-28
**Confidence:** HIGH

## Executive Summary

The pipeline is a **linear DAG of file-producing stages** with one parallel fork (asset acquisition) and one strict join (render). It is NOT a streaming/realtime system — it is a **batch artifact pipeline** where each stage reads files from `output/<slug>/` and writes new files there. This file-based design is the keystone decision: it enables resumability, debuggability, and trivial parallelism without any orchestrator framework.

**Single most important architectural choice:** every stage's output is a deterministic file path. If `script.json` exists and is valid, skip script generation. This single rule gives us free retry, free resume-after-crash, free incremental development, and free isolation testing — without writing a workflow engine.

## Standard Architecture

### System Overview

```
┌──────────────────────────────────────────────────────────────────────┐
│                        ENTRY (CLI)                                   │
│             python -m src create "topic seed"                        │
│                            │                                         │
│                            ▼                                         │
│                  ┌──────────────────┐                                │
│                  │  Orchestrator    │  (src/pipeline.py)             │
│                  │  - Slug deriver  │                                │
│                  │  - Stage runner  │                                │
│                  │  - Skip-if-exists│                                │
│                  └────────┬─────────┘                                │
└───────────────────────────┼──────────────────────────────────────────┘
                            │
        ┌───────────────────┴────────────────────┐
        │                                        │
        ▼                                        ▼
┌──────────────────┐                  ┌──────────────────────┐
│  STAGE LAYER     │                  │   INFRA LAYER        │
│  (src/stages/)   │ ◄── uses ──────  │   (src/infra/)       │
│                  │                  │  - llm_client.py     │
│  1. script.py    │                  │  - tts_client.py     │
│  2. plan.py      │                  │  - imagen_client.py  │
│  3. tts.py     ──┼──┐ parallel ┌──  │  - nasa_client.py    │
│  4. visuals.py ──┼──┘ pair    └──  │  - pexels_client.py  │
│  5. render.py    │                  │  - ffmpeg_wrapper.py │
│  6. metadata.py  │                  │  - cache.py          │
│  7. thumbnail.py │                  │  - retry.py          │
└────────┬─────────┘                  └──────────┬───────────┘
         │                                       │
         ▼                                       ▼
┌──────────────────────────────────────────────────────────────────────┐
│                    ARTIFACT LAYER (filesystem)                       │
│  output/<slug>/                                                      │
│  ├── script.json          (script.py output)                         │
│  ├── plan.json            (plan.py output: scenes + prompts)         │
│  ├── audio/                                                          │
│  │   ├── narration.mp3    (tts.py output)                            │
│  │   └── timings.json     (word + scene timings)                     │
│  ├── images/                                                         │
│  │   ├── scene_001.jpg    (visuals.py output)                        │
│  │   └── scene_002.jpg                                               │
│  ├── subtitles.srt        (render.py intermediate)                   │
│  ├── video.mp4            (render.py output)                         │
│  ├── metadata.json        (metadata.py output)                       │
│  ├── thumbnail.png        (thumbnail.py output)                      │
│  └── _cache/              (per-video cache, optional)                │
│                                                                      │
│  cache/                   (cross-video cache, persistent)            │
│  ├── llm/                 (gemini responses, hashed by prompt)       │
│  ├── tts/                 (tts audio, hashed by text+voice)          │
│  ├── nasa/                (NASA API search results, by query)        │
│  └── imagen/              (imagen results, by prompt)                │
└──────────────────────────────────────────────────────────────────────┘
```

### Component Responsibilities

| Component | Responsibility | Typical Implementation |
|-----------|----------------|------------------------|
| `src/__main__.py` | CLI entry, argparse/click parsing, dispatch to pipeline | Click + `python -m src create "..."` |
| `src/pipeline.py` | Orchestrate stages, manage slug, skip-if-exists, error handling | Plain Python — list of stage callables |
| `src/config.py` | Layered config: defaults → config.yaml → CLI → env | pydantic-settings BaseSettings |
| `src/stages/script.py` | Topic seed → 3500-4000 word horror sci-fi script | Gemini API call, prompt template |
| `src/stages/plan.py` | Script → 100-150 timed scenes with image prompts + mood tags | Gemini structured output (JSON mode) |
| `src/stages/tts.py` | Script → narration MP3 + word/scene timings | google-cloud-texttospeech (Studio voice), per-scene synthesis |
| `src/stages/visuals.py` | Plan → one image per scene (NASA → Pexels → Imagen fallback chain) | 3-tier sourcing strategy with cache |
| `src/stages/render.py` | Audio + images + plan → final 1920x1080 MP4 with Ken Burns, BGM, subtitles | MoviePy + FFmpeg, scene-by-scene composition |
| `src/stages/metadata.py` | Script → title, description, tags JSON | Gemini call with metadata-specific prompt |
| `src/stages/thumbnail.py` | Title + topic → 1280x720 PNG with text overlay | Imagen + PIL/Pillow text composite |
| `src/infra/llm_client.py` | Gemini wrapper with retry, rate-limit, cache | google-generativeai + tenacity + diskcache |
| `src/infra/cache.py` | Content-addressed cache for API responses | diskcache, key = hash(prompt+model+params) |
| `src/infra/retry.py` | Decorators for retry policies per API | tenacity wait_exponential |
| `src/infra/ffmpeg_wrapper.py` | Probe durations, encode subtitle burn-in, audio mix | subprocess to ffmpeg (don't fight MoviePy on audio mix) |

## Recommended Project Structure

```
ToolViewYoutube/
├── src/
│   ├── __init__.py
│   ├── __main__.py              # `python -m src create "topic"` entry
│   ├── cli.py                   # click commands (create, render-only, smoke-test)
│   ├── pipeline.py              # Stage orchestrator (linear DAG with parallel fork)
│   ├── config.py                # pydantic-settings layered config
│   ├── slug.py                  # Title → folder name (python-slugify)
│   ├── models.py                # Pydantic models: Script, Plan, Scene, TimingMap
│   ├── stages/                  # Each stage is a pure function: (config, slug) → artifact path
│   │   ├── __init__.py
│   │   ├── script.py            # generate_script(seed) → output/<slug>/script.json
│   │   ├── plan.py              # build_plan(script) → output/<slug>/plan.json
│   │   ├── tts.py               # synthesize(script, plan) → audio/narration.mp3 + timings.json
│   │   ├── visuals.py           # source_images(plan) → images/scene_*.jpg
│   │   ├── render.py            # assemble(plan, audio, images, bgm) → video.mp4
│   │   ├── metadata.py          # generate_metadata(script) → metadata.json
│   │   └── thumbnail.py         # build_thumbnail(metadata) → thumbnail.png
│   ├── infra/                   # External-world adapters (cache + retry)
│   │   ├── __init__.py
│   │   ├── llm_client.py        # Gemini wrapper
│   │   ├── tts_client.py        # Google Cloud TTS wrapper
│   │   ├── nasa_client.py       # NASA Image API
│   │   ├── pexels_client.py     # Pexels API
│   │   ├── imagen_client.py     # Imagen API
│   │   ├── ffmpeg_wrapper.py    # FFmpeg subprocess utilities
│   │   ├── cache.py             # diskcache singleton
│   │   └── retry.py             # tenacity policy decorators
│   ├── effects/                 # Pure video math, no I/O
│   │   ├── __init__.py
│   │   ├── ken_burns.py         # Compute zoom/pan transforms per scene
│   │   ├── crossfade.py         # Transition logic
│   │   ├── subtitle_burn.py     # SRT generation + overlay
│   │   └── audio_mix.py         # BGM ducking
│   └── prompts/                 # Prompt templates (text files, not Python)
│       ├── script_horror_scifi.txt
│       ├── plan_scenes.txt
│       ├── metadata_seo.txt
│       └── thumbnail_concept.txt
├── tests/
│   ├── unit/
│   │   ├── test_slug.py
│   │   ├── test_config.py
│   │   ├── test_ken_burns.py
│   │   └── test_subtitle_burn.py
│   ├── integration/
│   │   ├── test_script_stage.py     # mocks Gemini
│   │   ├── test_tts_stage.py        # mocks Google TTS
│   │   ├── test_visuals_stage.py    # mocks NASA/Pexels/Imagen
│   │   └── test_render_stage.py     # uses fixture audio + images
│   └── fixtures/
│       ├── sample_script.json       # 5-scene tiny script for smoke tests
│       ├── sample_audio.mp3         # 30s narration sample
│       ├── sample_images/           # 5 NASA-public-domain images
│       └── mock_responses/          # Recorded API responses
├── output/                          # Per-video output folders (gitignored)
│   └── <slug>/
├── cache/                           # Cross-video API cache (gitignored)
├── assets/
│   └── bgm/                         # Royalty-free BGM tracks (sci-fi/dark ambient)
├── config.yaml                      # User-facing config (voice, fps, dirs)
├── config.example.yaml              # Committed template
├── .env.example                     # API key template
├── .env                             # API keys (gitignored)
├── pyproject.toml                   # uv/poetry deps, ruff config
└── README.md
```

### Structure Rationale

- **`stages/` as the central concept:** Each stage is a single-responsibility function with a deterministic file output. This matches the "pipeline of artifact-producing stages" mental model and makes every stage independently testable and re-runnable. Mirrors the [video-creator pipeline pattern](https://github.com/prakashdk/video-creator) and the [Faceless Video Generator](https://github.com/jacky-xbb/faceless-video-generator) projects which also separate concerns this way.
- **`infra/` for external adapters:** Isolates all "things that talk to the network" so they can be mocked uniformly. All retry, caching, and rate-limit handling lives here, not in stages — keeping stage logic clean.
- **`effects/` for pure functions:** Ken Burns math, crossfade timing, subtitle overlay logic — no I/O. This is the easiest code to unit-test and the most reusable.
- **`prompts/` as text files (not Python strings):** Prompt iteration is constant during development; keeping them as text files means no Python edits to tweak narrative tone, and they can be loaded with version-control-friendly diffs.
- **`output/<slug>/` per-video folder:** Matches OUT-01 requirement. Slug is derived from the title (after script generation) using `python-slugify` for deterministic, filesystem-safe names. Until title exists, use `output/_pending_<timestamp>/` and rename on first metadata write.

## Architectural Patterns

### Pattern 1: Skip-If-Exists Stage Execution

**What:** Each stage checks for its expected output file. If it exists and validates, skip it. Otherwise produce it.

**When to use:** Default for all stages. This is the resumability primitive.

**Trade-offs:**
- Pros: Free resume-after-crash, free incremental dev (re-run after editing render code, only render re-executes), trivial debugging (delete one file, re-run only that stage)
- Cons: Stale-cache risk if you change a prompt without invalidating; mitigation = `--force` flag and content-hash validation for critical artifacts

**Example:**
```python
# src/pipeline.py
def run_pipeline(seed: str, config: Config, force: set[str] = None) -> Path:
    force = force or set()
    slug_dir = derive_slug_dir(seed, config)

    for stage in [script, plan, parallel(tts, visuals), render, metadata, thumbnail]:
        if stage.name in force or not stage.output_exists(slug_dir):
            stage.run(slug_dir, config)
        else:
            log.info(f"[skip] {stage.name} (output exists)")
    return slug_dir / "video.mp4"
```

### Pattern 2: Parallel Fork at Asset Acquisition

**What:** TTS (audio) and Visuals (images) have no data dependency on each other — both consume `plan.json`. Run them in parallel. Render joins them.

**When to use:** Specifically for the TTS+Visuals pair. Do NOT parallelize stages with shared rate-limited APIs (e.g., metadata + thumbnail both use Gemini — keep sequential to avoid quota collisions).

**Trade-offs:**
- Pros: Cuts wall-clock by ~40% (TTS ~2-3 min, Visuals ~3-5 min for 100 scenes; together ~5 min instead of 7-8 sequential)
- Cons: Adds complexity in error handling; needs careful logging interleaving

**Example:**
```python
# src/pipeline.py
import asyncio

async def acquire_assets(slug_dir: Path, config: Config):
    audio_task = asyncio.create_task(tts.run_async(slug_dir, config))
    visuals_task = asyncio.create_task(visuals.run_async(slug_dir, config))
    audio_result, visuals_result = await asyncio.gather(
        audio_task, visuals_task, return_exceptions=True
    )
    # Each stage internally handles its own per-scene parallelism (asyncio.gather over scenes)
    raise_if_exception(audio_result, visuals_result)
```

Within `visuals.py`, also use `asyncio.gather` over scenes (with a semaphore to cap to ~5 concurrent NASA/Imagen calls) since each scene is independent. See the [asyncio image generation pipeline pattern](https://medium.com/@ghaelen.m/how-to-run-multiple-parallel-api-requests-to-llm-apis-without-freezing-your-cpu-in-python-asyncio-af0da7e240e3).

### Pattern 3: Content-Addressed Disk Cache for All API Calls

**What:** Every external API call goes through a wrapper that hashes its inputs (prompt + model + params) and caches the response on disk via `diskcache`.

**When to use:** Always for Gemini, TTS, Imagen, NASA, Pexels.

**Trade-offs:**
- Pros: Re-running failed render doesn't re-spend Gemini quota; iterating on prompts is fast on second run; ~80-90% cost reduction during development
- Cons: Cache can grow large (esp. TTS audio); need TTL or size cap

**Example:**
```python
# src/infra/cache.py
from diskcache import Cache
import hashlib, json

cache = Cache("cache/")

def cached(namespace: str, ttl: int | None = None):
    def deco(fn):
        def wrapper(*args, **kwargs):
            key = f"{namespace}:{hashlib.sha256(json.dumps([args, kwargs], default=str).encode()).hexdigest()}"
            if key in cache:
                return cache[key]
            result = fn(*args, **kwargs)
            cache.set(key, result, expire=ttl)
            return result
        return wrapper
    return deco

# src/infra/llm_client.py
@cached("gemini-pro", ttl=86400 * 30)  # 30 days
@retry(stop=stop_after_attempt(3), wait=wait_exponential(min=4, max=60))
def generate(prompt: str, model: str = "gemini-2.5-pro") -> str:
    ...
```

See [DiskCache for LLMs](https://medium.com/@Shamimw/speed-up-your-llm-apps-caching-responses-with-python-and-diskcache-aef146a410d5) and [Tenacity retry patterns](https://github.com/jd/tenacity).

### Pattern 4: Layered Configuration (Defaults → YAML → CLI → Env)

**What:** Config sources merge in priority order. Env vars (where API keys live) override YAML, which overrides defaults. CLI args override everything.

**When to use:** Single config object passed to every stage.

**Trade-offs:**
- Pros: API keys never in YAML (secure), reasonable defaults, easy CLI override for one-off experiments
- Cons: Bug-hunting "why is this value X?" requires knowing precedence

**Example:**
```python
# src/config.py
from pydantic_settings import BaseSettings, SettingsConfigDict, YamlConfigSettingsSource

class Config(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_nested_delimiter="__",
        yaml_file="config.yaml",
    )

    # Secrets (env-only)
    gemini_api_key: str
    google_application_credentials: str
    pexels_api_key: str | None = None

    # Behavior (config.yaml)
    voice_name: str = "en-US-Studio-M"
    target_minutes: int = 25
    fps: int = 30
    resolution: tuple[int, int] = (1920, 1080)
    output_dir: Path = Path("output")
    cache_dir: Path = Path("cache")
    bgm_dir: Path = Path("assets/bgm")

    # Stage toggles (CLI)
    skip_thumbnail: bool = False
    force_stages: set[str] = set()
```

Reference: [Pydantic Settings layered config](https://docs.pydantic.dev/latest/concepts/pydantic_settings/).

### Pattern 5: Two-Pass Render (Plan-Time Then Execute-Time)

**What:** Don't compose the full timeline in MoviePy memory at once (will OOM at 25 min × 100 scenes). Instead: (1) compute a render plan (timeline JSON: per-scene start/duration/transform), then (2) iterate scenes, render each to a temp clip file, then concatenate via FFmpeg.

**When to use:** Always for long-form (>5 min). For 30-second smoke test, single-pass MoviePy is fine.

**Trade-offs:**
- Pros: Memory-bounded (one scene at a time), enables resume-mid-render (scene_042 cached, retry from 043), faster iteration on render bugs
- Cons: More disk I/O; FFmpeg concat needs matching codec/resolution/fps across all clips

**Example:**
```python
# src/stages/render.py
def assemble(slug_dir: Path, config: Config):
    plan = load_plan(slug_dir / "plan.json")
    timings = load_timings(slug_dir / "audio/timings.json")
    timeline = build_timeline(plan, timings)  # pure: returns list[SceneSpec]

    temp_dir = slug_dir / "_temp_clips"
    for i, scene in enumerate(timeline):
        clip_path = temp_dir / f"scene_{i:03d}.mp4"
        if not clip_path.exists():
            render_scene(scene, clip_path, config)  # MoviePy or direct FFmpeg

    concat_clips(temp_dir, slug_dir / "_video_only.mp4")
    mix_audio(slug_dir / "_video_only.mp4",
              slug_dir / "audio/narration.mp3",
              choose_bgm(config),
              slug_dir / "video.mp4")
    burn_subtitles(...)  # or in concat step
```

## Data Flow

### Stage Pipeline (Linear DAG with One Parallel Fork)

```
[topic seed: str]
    │
    ▼
┌────────────────┐
│ script.py      │  Gemini: seed → 3500-4000 word script
│  IN:  seed     │  Time: ~30-60s. Cost: 1 Gemini Pro call.
│  OUT: script.json  {title, body, word_count}
└────────┬───────┘
         │
         ▼
┌────────────────┐
│ plan.py        │  Gemini: script → 100-150 scenes with image prompts + mood
│  IN:  script.json  │  Time: ~30-60s. Cost: 1 Gemini Pro call (structured output).
│  OUT: plan.json    {scenes: [{idx, text, image_prompt, mood, source_hint}]}
└────────┬───────┘
         │
         ├────────────────────┐  PARALLEL FORK (asyncio.gather)
         │                    │
         ▼                    ▼
┌──────────────────┐  ┌──────────────────┐
│ tts.py           │  │ visuals.py       │
│  IN:  script.json│  │  IN:  plan.json  │
│       plan.json  │  │  OUT: images/    │
│  OUT: audio/     │  │    scene_001.jpg │
│   narration.mp3  │  │    scene_002.jpg │
│   timings.json   │  │    ...           │
│   (per-scene     │  │  Strategy per    │
│   start/end ms)  │  │  scene:          │
│                  │  │   1. NASA query  │
│  Time: ~2-3 min  │  │   2. Pexels      │
│  Per-scene synth │  │   3. Imagen      │
│  (free tier:     │  │  Cache hits ~50% │
│  1M chars/mo)    │  │  on second run.  │
│                  │  │  Time: ~3-5 min  │
└────────┬─────────┘  └─────────┬────────┘
         │                      │
         └──────────┬───────────┘  JOIN
                    │
                    ▼
┌────────────────────────────┐
│ render.py                  │  Two-pass: build timeline → per-scene render → concat → mix
│  IN:  plan.json            │  Uses: MoviePy + FFmpeg
│       audio/narration.mp3  │  Effects: Ken Burns (slow zoom/pan), crossfade, BGM duck
│       audio/timings.json   │  Subtitles: burn-in from timings.json
│       images/*             │  Time: ~15-30 min on CPU (acceptable per PROJECT.md)
│       assets/bgm/*.mp3     │
│  OUT: video.mp4 (1920x1080, 30fps)                                │
│       subtitles.srt                                               │
└────────┬───────────────────┘
         │
         ▼
┌────────────────┐
│ metadata.py    │  Gemini: script → title (60-70 chars), description, 15 tags
│  IN:  script.json  │  Time: ~10-30s. Cost: 1 Gemini call.
│  OUT: metadata.json
└────────┬───────┘
         │
         ▼
┌────────────────┐
│ thumbnail.py   │  Imagen: title concept → 1280x720 PNG, then PIL text overlay
│  IN:  metadata.json│  Time: ~30-60s. Cost: 1 Imagen call.
│  OUT: thumbnail.png
└────────┬───────┘
         │
         ▼
   [output/<slug>/ complete: 5 deliverables]
```

### Why TTS Determines Scene Timing (Critical)

Per [TTS-pipeline timing research](https://learn.microsoft.com/en-us/answers/questions/2285874/tranlsation-application-the-synthesized-audio-text), TTS audio duration is determined entirely by text + voice + rate — there is no "render to N seconds" mode. This means:

- **Scene durations come from TTS, not from `plan.json`.** Plan.json declares scene *content*; TTS produces the actual *durations*.
- Render's Ken Burns timing must use `audio/timings.json`, not the planner's "estimated 12 seconds per scene."
- This is why `visuals.py` (which only needs prompts, not timing) can run in parallel with `tts.py` — visuals don't need to know how long each image will be displayed; that's render's job.

### Cache Strategy

| Cache | Key | TTL | Invalidation Rule |
|-------|-----|-----|-------------------|
| `cache/llm/` | hash(prompt + model + temperature) | 30 days | Bumped if `prompts/*.txt` changes (file mtime in key) |
| `cache/tts/` | hash(text + voice + speaking_rate) | 90 days | Voice change in config invalidates implicitly (different key) |
| `cache/nasa/` | hash(query) | 7 days | NASA catalog updates rarely; aggressive cache OK |
| `cache/pexels/` | hash(query + page) | 7 days | Stock library evolves; weekly refresh |
| `cache/imagen/` | hash(prompt + style + seed) | 30 days | Imagen is deterministic with seed |
| `output/<slug>/*` | filesystem path | forever | `--force <stage>` CLI flag deletes specific files |

**Invalidation discipline:**
- **NEVER** include timestamps or random nonces in cache keys.
- **DO** include the prompt file path's mtime in the key when the prompt comes from `prompts/*.txt`, so editing a prompt file forces a fresh API call.
- **DO** version cache keys (`v1:`, `v2:` prefix) when changing the cache schema.

## Failure Handling

### Per-Stage Retry Policy

| Stage | Retry? | Strategy | Resume Behavior |
|-------|--------|----------|-----------------|
| `script.py` | Yes | tenacity, 3 attempts, exp backoff 4-60s | Idempotent. Re-runs from scratch (script not partial). |
| `plan.py` | Yes | tenacity, 3 attempts | Idempotent. Re-runs from scratch. |
| `tts.py` | Yes, **per scene** | Per-scene retry; if scene K fails, scenes 1..K-1 are kept | Saves per-scene MP3 files first, concatenates last. Resume = scan existing scene files, only synth missing. |
| `visuals.py` | Yes, **per scene** | Per-scene fallback (NASA→Pexels→Imagen) is itself a retry; tenacity wraps each provider | Per-scene image files; resume = scan `images/`, only fetch missing scene_NNN.jpg. |
| `render.py` | Yes, **per clip** | Per-scene clip render, then concat. Concat retries are cheap. | `_temp_clips/scene_NNN.mp4` cached; resume from first missing clip. |
| `metadata.py` | Yes | tenacity, 3 attempts | Idempotent. |
| `thumbnail.py` | Yes | tenacity, 3 attempts | Idempotent. |

### Failure Categories

| Failure | Detection | Response |
|---------|-----------|----------|
| API rate limit (429) | tenacity catches `ResourceExhaustedError` | Exponential backoff up to 60s, then propagate |
| API quota exhausted (daily) | Specific error code | Fail loudly, suggest `--cache-only` mode for tomorrow's retry |
| Network blip | Connection errors | tenacity retries 3× silently |
| Bad LLM output (malformed JSON in plan) | pydantic validation fails | Retry with "JSON repair" sub-prompt; max 2 retries before fatal |
| FFmpeg crash mid-render | subprocess returncode != 0 | Log stderr, report which scene failed, exit non-zero (user re-runs; per-scene cache resumes from failure point) |
| Disk full | OSError on write | Fatal; surface clearly |

### Resume Semantics

```bash
# First run, fails at render stage
python -m src create "abandoned mining station on Europa"
# → script.json ✓, plan.json ✓, audio/* ✓, images/* ✓, video.mp4 ✗

# Second run resumes, only render executes
python -m src create "abandoned mining station on Europa"
# → all skip-if-exists, render restarts from scene_000

# Force re-render only
python -m src create --force render "abandoned mining station on Europa"

# Force everything (rare)
python -m src create --force-all "abandoned mining station on Europa"
```

## Configuration Layering

```
Priority (highest wins):
1. CLI args         (--voice en-US-Studio-Q --fps 24)
2. Env vars         (GEMINI_API_KEY=..., FPS=24)
3. config.yaml      (voice_name: en-US-Studio-M)
4. Defaults in code (voice_name: "en-US-Studio-M")
```

**Concrete example:**
```yaml
# config.yaml (committed as config.example.yaml; user copies to config.yaml)
voice:
  name: en-US-Studio-M
  speaking_rate: 0.95
  pitch: -2.0

video:
  resolution: [1920, 1080]
  fps: 30
  target_minutes: 25

render:
  ken_burns:
    zoom_min: 1.0
    zoom_max: 1.15
    duration_per_image: auto  # derived from TTS scene timings
  crossfade_seconds: 0.75
  bgm_volume_db: -22
  voice_duck_db: -3

paths:
  output_dir: output
  cache_dir: cache
  bgm_dir: assets/bgm
```

```bash
# .env (gitignored)
GEMINI_API_KEY=...
GOOGLE_APPLICATION_CREDENTIALS=./credentials/gcp-tts.json
PEXELS_API_KEY=...
NASA_API_KEY=DEMO_KEY  # NASA's "DEMO_KEY" is fine for low volumes
```

## Output Structure

### Slug Derivation

```python
# src/slug.py
from slugify import slugify
from datetime import datetime

def derive_slug(title: str | None, seed: str, max_len: int = 60) -> str:
    """
    Strategy:
      - If title is known (post-script), use slugified title.
      - If only seed is known (pre-script), use slugified seed prefixed with date.
      - Cap length to avoid Windows MAX_PATH issues with deep nested files.
    """
    base = title or seed
    s = slugify(base, max_length=max_len, word_boundary=True)
    if not title:
        s = f"{datetime.now():%Y%m%d}-{s}"
    return s

# Usage:
# Initial: output/_pending_20260428T1432/  (during script generation)
# Renamed: output/abandoned-mining-station-on-europa/ (after metadata)
```

### Output Folder Convention

```
output/
└── abandoned-mining-station-on-europa/   ← slug from title
    ├── script.json          ← {title, body, word_count, generated_at}
    ├── plan.json            ← {scenes: [...]}
    ├── audio/
    │   ├── narration.mp3    ← Concatenated full narration
    │   ├── scenes/          ← Per-scene MP3s (kept for resume)
    │   │   ├── scene_001.mp3
    │   │   └── scene_002.mp3
    │   └── timings.json     ← {scenes: [{idx, start_ms, end_ms, text}], words: [...]}
    ├── images/
    │   ├── scene_001.jpg    ← 1920x1080 source images
    │   └── scene_002.jpg
    ├── _temp_clips/         ← Render intermediates (auto-cleaned on success)
    │   ├── scene_001.mp4
    │   └── scene_002.mp4
    ├── subtitles.srt
    ├── video.mp4            ← FINAL DELIVERABLE
    ├── thumbnail.png        ← FINAL DELIVERABLE
    ├── metadata.json        ← {title, description, tags: [...], hashtags: [...]}
    ├── script.txt           ← Plain-text version of script (per OUT-01)
    └── _run.log             ← Per-video debug log
```

## Testing Strategy

### Test Pyramid for This Pipeline

```
                ┌──────────────────────┐
                │   Smoke test (1)     │  Full E2E with 30s mini-script
                │   real APIs, $0.05   │
                └──────────────────────┘
              ┌──────────────────────────┐
              │   Stage tests (7)        │  Each stage with mocked infra
              │   pytest, fixtures       │
              └──────────────────────────┘
            ┌──────────────────────────────┐
            │   Unit tests (many)          │  effects/, slug.py, config.py
            │   pure functions, fast       │
            └──────────────────────────────┘
```

### Stage Isolation Approach

Every stage is a function `(config: Config, slug_dir: Path) → Path`. To test in isolation:

1. **Mock the `infra/` layer.** All API calls go through `infra/llm_client.py`, `infra/tts_client.py`, etc. Tests use pytest fixtures that patch these to return canned responses from `tests/fixtures/mock_responses/`.

2. **Use real fixture files for upstream artifacts.** `tests/fixtures/sample_script.json` is a hand-crafted minimal valid script. Render tests use `sample_audio.mp3` (30 seconds) + `sample_images/` (5 NASA images) — no need to run TTS or visuals stages.

3. **Smoke test = "30-second video" mode.** A `--smoke-test` CLI flag uses a 5-scene fixture script (~30s narration), real APIs, real render. Validates the full integration in <5 minutes for ~$0.05 of API spend.

```python
# tests/integration/test_render_stage.py
def test_render_produces_valid_mp4(tmp_path, sample_audio, sample_images, sample_plan):
    slug_dir = tmp_path / "test"
    slug_dir.mkdir()
    copy_fixtures(sample_audio, sample_images, sample_plan, slug_dir)

    render.run(Config(target_minutes=1, ...), slug_dir)

    video = slug_dir / "video.mp4"
    assert video.exists()
    duration = ffprobe_duration(video)
    assert 25 < duration < 35  # ~30s ± slack
    assert ffprobe_resolution(video) == (1920, 1080)
```

### Cache Behavior in Tests

Tests use a **separate cache dir** (`tests/.cache/`) to keep test runs isolated from dev runs. Mock recorders can append to fixtures so a test failure once fixed becomes a regression test forever.

## Observability

### Logging Levels

| Level | Use |
|-------|-----|
| DEBUG | Every API call (URL, response size, cache hit/miss) |
| INFO | Stage start/end, scene-level progress, output paths |
| WARNING | Fallback triggered (NASA miss → Pexels), retry attempt |
| ERROR | Stage failure with full context (slug, scene idx, original exception) |

### Progress Reporting

```python
# Use rich.progress for CLI bars
from rich.progress import Progress

with Progress() as progress:
    visuals_task = progress.add_task("[cyan]Visuals", total=len(plan.scenes))
    tts_task    = progress.add_task("[magenta]TTS", total=len(plan.scenes))
    render_task = progress.add_task("[green]Render", total=len(plan.scenes))
    # advance from each stage's per-scene loop
```

### Per-Video Log

Every run writes `output/<slug>/_run.log` with full DEBUG-level output. This is the single artifact to attach when a video came out wrong — contains every prompt, every API response timing, every render decision.

## Build Order (Recommended)

This is a **smoke-test-first build order**. Get end-to-end working with garbage quality, then iterate each stage to production quality. Do NOT build any one stage to perfection in isolation; you'll have integration surprises.

### Suggested Coarse Phases (3-5 chunks for roadmap)

| Phase | Goal | Stages Built | Validation |
|-------|------|--------------|------------|
| **Phase 1: Skeleton + Smoke Test** | End-to-end "30-second video" works | CLI scaffold, config, infra/llm_client + tts_client, **script + plan + tts + render(minimal) + metadata** stitched together with hardcoded 1 image | Run `python -m src create --smoke-test "topic"` produces `video.mp4` with audio + 1 still image + subtitles |
| **Phase 2: Visual Pipeline** | Real per-scene images | **visuals.py** with NASA → Pexels → Imagen fallback chain, infra clients for all three, image cache, parallel-fork for TTS+Visuals | 5-scene smoke test now uses 5 different images sourced from real APIs |
| **Phase 3: Production Render** | Ken Burns, transitions, BGM, two-pass render | `effects/ken_burns.py`, `effects/crossfade.py`, `effects/audio_mix.py`, two-pass render with per-scene clip caching | 25-min full video renders successfully on CPU in <30 min |
| **Phase 4: Polish + Resilience** | Retry/resume robustness, thumbnail, full metadata | `thumbnail.py`, retry policies, `--force` flag, per-scene resume, observability (rich progress + structured logs) | 3 consecutive videos produced unattended; can kill mid-run and resume cleanly |
| **Phase 5: Quality Pass** | Real usage refinement | Prompt tuning iterations, BGM library curation, subtitle styling, error message polish | First "publishable" video — user accepts as good enough to upload |

### Why This Order Specifically

1. **Phase 1 first builds the spine.** Until you have an MP4 coming out the other end, every other decision is theoretical. Use a single hardcoded space image, gibberish 5-scene script, and basic MoviePy concat. Just prove the bones work.

2. **Phase 2 expands the most-uncertain dependency.** NASA Image API + Pexels + Imagen integration with fallback logic is the part most likely to surprise — different APIs, different response shapes, rate limits. Get this hardened early.

3. **Phase 3 tackles the longest-running technical risk.** CPU render of 25 min × 100 scenes is the part that might just be too slow or OOM. Two-pass render and per-scene caching are the mitigation; validate they actually work at full scale.

4. **Phase 4 makes it usable in real life.** Before phase 4, the tool is a research project. After phase 4, the user can actually run it and trust it.

5. **Phase 5 is just iteration.** Prompt quality and visual taste — pure feedback-loop work.

### What NOT to Do

- **Don't build a "WorkflowEngine" abstraction in Phase 1.** A list of stage functions is fine. Resist the temptation to pre-build airflow-lite.
- **Don't perfect prompts in Phase 1-3.** Use a placeholder "tell me a 200-word horror story" prompt until phase 5. Iterating prompts requires running the full pipeline; you want the pipeline cheap and fast first.
- **Don't add the queue/batch system.** PROJECT.md explicitly defers this; revisit only after 10+ videos have been produced manually.

## Scaling Considerations

This is a single-user tool with hard constraints (1 video/day, free APIs, single CPU). "Scale" here means **per-video stability**, not concurrent users.

| Scale Concern | Manifestation | Mitigation |
|---------------|---------------|------------|
| Memory | MoviePy loading 100 scenes × 1080p frames | Two-pass render with per-scene encoding |
| Disk | `cache/` growing unbounded over weeks | Size cap on diskcache (e.g., 10GB), LRU eviction |
| Time | Render >30 min becomes painful | Per-scene clip caching means re-renders are partial |
| API quotas | Gemini 25/day exhausted by midday testing | Aggressive caching during dev; one-shot use in prod |
| Windows MAX_PATH | Long titles + deep nesting | Cap slug length to 60 chars; flatten output structure |

### Future Scaling Paths (Out of Scope for v1, But Architecture Supports)

- **Batch mode (deferred):** Pipeline already file-based and idempotent — wrapping in a per-topic loop is trivial later.
- **GPU render (deferred):** FFmpeg `-c:v h264_nvenc` swap is one config change away.
- **Multi-language (deferred):** Voice + subtitle stage are isolated; adding `lang: vi` config is a stage parameterization, not a re-architecture.

## Anti-Patterns

### Anti-Pattern 1: Single Big In-Memory Pipeline

**What people do:** Write `pipeline.py` as one function that holds the script string, audio bytes, list of PIL images, and final video clip all in memory, passing them between functions.

**Why it's wrong:** First crash loses everything. No way to resume. No way to test render without running TTS. Memory explodes at 25-min length.

**Do this instead:** File-based artifact pipeline. Every stage reads from disk, writes to disk. The disk *is* the message bus. This is the single most important architectural decision in this project.

### Anti-Pattern 2: One Giant Gemini Call That Does Everything

**What people do:** "Hey Gemini, here's a topic seed, give me JSON with the script, scene plan, image prompts, title, description, and tags all at once."

**Why it's wrong:** One transient error nukes everything. No partial caching. Output is harder to validate (huge JSON schema). Gemini's quality drops on multi-objective prompts.

**Do this instead:** Separate calls per concern (`script.py`, `plan.py`, `metadata.py`, `thumbnail_concept.py`). Each cached independently. Each retry-able independently. Each prompt iterable independently.

### Anti-Pattern 3: Synthesize TTS as One Giant Audio File

**What people do:** Send the entire 3500-word script to TTS in one call, get one MP3 back, then try to align it to scenes via Whisper or guesswork.

**Why it's wrong:** Free-tier TTS often caps single-request character count; one failure = 25 min of work lost; alignment to scenes is fragile.

**Do this instead:** Synthesize per scene. Save per-scene MP3s. Concatenate at the end. Per-scene start/end times are then exactly known (no Whisper alignment needed). Per-scene retry is trivial.

### Anti-Pattern 4: Imagen-Everything (Skipping NASA/Pexels)

**What people do:** "Imagen is the freshest, just use it for every image."

**Why it's wrong:** Imagen quota burns 60-70% faster than necessary. NASA imagery is *better* for space content (real telescope photos > AI synthesis for cosmic horror authenticity). Free Imagen tiers are stricter than NASA's effectively-unlimited public domain catalog.

**Do this instead:** 3-tier waterfall: NASA first (most prompts will hit), Pexels for B-roll (corridors, instruments, eyes), Imagen only for "scene I literally cannot find" (e.g., "a humanoid figure made of nebula gas").

### Anti-Pattern 5: MoviePy for Audio Mixing

**What people do:** Use MoviePy's `CompositeAudioClip` to mix narration + BGM + ducking.

**Why it's wrong:** MoviePy's audio handling is fragile, slow on long content, and hard to debug. Voice ducking via MoviePy is essentially impossible to do well.

**Do this instead:** Use FFmpeg directly for audio mix via the `sidechaincompress` filter for ducking. MoviePy for visuals only; FFmpeg subprocess for audio. See [FFmpeg sidechain ducking patterns](https://ffmpeg.org/ffmpeg-filters.html#sidechaincompress).

## Integration Points

### External Services

| Service | Integration Pattern | Notes |
|---------|---------------------|-------|
| Gemini API | `google-generativeai` SDK, async-capable, sync wrapper in `infra/llm_client.py` with cache + retry | 25 Pro requests/day free tier; cache aggressively in dev. Use Flash for plan.py (cheaper, structured output works well). |
| Google Cloud TTS | `google-cloud-texttospeech` SDK | Studio voices have stricter quota than Neural2; budget Studio for narration only. Per-scene synthesis stays under per-request char limits. |
| NASA Images API | Plain HTTPS GET, `requests` or `httpx` | No auth needed (DEMO_KEY for higher rate); response is JSON with image URLs (download separately). Public domain — no licensing complexity. |
| Pexels API | `requests` + API key | 200 req/hour free tier. Search returns JSON, image URLs in `src.large2x`. |
| Imagen API | Via Vertex AI or generative-ai SDK | Free tier limited; use sparingly. Returns base64 image data. |
| FFmpeg | `subprocess.run` with explicit args (no abstraction layers) | Required system binary (verify on startup). Use `-progress` flag piped to file for progress parsing. |

### Internal Boundaries

| Boundary | Communication | Notes |
|----------|---------------|-------|
| `pipeline.py` ↔ `stages/*.py` | Direct function call: `stage.run(config, slug_dir)` | Stages are pure-ish: read files, write files, never mutate state outside slug_dir |
| `stages/*.py` ↔ `infra/*.py` | Direct function call to wrapped clients | All retry/cache/rate-limit lives in infra; stages don't know about it |
| `stages/*.py` ↔ `effects/*.py` | Direct call to pure functions | effects/ never does I/O — easy to test, reuse, and reason about |
| Config object passed everywhere | Single immutable Config dataclass | No global state; pass config explicitly as first arg of every stage |

## Sources

- [MoviePy documentation — clip-based architecture](https://zulko.github.io/moviepy/getting_started/quick_presentation.html) — HIGH confidence on Clip primitive, batch suitability
- [Faceless Video Generator (jacky-xbb)](https://github.com/jacky-xbb/faceless-video-generator) — MEDIUM confidence reference for similar pipeline structure
- [video-creator (prakashdk)](https://github.com/prakashdk/video-creator) — MEDIUM confidence reference for offline pipeline design
- [DiskCache for LLM caching](https://medium.com/@Shamimw/speed-up-your-llm-apps-caching-responses-with-python-and-diskcache-aef146a410d5) — HIGH confidence on cache pattern
- [Tenacity — Python retry library](https://github.com/jd/tenacity) — HIGH confidence on retry/backoff pattern
- [Pydantic Settings — layered config](https://docs.pydantic.dev/latest/concepts/pydantic_settings/) — HIGH confidence on config layering
- [Asyncio for parallel API calls](https://medium.com/@ghaelen.m/how-to-run-multiple-parallel-api-requests-to-llm-apis-without-freezing-your-cpu-in-python-asyncio-af0da7e240e3) — HIGH confidence on TTS+Visuals parallel pattern
- [TTS duration determined by text — Microsoft Q&A](https://learn.microsoft.com/en-us/answers/questions/2285874/tranlsation-application-the-synthesized-audio-text) — HIGH confidence on TTS-determines-timing constraint
- [Building Resilient Python Applications with Tenacity](https://amitavroy.com/articles/building-resilient-python-applications-with-tenacity-smart-retries-for-a-fail-proof-architecture) — MEDIUM confidence supporting retry patterns
- [Build a Python Video Editing AI Pipeline (dasroot.net, March 2026)](https://dasroot.net/posts/2026/03/build-python-video-editing-ai-pipeline/) — MEDIUM confidence on contemporary pipeline patterns
- [AI Video Pipeline Complete Guide 2026](https://www.aividpipeline.com/blog/ai-video-pipeline-complete-guide) — LOW confidence (marketing source, used for high-level stage naming)

---
*Architecture research for: AI YouTube video production pipeline (long-form sci-fi horror)*
*Researched: 2026-04-28*
