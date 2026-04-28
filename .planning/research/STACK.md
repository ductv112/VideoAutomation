# Technology Stack — ToolViewYoutube (AI Sci-Fi Video Producer)

**Domain:** Long-form AI video production CLI (script + TTS + still-image Ken Burns + subtitles)
**Researched:** 2026-04-28
**Overall Confidence:** HIGH (most packages verified against PyPI/official docs in April 2026)

---

## TL;DR (one-line per layer)

| Layer | Pick | Why (one liner) |
|---|---|---|
| LLM SDK | `google-genai` 1.73.x | New unified SDK; old `google-generativeai` is deprecated. |
| Image gen | `google-genai` -> `gemini-2.5-flash-image` (Nano Banana) | **Imagen 4 has no free tier**; Nano Banana = 500 req/day free. |
| TTS | `google-cloud-texttospeech` 2.36.x w/ `en-US-Studio-Q` | Studio voice, free tier covers 1 video/day, has timepoints. |
| Subtitle timing | TTS `enable_time_pointing` SSML marks (primary) + `faster-whisper` (fallback) | TTS gives word timing for free; no need to re-transcribe own audio. |
| Image stock | NASA Image API + Pexels API via `httpx` | No mature client lib needed; thin REST. |
| Video assembly | **ffmpeg subprocess (orchestrated by Python) + MoviePy 2.2.x for compositing edge cases** | Ken Burns is one ffmpeg `zoompan` filter; MoviePy 2.x for fades/text only when needed. |
| Image processing | `Pillow` 12.2.x | Thumbnail text overlay + pre-render image prep. |
| Audio mixing | **ffmpeg `sidechaincompress` filter** (not pydub/librosa for ducking) | Pro-grade ducking; pydub for simple cuts only. |
| CLI | `typer` 0.25.x | Modern type-hint based; built on Click. |
| Config | `pydantic-settings` 2.14.x + `PyYAML` | Type-safe config from YAML + env. |
| Cache | `diskcache` 5.6.x | Pure-Python disk cache; idempotent API responses. |
| Logging | `loguru` 0.7.3 | App is a single CLI (not a library) — loguru's brevity wins. |
| Retry/HTTP | `tenacity` + `httpx` | Resilience for flaky free-tier APIs. |

---

## Core Stack by Responsibility

### 1. LLM / AI (Script + Scene planning + Metadata)

| Package | Version | Purpose | Confidence |
|---|---|---|---|
| `google-genai` | **1.73.1** (Apr 14, 2026) | Unified Google Gen AI SDK — Gemini text + Imagen + Nano Banana image gen | HIGH |

**Critical migration note:** The previous SDK `google-generativeai` is **deprecated** and the GitHub repo is now archived as `deprecated-generative-ai-python`. All new projects MUST use `google-genai`. The new SDK reached GA in May 2025.

**Models to use (confirmed in 2026):**
- `gemini-2.5-pro` — script writing (3500-4000 words, dark sci-fi tone). 25 req/day free tier — sufficient for 1 video/day.
- `gemini-2.5-flash` — scene breakdown / image prompt generation / metadata. 15 RPM free tier.
- `gemini-2.5-flash-image` (a.k.a. **Nano Banana**) — **free image generation path: 500 requests/day**.
- ~~`imagen-4.0-generate-001`~~ — **AVOID for v1**: Imagen 4 has **no free API tier** ($0.02-$0.06/image). Confirmed via Google AI dev forums and 2026 pricing pages.

**Rationale:** `google-genai` exposes a single `client.models.generate_content()` (text/multimodal) and `client.models.generate_images()` (Imagen) interface. For free-tier projects in 2026, route image generation through `generate_content(model="gemini-2.5-flash-image", ...)` instead of `generate_images()`.

**Install:** `pip install google-genai`

---

### 2. Text-to-Speech

| Package | Version | Purpose | Confidence |
|---|---|---|---|
| `google-cloud-texttospeech` | **2.36.0** (Apr 2, 2026) | Google Cloud TTS client; supports Studio voices + timepoints | HIGH |

**Voice selection:**
- **`en-US-Studio-Q`** — verified replacement of the previous `en-US-Studio-M`; male, deep, narrator-style. Confirmed in Google Cloud TTS release notes.
- Alternative: `en-US-Chirp3-HD-*` male voices if Studio quota is a concern (cheaper, similar quality).

**Free tier (verified April 2026):**
- Studio voices: **1M characters/month free** (perpetual).
- A 25-min script ≈ ~21k chars → **~47 videos/month free** at Studio quality. Comfortably above the 1 video/day target.
- Beyond free tier: $160 / 1M chars (Studio).

**Word-level timing:**
Use the `v1beta1` API with SSML `<mark>` tags + `enableTimePointing=["SSML_MARK"]`. The response returns `time_points` mapping mark name to seconds. This is **the primary subtitle source** — no need to re-transcribe.

**Hard constraint:** 5,000 byte limit per `synthesize` request. The script must be chunked (one chunk per scene works well, since you've already segmented).

**Install:** `pip install google-cloud-texttospeech`

**What NOT to use:**
- `gTTS` — uses Google Translate's unofficial endpoint, no quality control, no word timing, no Studio voices, ToS-questionable.
- `pyttsx3` — local TTS only (offline robotic voices); fails the "publishable quality" bar.
- ElevenLabs — explicitly out of budget (per PROJECT.md).

---

### 3. Image Sourcing (Stock + Public Domain)

#### 3a. NASA Image and Video Library
**No mature first-party Python client.** All available wrappers (`python-nasa-api`, `nasapy`, `brendanv/nasa-api`) are thin and unmaintained.

**Recommendation:** Call the NASA API directly with `httpx`. The endpoint is simple:
```
GET https://images-api.nasa.gov/search?q=nebula&media_type=image
```
Confidence: HIGH. No API key required for the Image Library (only required for APOD/other endpoints).

#### 3b. Pexels
| Package | Version | Purpose | Confidence |
|---|---|---|---|
| `pexels-api` *or* direct `httpx` calls | latest | Stock image/video B-roll fallback | MEDIUM |

The Python wrappers (`pexels-api-py`, `pypexels`, `pexels-api`) are all unmaintained or thin. **Recommendation:** Direct `httpx` with `Authorization: <PEXELS_API_KEY>` header — the API has only 2 endpoints needed (`/v1/search` and `/v1/videos/search`).

#### 3c. AI image generation
Routed through `google-genai` (see section 1). Use `gemini-2.5-flash-image` for free-tier scene generation when NASA + Pexels miss.

---

### 4. Video Assembly

This is the most opinionated section. **The recommendation is hybrid: ffmpeg subprocess as the primary engine, MoviePy 2.x only for compositing tasks ffmpeg makes painful.**

| Package | Version | Purpose | Confidence |
|---|---|---|---|
| **System: FFmpeg** | **7.1+** (gyan.dev or BtbN Windows builds) | All actual video work | HIGH |
| `moviepy` | **2.2.1** (May 21, 2025) | Edge cases: text overlays, complex audio mixing logic | HIGH |
| `ffmpeg-python` | 0.2.0 | OPTIONAL — only if you prefer fluent filter graph syntax over raw strings | MEDIUM |

**Why hybrid (and why not just MoviePy):**

- **Ken Burns is a single ffmpeg filter:** `zoompan=z='min(zoom+0.0015,1.5)':d=125:s=1920x1080`. MoviePy's `resize().with_position()` lambda approach is 5-10x slower because it re-renders frames in Python.
- **MoviePy 2.x is fine, but slow on long-form CPU renders.** Confirmed issue: MoviePy uses **a single CPU core** by default (`Zulko/moviepy#584`). For a 25-min video, this turns 30 min of render into 90+ min.
- **MoviePy 2.x had a major API break from 1.x.** v2.0 renamed every method (`set_*` → `with_*`, `subclip` signature changed). Pin **`moviepy>=2.2.1,<3`** — older 1.x tutorials will not work.
- **ffmpeg-python is unmaintained-ish** (last release 2023), but the filter-graph DSL is still valuable. Optional dependency.

**Pipeline architecture (recommended):**
1. Per-scene Ken Burns clip → call `ffmpeg` directly (one subprocess per scene, parallelizable across cores).
2. Concatenate scenes with crossfades → single `ffmpeg` `xfade` filter graph.
3. Mix voiceover + ducked BGM → single `ffmpeg` `sidechaincompress` graph (see §5).
4. Burn-in subtitles → `ffmpeg` `subtitles=` filter on the final `.srt`.

**FFmpeg encode settings (CPU-only, 1080p30):**
- Codec: `libx264` (NOT `h264_nvenc` — user has no GPU, confirmed in PROJECT.md).
- Preset: `medium` or `slow` for archive quality, `fast` if iterating.
- CRF: `20-23` for YouTube upload (YouTube re-encodes anyway).
- Pixel format: `yuv420p` (mandatory for YouTube compatibility).
- Audio: `aac` 192kbps stereo 48kHz.

**System install (Windows 10):**
- Recommended source: https://www.gyan.dev/ffmpeg/builds/ → `ffmpeg-release-full.7z`.
- Add `ffmpeg.exe` directory to `PATH`.
- Verify with `ffmpeg -version` — require **7.0+** (for stable `xfade`, `zoompan` precision, `sidechaincompress` improvements).

**What NOT to use:**
- **OpenCV (`cv2`) for video assembly** — it's an analysis library; encoding via OpenCV produces uncompressed-looking output and is missing modern codecs.
- **Pure MoviePy without ffmpeg fallback** — too slow for 25-min CPU renders; one-core bottleneck.
- **Direct `subprocess.run(["ffmpeg", ...])` without abstraction** — fragile string concatenation. Build a small wrapper (or use `ffmpeg-python` if you want sugar).
- **`moviepy` 1.x API in 2026 tutorials** — they will break on 2.x. Always reference current docs.

---

### 5. Audio Processing (Mixing, Ducking, BGM)

| Tool | Use For | Confidence |
|---|---|---|
| **ffmpeg `sidechaincompress`** filter | **Voiceover ducking BGM (primary)** | HIGH |
| `pydub` 0.25.1 | Simple cuts, length checks, volume normalization | HIGH |
| `pedalboard` 0.9.22 (Spotify) | OPTIONAL: studio-grade EQ/reverb on voiceover if desired | MEDIUM |
| `librosa` | NOT recommended — analysis library, overkill | — |

**Recommendation: do ducking in ffmpeg, not in Python.**

The pattern (verified in ffmpeg user list 2024 / GitHub gists):
```
ffmpeg -i voice.wav -i bgm.mp3 -filter_complex \
  "[0:a]asplit=2[sc][voice]; \
   [1:a][sc]sidechaincompress=threshold=0.05:ratio=8:attack=20:release=400[ducked]; \
   [voice][ducked]amix=inputs=2:duration=longest:dropout_transition=0[mix]" \
  -map "[mix]" mixed.wav
```
This is dynamic, frame-accurate, and ~50x faster than computing envelopes in `librosa`/`numpy`.

**Pydub's role:** Only for things like trimming the voice track, fading BGM in/out, normalizing peak loudness — operations where pydub's brevity beats ffmpeg's verbosity. Don't try to duck in pydub (no native sidechain compressor).

**Maintenance note:** `pydub` master branch is sleepy but stable; `pydub-ng` and `pozalabs-pydub` are forks with newer Python support if needed. Stick with mainline `pydub` 0.25.1 unless Python 3.13+ compatibility issues surface.

**What NOT to use:**
- `librosa` for production audio mixing — built for music information retrieval (beat detection, chroma features), not for production-grade ducking. Slower, heavier deps (numba, scipy).
- Hand-rolled NumPy ducking loops — slow, hard to tune attack/release.

---

### 6. Subtitle Generation

| Tool | Role | Confidence |
|---|---|---|
| **Google TTS timepoints (SSML marks)** | **Primary: word/sentence-level timing for free** | HIGH |
| `srt` (PyPI package, ~3 kLOC) | Build/parse `.srt` files from timepoint data | HIGH |
| `faster-whisper` 1.x | **Fallback only** — verify timing or repair if TTS marks missing | MEDIUM |

**Why TTS-first (not Whisper-first):**
You generated the audio yourself from your own script. The TTS API knows exactly which character maps to which audio timestamp — Whisper would re-derive that with error. Inserting `<mark name="word_42"/>` between every word in the SSML and reading the `time_points` field gives 100% accurate alignment for free.

**Whisper as fallback / safety net:**
If you ever ingest external audio or want to verify TTS marks, use **`faster-whisper`** (CTranslate2-based, ~4x faster than openai/whisper, runs CPU). Skip `whisper.cpp` (great runtime, but its Python bindings are awkward and timing is less accurate per multiple GitHub issues — `ggml-org/whisper.cpp#958`).

For karaoke-style word-by-word subs from external audio: **`whisperx`** uses wav2vec2 forced alignment for sub-100ms accuracy — but it's heavy, and **not needed if you control TTS**.

**Install:** `pip install srt faster-whisper`

**What NOT to use:**
- `openai-whisper` (original) — slower, no word timestamps without WhisperX layer.
- `whisper.cpp` directly — timing accuracy issues for subtitle use.
- Any "auto-generate from final video audio" workflow — re-deriving information you already have.

---

### 7. Image Manipulation (Thumbnails, Pre-processing)

| Package | Version | Purpose | Confidence |
|---|---|---|---|
| `Pillow` | **12.2.0** (Apr 1, 2026) | Thumbnail composition, text overlay, image resize/crop | HIGH |

Use for:
- Composing the 1280x720 thumbnail (Imagen/Nano-Banana base + bold title overlay).
- Pre-padding NASA images to 1920x1080 with smart crop before passing to `zoompan`.
- Color grading hint via `ImageEnhance` if needed for tone consistency.

**Install:** `pip install Pillow`

---

### 8. Infrastructure / Developer Experience

#### 8a. CLI Framework
| Package | Version | Purpose | Confidence |
|---|---|---|---|
| `typer` | **0.25.0** (Apr 26, 2026) | CLI: `python -m src create "topic"` | HIGH |

**Rationale:** Built on Click by the FastAPI author. Reads function signatures + type hints — zero decorators per arg. Project is type-hinted Python 3.11+, so Typer is the natural fit. If you already know Click and prefer explicit decorators, plain Click works equally well — Typer doesn't add capability, just ergonomics.

**Install:** `pip install "typer[all]"` (the `[all]` extra pulls in `rich` for nice tracebacks/colors).

#### 8b. Configuration
| Package | Version | Purpose | Confidence |
|---|---|---|---|
| `pydantic-settings` | **2.14.0** (Apr 20, 2026) | Type-safe config: API keys + render settings + voice config | HIGH |
| `PyYAML` | 6.0.2+ | YAML parsing (config file format) | HIGH |
| `python-dotenv` | latest | `.env` for API keys (never commit) | HIGH |

**Pattern:** API keys (Gemini, GCP, Pexels, NASA) → `.env` via `pydantic-settings`. Per-video render config (voice, BGM track, length targets) → YAML. `pydantic-settings` 2.x natively supports both via `SettingsConfigDict(yaml_file=...)`. Avoid the third-party `pydantic-settings-yaml` shim — core pydantic-settings handles YAML now.

**Install:** `pip install pydantic-settings pyyaml python-dotenv`

#### 8c. Caching
| Package | Version | Purpose | Confidence |
|---|---|---|---|
| `diskcache` | **5.6.3** | Cache LLM responses, NASA/Pexels search results, Imagen outputs | HIGH |

Cache by hash of `(model, prompt, params)`. Saves quota during iteration — you'll re-render videos many times during dev, and Gemini doesn't need to regenerate the same script twice.

**Install:** `pip install diskcache`

#### 8d. Logging
| Package | Version | Purpose | Confidence |
|---|---|---|---|
| `loguru` | **0.7.3** (Dec 2024) | Logging | HIGH |

**Rationale for loguru over stdlib:** This is an **end-user CLI app, not a library**. Loguru's auto-rotation, exception backtraces with variable values, and one-line setup outweigh stdlib's "ecosystem compatibility" advantage that matters for libraries. If this code ever became an importable library, switch to stdlib `logging`.

**Install:** `pip install loguru`

#### 8e. HTTP / Resilience
| Package | Version | Purpose | Confidence |
|---|---|---|---|
| `httpx` | latest | Sync+async HTTP client (NASA + Pexels REST calls) | HIGH |
| `tenacity` | latest | Retry decorator for flaky free-tier APIs | HIGH |

Free-tier APIs return 429s often. Wrap every external call in `@tenacity.retry(stop=stop_after_attempt(5), wait=wait_exponential(min=2, max=60), retry=retry_if_exception_type(RateLimitError))`.

---

## System Dependencies (must be installed outside pip)

| Tool | Required Version | How to Install (Windows) |
|---|---|---|
| **Python** | 3.11 or 3.12 (3.13 OK, but verify all pkg compat) | python.org installer or `winget install Python.Python.3.12` |
| **FFmpeg** | **7.1+** with `libx264`, `libfdk_aac` or `aac`, `subtitles`, `zoompan`, `xfade`, `sidechaincompress` | https://www.gyan.dev/ffmpeg/builds/ → "release full" build, add to PATH |
| **fonts** | A bold sans (Bebas Neue / Anton / Impact) for thumbnail | Bundle TTF in repo at `assets/fonts/` |

**Verify FFmpeg has all required filters:**
```
ffmpeg -filters | findstr /R "zoompan xfade sidechain subtitles"
```
The "release full" build from gyan.dev includes all of these; the "essentials" build does not include some.

**Avoid:** `imageio-ffmpeg` (Python wrapper that bundles its own ffmpeg). It's auto-installed by MoviePy as a fallback, but the bundled binary is older and may lack `sidechaincompress`. Set `IMAGEIO_FFMPEG_EXE` env var to your system ffmpeg, or pass `ffmpeg_binary=` to MoviePy.

---

## Full `pyproject.toml` Dependency Block

```toml
[project]
name = "toolviewyoutube"
version = "0.1.0"
requires-python = ">=3.11,<3.14"
dependencies = [
    # AI / LLM
    "google-genai>=1.73,<2",
    "google-cloud-texttospeech>=2.36,<3",
    # Video / Audio
    "moviepy>=2.2.1,<3",
    "Pillow>=12.2,<13",
    "pydub>=0.25.1,<1",
    # Subtitles (fallback path)
    "faster-whisper>=1.0",
    "srt>=3.5",
    # HTTP / APIs
    "httpx>=0.27",
    "tenacity>=9.0",
    # CLI / Config / Infra
    "typer[all]>=0.25,<1",
    "pydantic-settings>=2.14,<3",
    "pyyaml>=6.0",
    "python-dotenv>=1.0",
    "diskcache>=5.6",
    "loguru>=0.7.3",
]

[project.optional-dependencies]
dev = [
    "pytest>=8",
    "pytest-cov",
    "ruff>=0.6",
    "mypy>=1.10",
]
```

---

## What NOT to Use (consolidated)

| Avoid | Why | Use Instead |
|---|---|---|
| `google-generativeai` | Deprecated; repo archived as `deprecated-generative-ai-python` | `google-genai` |
| Imagen 4 (`imagen-4.0-generate-*`) for v1 | **No free tier** — $0.02-$0.06/image | `gemini-2.5-flash-image` (Nano Banana) — free 500 req/day |
| `gTTS` | Unofficial endpoint, no Studio quality, no word timing, ToS-shaky | `google-cloud-texttospeech` Studio voices |
| `pyttsx3` | Local robotic voices, fails publishable-quality bar | `google-cloud-texttospeech` |
| OpenCV (`cv2`) for video output | Analysis library; encoding produces poor results | FFmpeg subprocess |
| MoviePy 1.x APIs in tutorials | Major rename in 2.x — `set_*` → `with_*` | MoviePy 2.2.1+ docs |
| MoviePy alone for full 25-min render | Single-core bottleneck, slow on CPU | Hybrid: ffmpeg primary, MoviePy for compositing only |
| `librosa` for ducking | Analysis-focused, slow, heavy deps | `ffmpeg sidechaincompress` filter |
| `whisper.cpp` Python bindings for subs | Awkward bindings, timing accuracy issues | TTS timepoints (primary) + `faster-whisper` (fallback) |
| `openai-whisper` (original) | Slower, no native word timestamps | `faster-whisper` if Whisper is needed |
| `pydantic-settings-yaml` shim | Core `pydantic-settings` 2.x supports YAML directly | `pydantic-settings` 2.14+ with `yaml_file` config |
| `imageio-ffmpeg` bundled binary | Older, may lack filters like `sidechaincompress` | System-installed FFmpeg 7.1+, point MoviePy at it |
| `requests` (sync only) | Older API, no native async, no HTTP/2 | `httpx` |
| stdlib `logging` for this CLI | Verbose setup; this is an app, not a library | `loguru` |
| Auto-upload via YouTube Data API in v1 | Out of scope per PROJECT.md | Manual upload from output folder |

---

## Free-Tier Budget Reconciliation

Cross-checked against PROJECT.md's "1 video/day, $0/month" target:

| Service | Free Tier | Per-video cost | Headroom |
|---|---|---|---|
| Gemini 2.5 Pro (script) | 25 req/day | ~3 calls (script + revision + scene split) | ~8x headroom |
| Gemini 2.5 Flash (metadata, prompts) | 15 RPM, generous daily | ~150 calls (one per scene image prompt + meta) | Comfortable with rate-limit retries |
| Gemini 2.5 Flash Image (Nano Banana) | 500 req/day | ~30-50 (only when NASA+Pexels miss) | ~10x headroom |
| Google Cloud TTS Studio | 1M chars/month | ~21k chars (25-min script) | **47 videos/month** — well above 1/day |
| NASA Image API | Unlimited (no key) | ~100 image searches | Unlimited |
| Pexels API | 200 req/hour, 20k req/month | ~20 calls | Comfortable |

**Conclusion:** All targets achievable on free tiers, **provided** image generation is routed through Nano Banana not Imagen 4.

---

## Version Compatibility Matrix

| Package | Compatible With | Notes |
|---|---|---|
| moviepy 2.2.1 | Python 3.9-3.12 | Listed classifiers stop at 3.11 but 3.12 works in practice |
| google-genai 1.73 | Python 3.9+ | Test with 3.11/3.12 |
| google-cloud-texttospeech 2.36 | Python 3.7+ | Use `v1beta1` client for timepoint support |
| pydantic-settings 2.14 | pydantic 2.7+ | Don't mix with pydantic 1.x |
| typer 0.25 | Python 3.10+ | If on 3.9 (unlikely), pin typer<0.16 |
| Pillow 12.2 | Python 3.10+ | MoviePy 2.2.1 already patched for Pillow 12 API |
| FFmpeg 7.x | n/a | MoviePy 2.2.x has fixes for FFmpeg 7 compat |

**Sentinel pin:** `python = ">=3.11,<3.14"`. Python 3.13 mostly works but a few pkgs lag; 3.12 is the safe lane.

---

## Sources & Verification

| Source | Topics Verified | Confidence |
|---|---|---|
| PyPI page for `moviepy` (Apr 2026) | v2.2.1 latest, Python 3.9-3.11 classifiers | HIGH |
| PyPI page for `google-genai` (Apr 2026) | v1.73.1 (Apr 14 2026), Imagen + Nano Banana support | HIGH |
| PyPI page for `google-cloud-texttospeech` (Apr 2026) | v2.36.0 (Apr 2 2026) | HIGH |
| PyPI page for `typer` (Apr 2026) | v0.25.0 (Apr 26 2026) | HIGH |
| PyPI page for `pydantic-settings` (Apr 2026) | v2.14.0 (Apr 20 2026) | HIGH |
| PyPI page for `Pillow` (Apr 2026) | v12.2.0 (Apr 1 2026) | HIGH |
| Google AI Devs migration guide | `google-generativeai` deprecation in favor of `google-genai` | HIGH |
| Google Cloud TTS release notes | `en-US-Studio-M` -> `en-US-Studio-Q` mapping (Nov 2023) | HIGH |
| Google Cloud TTS pricing page | $160/1M Studio, 1M chars/month free | HIGH |
| Google AI dev forum + 2026 pricing analyses | Imagen 4 has no free tier; Nano Banana = 500 req/day free | HIGH (multiple sources) |
| FFmpeg user mailing list (Nov 2024) | `sidechaincompress` ducking pattern | HIGH |
| GitHub: `Zulko/moviepy#584` | MoviePy single-core bottleneck | HIGH |
| GitHub: `ggml-org/whisper.cpp#958` | whisper.cpp timestamp accuracy concerns | MEDIUM |
| modal.com Whisper variants comparison | faster-whisper vs WhisperX vs whisper.cpp | MEDIUM |
| gyan.dev FFmpeg Windows builds | FFmpeg 7.x release-full build availability | HIGH |

---

*Stack research for: AI YouTube long-form video producer (Python, CPU-only, free-tier)*
*Researched: 2026-04-28*
