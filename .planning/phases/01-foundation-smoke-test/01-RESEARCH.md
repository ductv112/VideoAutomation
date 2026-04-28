# Phase 1: Foundation + Smoke Test - Research

**Researched:** 2026-04-28
**Domain:** Python CLI scaffold + AI content pipeline (Gemini script/plan, Google Cloud Neural2 TTS, faster-whisper forced-alignment, FFmpeg minimal render)
**Confidence:** HIGH (all package APIs verified against current 2026 PyPI / official docs; one gotcha — Neural2 + SSML `<mark>` timepointing — confirmed broken on Google issuetracker, which validates CONTEXT.md's choice of faster-whisper as the primary subtitle source rather than TTS marks)

---

## Summary

Phase 1 is **infrastructure + minimum-viable content stages**. The bulk of decisions are locked in CONTEXT.md (D-01..D-80); this research surfaces the *implementation details* the planner needs to write task-level work.

The phase splits cleanly into two layers:

1. **Infrastructure (`src/infra/*`, `src/config.py`, `src/slug.py`, `src/pipeline.py`):** all phases will depend on these. Built first, tested in isolation against local fixtures (no API calls).
2. **Content stages (`src/stages/*`):** thin wrappers that pull text/audio through `infra/` clients. Each stage writes a deterministic file artifact. Skip-if-exists is enforced by the orchestrator, not the stages themselves.

The smoke test (`python -m src create --quick "abandoned mining station on Europa"`) exercises the full path end-to-end with 5 scenes and ~150 words of script, producing a 60-second MP4 with audible Neural2-J narration and forced-aligned burned-in subtitles using a single placeholder image.

**Primary recommendation:** Build infrastructure layer first (slug, config, cache, retry, quota_log, ffmpeg_wrapper, content_scan) with full unit tests against fixtures. Wire `--dry-run` early — it forces clean separation of "plan calls" from "make calls" and exercises the full orchestrator without burning quota. Only after that is green: implement content stages, ship them with `mock_mode` fixtures, and then run the smoke test against real APIs as a final manual gate.

---

<user_constraints>

## User Constraints (from CONTEXT.md)

### Locked Decisions

The full D-01..D-80 decision list is in `01-CONTEXT.md`. Critical ones the planner MUST honor verbatim:

**CLI / Entry**
- D-01: Single subcommand `python -m src create "<topic>"` (Typer)
- D-02: Flags: `--quick`, `--dry-run`, `--resume`, `--force <stage>`, `--from-stage <n>`
- D-03: `python -m src validate <slug>` reserved (entry point only, body deferred to Phase 4)
- D-04: Exit codes: `0` success, `1` pipeline error, `2` config/setup error, `3` quota refusal, `4` content-scan rejection

**Project Layout (D-05) — exactly this layout, no renaming:**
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
    script.py | plan.py | tts.py | render.py | metadata.py
  infra/
    llm_client.py | tts_client.py | ffmpeg_wrapper.py | cache.py
    retry.py | quota_log.py | content_scan.py
  prompts/
    script_writer.txt | scene_planner.txt | metadata_basic.txt
tests/
  test_slug.py | test_config.py | test_cache.py | test_quota_log.py
pyproject.toml | config.yaml | .env.example | README.md
```

**Stack pins (D-07):**
- Python 3.11 or 3.12 (NOT 3.13, NOT 3.14) — MoviePy 2.x classifiers don't list them.
- google-genai 1.73.x (NOT deprecated `google-generativeai`)
- google-cloud-texttospeech 2.36.x — **must use `v1beta1` client** for any timepointing capability (we use it indirectly via faster-whisper, but the stack pin still applies for future use)
- faster-whisper 1.x with `compute_type="int8"`, `tiny.en` for `--quick`, `base.en` otherwise
- typer 0.25.x, pydantic-settings 2.14.x, diskcache 5.6.3, tenacity (latest), loguru 0.7.3, python-slugify (latest), PyYAML 6.0.2+, python-dotenv 1.0+

**Skip-if-exists (D-12..D-15):**
- Each stage writes to deterministic paths under `output/<slug>/`
- `_run_state.json` records completed stages with input hashes
- Skip = `_run_state.json` says complete AND artifacts exist AND inputs hash matches
- `--force <stage>` invalidates that stage AND all downstream
- `--resume` is implicit when output dir exists

**Cache (D-16..D-19):**
- LLM cache key: `sha256(prompt + model_name + model_version + temperature + seed + stage_name)[:16]`
- TTS cache key: `sha256(text + voice + speaking_rate)`
- 30-day TTL default
- `./cache/` separate from `./output/`

**Retry (D-20..D-24):**
- Retry on 429 / 5xx ONLY, never on 4xx (other than 429)
- Exponential backoff base 1s, max 60s, max 5 attempts
- Token-bucket rate limiters: Gemini Pro = 5 RPM, Gemini Flash = 15 RPM, TTS = 5/sec

**Quota (D-25..D-28):**
- `output/.quota.jsonl` append-only, project-wide (NOT per-video)
- Schema: `{ts, model, stage, video_slug, tokens_in, tokens_out, chars, success, error_code}`
- Pre-flight refuses pipeline start if any model > 80% daily limit, exit code 3, override with `--ignore-quota`

**Variance (D-29..D-33):**
- VAR-01: Scene count uniformly sampled from `[100, 150]`; `--quick` is fixed at 5
- VAR-03: Opening style uniform from `["cold_open", "teaser", "question_hook"]`
- VAR-04: Title formula uniform from 7 patterns (file: `src/prompts/title_formulas.json`)
- `--seed N` flag for reproducibility (default `time_ns()`)

**Script (D-34..D-38):**
- Model `gemini-2.5-pro`
- Output JSON schema (pydantic-validated): `{title_seed, hook_style, acts: [{title, beats: [{text, scene_hint}]}], cliffhanger}`
- 3,400-3,800 words, 3-act, mid-roll cliffhanger ~12-13 min, first-person POV, fictional framing
- `--quick`: 5 scenes, ~150 words total, same structure
- Demonetized-words scan AFTER generation, BEFORE TTS billing — failure = exit 4

**Plan (D-39..D-43):**
- Model `gemini-2.5-flash`
- Output: `{scenes: [{idx, text, image_prompt, mood, duration_sec_estimate, source_hint}]}`
- `source_hint ∈ {nasa, pexels, imagen}` (used in Phase 2; recorded but not acted on in Phase 1)
- `duration_sec_estimate` from word_count / 140 wpm — TTS overrides as truth in next stage

**TTS (D-44..D-49):**
- Voice `en-US-Neural2-J` (NOT Studio-Q from STACK.md — this conflict was resolved in CONTEXT.md initialization based on research/SUMMARY.md Conflict #1; Neural2 is verifiable Neural2-J = deep male, supports `<mark>` SSML, 1M chars/month free)
- Speaking rate 0.93
- Per-scene synthesis (`tts/scene_NNN.wav` + `tts/scene_NNN.json`), never monolithic
- SSML wrap each scene; `<break time="500ms"/>` every 3-5 sentences
- 48000 Hz stereo via `audioConfig.sampleRateHertz: 48000`
- Each scene's actual duration measured via FFprobe → canonical timing for downstream

**Subtitles (D-50..D-54):**
- `faster-whisper` (NOT TTS marks, NOT openai-whisper, NOT whisper.cpp)
- `tiny.en` for `--quick`, `base.en` for production
- `compute_type="int8"`
- Transcribe-and-align: faster-whisper transcribes TTS audio, align tokens to script via difflib for highest accuracy; fall back to raw transcription if alignment confidence < 0.7
- Output: single `subtitles.srt` (concat per-scene SRTs)

**Render (D-55..D-60):**
- Phase 1 = single placeholder image `assets/placeholder.png` (1920x1080 PNG, public-domain NASA starfield)
- Concat per-scene audio → loop image → burn subtitles → final encode
- 1920x1080, 30fps, `libx264 -pix_fmt yuv420p -movflags +faststart`
- Force CFR via `-fps_mode cfr -r 30`; force 48000 Hz audio
- Subtitles via FFmpeg `subtitles=` filter with `assets/fonts/Montserrat-SemiBold.ttf`
- Post-render `ffprobe` validation gate (asserts CFR 30/1, sample_rate 48000, pix_fmt yuv420p) — implemented in Phase 1, used by all phases

**Metadata (D-61..D-63):**
- Phase 1: `title` (Gemini Flash, rotated formula), `description` (3-bullet placeholder), `tags = ["scifi", "space"]`, `requires_altered_content_disclosure: true`, `made_for_kids: false`
- Title formula library: `src/prompts/title_formulas.json` (7 patterns)
- Phase 4 polishes everything else

**Logging (D-64..D-67):**
- Per-video log at `output/<slug>/_run.log` (loguru sink)
- Console: INFO with rich progress
- File: DEBUG, JSON-serialized
- Log every stage start/end with duration; every API call with model+tokens+duration; every cache hit/miss

**Slug (D-68..D-71):**
- `python-slugify`
- ASCII lowercase, max 60 chars, prefix `YYYY-MM-DD-`
- Reject Windows reserved names (`con`, `aux`, `nul`, `prn`, `com1-9`, `lpt1-9`) → numeric suffix
- Tests: emoji, all-special-chars, very long, Windows reserved, duplicates (`-2`, `-3`)

**Tests (D-72..D-76):**
- pytest, no extra plugins
- Unit: `slug.py`, `cache.py`, `quota_log.py`, `content_scan.py`, `config.py`
- One integration smoke: `--dry-run --quick` mocked, asserts planned-API-call summary
- NO real-API E2E in tests — manual smoke verification only
- Clients have `mock_mode` config returning canned fixtures (used by tests + `--dry-run`)

**Error handling (D-77..D-80):**
- Hard-fail: missing API keys, missing FFmpeg, malformed config, content-scan rejection, ffprobe gate failure
- Retry+continue: 429/5xx, TTS per-scene transient
- Degrade-and-log: subtitle alignment confidence < 0.7
- Never swallow exceptions silently

### Claude's Discretion
- Exact JSON schemas for `plan.json`, `script.txt` metadata header, `_run_state.json`
- Exact prompt wording for script writer / scene planner / title formula prompts
- Internal helper function organization within each module
- Specific exception classes (e.g., `QuotaExceededError`, `ContentScanRejectedError`)
- Exact rich.progress styling
- Specific demonetized-words list contents (~30 words from YouTube guides)
- Title formula library wording (7 formulas based on FEATURES.md)

### Deferred Ideas (OUT OF SCOPE)
- Title formula curation (Phase 4 reviews real channels)
- Demonetized-words sophistication / context awareness (Phase 1 = exact-match conservative)
- Mock TTS fixture audio quality (5-second silent WAV stub is fine)
- `python -m src list`, cache GC subcommand, `--analyze` flag — all deferred

</user_constraints>

<phase_requirements>

## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| FOUND-01 | Stage runner with file-based skip-if-exists | §2 Stage runner pattern; `_run_state.json` schema; `output/<slug>/` artifact convention |
| FOUND-02 | CLI entry `python -m src create "topic"` via Typer | §1 Typer MWE; `__main__.py` invocation pattern |
| FOUND-03 | Layered config (`.env` → `config.yaml` → CLI args) via pydantic-settings | §1 pydantic-settings v2 `settings_customise_sources` MWE |
| FOUND-04 | `--quick` and `--dry-run` flags | §4 Test fixtures; `mock_mode` config flag pattern |
| FOUND-05 | `--resume` and `--force <stage>` flags | §2 Stage runner with input-hash invalidation cascade |
| FOUND-06 | Persistent quota log `output/.quota.jsonl` | JSONL append pattern (stdlib `json` + `open(..., "a")`) |
| FOUND-07 | Pre-flight quota check refuses if today > 80% | Filter quota.jsonl by `date.today().isoformat()` prefix; sum per-model |
| FOUND-08 | Content-addressed cache via diskcache | §1 diskcache MWE; cache-key recipe (D-16) |
| FOUND-09 | Retry wrapper via tenacity (1-60s exp, max 5, 429/5xx only) | §1 tenacity MWE with `retry_if_exception_type` |
| FOUND-10 | Per-video log `output/<slug>/_run.log` via loguru | §1 loguru per-video sink pattern |
| FOUND-11 | Windows-safe slug derivation | §1 python-slugify MWE; §7 Windows reserved names handling |
| VAR-01 | Random scene count 100-150 (5 fixed for `--quick`) | `random.randint(100, 150)` seeded by config seed |
| VAR-03 | Opening style randomization | `random.choice([...])` seeded |
| VAR-04 | Title formula rotation | Load `prompts/title_formulas.json`, `random.choice` |
| SCRIPT-01 | 3,400-3,800 word dark sci-fi script via gemini-2.5-pro | §1 google-genai MWE with structured output |
| SCRIPT-02 | Cold-open hook 20-40s | Prompt template instruction (Claude's discretion); enforced via Pydantic length validation post-gen |
| SCRIPT-03 | 3-act structure with mid-roll cliffhanger ~12-13 min | Prompt template instruction; pydantic schema with `acts: List[Act]` of length 3 |
| SCRIPT-04 | First-person POV, fictional framing | Prompt template instruction (per PITFALLS.md #2 — "Disclosing AI content") |
| SCRIPT-05 | Demonetized-words content scan before TTS billing | §1 content_scan MWE (regex over wordlist); `prompts/demonetized_words.txt` |
| SCRIPT-06 | Break script into 100-150 timed scenes via gemini-2.5-flash | §1 google-genai structured output with pydantic response_schema |
| SCRIPT-07 | Each scene specifies source_hint | Part of plan.py output schema (D-42) |
| TTS-01 | en-US-Neural2-J via Google Cloud TTS | §1 google-cloud-texttospeech MWE |
| TTS-02 | Per-scene synthesis at ~140 wpm via speakingRate 0.93 | §1 TTS MWE; loop over scenes |
| TTS-03 | SSML `<break>` every 3-5 sentences | Prompt template instruction OR post-process script before SSML wrap |
| TTS-04 | Word-level subtitle timing via faster-whisper forced-alignment | §1 faster-whisper MWE with `word_timestamps=True` |
| TTS-05 | Force 48000 Hz stereo throughout | `audio_config = AudioConfig(sample_rate_hertz=48000, audio_encoding=LINEAR16)`; FFmpeg `-ar 48000 -ac 2` everywhere |
| TTS-06 | Per-scene retry on TTS failure | §1 tenacity decorator at scene-level (not full-pipeline level) |
| COST-02 | Disk caching for all API responses | §1 diskcache MWE; cache singleton in `infra/cache.py` |

</phase_requirements>

---

## Project Constraints (from CLAUDE.md)

CLAUDE.md auto-generates from project metadata; no per-project conventions overlay yet. Notable directives:

- **GSD workflow:** Edits to repo files must go through a GSD command — agents must not direct-edit. (Not relevant for research; relevant for executor.)
- **Tech stack overlay:** CLAUDE.md restates STACK.md verbatim. CONTEXT.md (D-44 / D-50) supersedes the TTS voice and subtitle-source choices stated in STACK.md.

---

## Standard Stack

### Core (locked in CONTEXT.md / STACK.md — listed here for the planner's convenience)

| Library | Version | Purpose | Status |
|---------|---------|---------|--------|
| google-genai | 1.73.x | Gemini Pro (script) + Gemini Flash (plan, metadata) | `[CITED: pypi.org/project/google-genai]` 1.73.1 published Apr 14 2026 |
| google-cloud-texttospeech | 2.36.x (use `v1beta1` client) | Neural2-J synthesis | `[CITED: pypi.org/project/google-cloud-texttospeech]` 2.36.0 published Apr 2 2026 |
| faster-whisper | 1.x | Forced-alignment of TTS audio | `[CITED: github.com/SYSTRAN/faster-whisper]` |
| typer | 0.25.x | CLI | `[CITED: pypi.org/project/typer]` 0.25.0 published Apr 26 2026 |
| pydantic-settings | 2.14.x | Layered config | `[CITED: pypi.org/project/pydantic-settings]` 2.14.0 published Apr 20 2026 |
| diskcache | 5.6.3 | Content-addressed cache | `[CITED: pypi.org/project/diskcache]` |
| tenacity | latest (>=9.0) | Retry decorator | `[CITED: github.com/jd/tenacity]` |
| loguru | 0.7.3 | Logging | `[CITED: pypi.org/project/loguru]` |
| python-slugify | latest | Slug derivation | `[CITED: pypi.org/project/python-slugify]` |
| PyYAML | 6.0.2+ | YAML parser | Stable, no version concerns |
| python-dotenv | 1.0+ | `.env` loading | Stable |
| pydantic | 2.7+ | Data models (Scene/Script/Plan) | Pulled by pydantic-settings |
| moviepy | 2.2.1 | NOT USED in Phase 1 — declared in pyproject for Phase 3 | `[CITED: pypi.org/project/moviepy]` |
| Pillow | 12.2.x | NOT USED in Phase 1 — for Phase 2/4 | `[CITED: pypi.org/project/Pillow]` |
| httpx | 0.27+ | NOT USED in Phase 1 — for Phase 2 | Stable |

### Phase 1 actually-used set (subset; what the executor will `import`)

```
google-genai, google-cloud-texttospeech, faster-whisper,
typer, pydantic, pydantic-settings, pyyaml, python-dotenv,
diskcache, tenacity, loguru, python-slugify
+ pytest (dev)
```

MoviePy / Pillow / httpx ship in `pyproject.toml` but are not imported by Phase 1 code — they're declared so Phase 2/3 can `git pull` and not need to refresh deps.

### Don't Hand-Roll (Phase 1)

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| YAML+env+CLI config layering | Custom merge of `os.environ` + `yaml.safe_load` + `argparse.Namespace` | `pydantic-settings` `settings_customise_sources` | Type validation + precedence handling for free; battle-tested |
| Disk cache with TTL | `pickle.dump` + `os.path.exists` checks | `diskcache.Cache` | Concurrent-safe SQLite under the hood; eviction; size cap; TTL |
| Exponential backoff with jitter | `time.sleep(2**attempt)` loop | `tenacity` decorator | Composable retry predicates (only 429/5xx); jitter built in; no custom retry-state |
| Slug from arbitrary user text | Regex character substitution | `python-slugify` + Windows reserved-name post-pass | Handles unicode normalization, transliteration, length capping; battle-tested against adversarial input |
| Structured logging with file rotation | stdlib `logging.handlers.RotatingFileHandler` setup | `loguru` `logger.add(path)` | One line; auto-rotation; backtraces with locals; thread-safe |
| Subtitle word-alignment from audio | Phoneme analysis with librosa | `faster-whisper` with `word_timestamps=True` | Alignment confidence is the standard accuracy metric; CTranslate2 int8 inference is fast on CPU |
| FFmpeg subprocess argument building | `f"-i {path} -filter ..."` string templates | Argument list `["ffmpeg", "-i", str(path), ...]` (still a small wrapper, not a string-template) | Avoid shell injection (PITFALLS.md security #4); list-form is safer with `shell=False` |
| SSML construction | f-string concatenation | `xml.etree.ElementTree` for `<speak>`, but accept that ElementTree's `<break time="500ms"/>` and `<mark/>` are simple enough that f-string with explicit XML escaping (`xml.sax.saxutils.escape`) is acceptable for Phase 1 | Decision left to Claude's discretion (D in CONTEXT.md) — both are fine; recommend f-string + `escape` for simplicity |
| JSONL append-only log | `csv` module | stdlib `json.dumps` + `open("a")` writes one line | JSONL is just `json.dumps(obj) + "\n"`; do not pull a "JSONL" library |

---

## 1. Library Minimum-Working-Examples

Each subsection is the *smallest* canonical pattern. The executor expands these.

### 1.1 google-genai 1.73 (Gemini Pro for script, Flash for plan/metadata)

`[VERIFIED: WebSearch + googleapis/python-genai docs]` Client init pattern is `genai.Client()` (NOT `genai.GenerativeModel(...)` — that's the old `google-generativeai` API):

```python
# infra/llm_client.py (sketch)
from google import genai
from google.genai import types
import os

# API key auto-pulled from GEMINI_API_KEY env var (or pass api_key= explicitly)
_client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

def generate_text(model: str, prompt: str, *, temperature: float = 0.7) -> str:
    """Single-shot text generation. Caller wraps in cache + retry."""
    resp = _client.models.generate_content(
        model=model,                       # "gemini-2.5-pro" or "gemini-2.5-flash"
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=temperature,
            response_mime_type="text/plain",  # or "application/json" for structured
        ),
    )
    return resp.text
```

**Structured output (used by `plan.py` to enforce JSON schema):**

```python
# Pydantic model the response must conform to
from pydantic import BaseModel
class Scene(BaseModel):
    idx: int
    text: str
    image_prompt: str
    mood: str
    duration_sec_estimate: float
    source_hint: str  # 'nasa' | 'pexels' | 'imagen'
class ScenePlan(BaseModel):
    scenes: list[Scene]

resp = _client.models.generate_content(
    model="gemini-2.5-flash",
    contents=prompt_text,
    config=types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=ScenePlan,        # pass pydantic class directly
    ),
)
plan: ScenePlan = resp.parsed              # pre-parsed, type-safe
```

**Quirks / gotchas:**
- The new SDK uses `client.models.generate_content`, NOT `model.generate_content`. There is no per-model "GenerativeModel" object.
- `resp.text` is the convenience accessor; `resp.candidates[0].content.parts[0].text` is the long form.
- `resp.usage_metadata` has `prompt_token_count`, `candidates_token_count`, `total_token_count` — pipe these into `quota_log.py`.
- Errors: import from `google.genai.errors` — `ClientError`, `ServerError`, `APIError`. The `429 RESOURCE_EXHAUSTED` raises `ClientError` with `code=429` (per `googleapis/python-genai#17`).
- Do NOT mix `google.generativeai` and `google.genai` imports — they are different packages.

### 1.2 google-cloud-texttospeech 2.36 (Neural2-J synthesis)

`[VERIFIED: WebSearch + cloud.google.com/text-to-speech/docs]` We use the **stable v1 client** for synthesis (Neural2 is in v1). The `v1beta1` client is required ONLY if we want SSML mark timepoints — and CONTEXT.md D-50 routes around that via faster-whisper, so v1 is enough for Phase 1.

```python
# infra/tts_client.py (sketch)
from google.cloud import texttospeech_v1 as tts  # stable client
from xml.sax.saxutils import escape as xml_escape

_client = tts.TextToSpeechClient()  # auto-loads GOOGLE_APPLICATION_CREDENTIALS

def synthesize_scene(scene_text: str, voice: str = "en-US-Neural2-J",
                     speaking_rate: float = 0.93) -> bytes:
    """Returns LINEAR16 WAV bytes at 48000 Hz mono.
    Caller writes to disk; caller wraps in cache + retry + per-scene retry."""
    # Wrap in SSML; escape user content
    ssml = f"<speak>{xml_escape(scene_text)}</speak>"

    response = _client.synthesize_speech(
        input=tts.SynthesisInput(ssml=ssml),
        voice=tts.VoiceSelectionParams(
            language_code="en-US",
            name=voice,                              # "en-US-Neural2-J"
        ),
        audio_config=tts.AudioConfig(
            audio_encoding=tts.AudioEncoding.LINEAR16,
            sample_rate_hertz=48000,                 # D-48: force 48000 Hz
            speaking_rate=speaking_rate,             # 0.93 per D-45
        ),
    )
    return response.audio_content  # raw WAV bytes (LINEAR16)
```

**Quirks / gotchas:**
- `LINEAR16` returns mono (1 channel). To get **stereo 48000 Hz** as required by D-48 + TTS-05, post-process via FFmpeg `-ac 2` when concatenating into the render pipeline (or in `ffmpeg_wrapper.duration_of` / probe step). Single-source mono → stereo is a one-flag FFmpeg conversion, no quality cost.
- Auth: `GOOGLE_APPLICATION_CREDENTIALS` env var pointing to a service-account JSON file. The `python-dotenv` load happens in `config.py`; pydantic-settings reads it as a `Path`.
- 5,000 byte limit per `synthesize` request (`[CITED: cloud.google.com/text-to-speech/quotas]`). Per-scene synthesis (~200 chars/scene at 5 scenes for `--quick`, ~21k chars / 100-150 scenes ≈ ~150-220 chars/scene at full) is well under the limit. Validate scene length pre-flight; reject if any scene > 4500 chars (safety margin).
- SSML wrapping is **mandatory** to enable `<break>` insertion (D-47) and to escape XML-unsafe chars in user content. `xml.sax.saxutils.escape` is enough for `& < >`; quotes don't need escaping inside a tag *body*.
- Neural2-J + `<mark>` SSML timepointing is **broken** as of Aug 2024 per `[CITED: issuetracker.google.com/issues/243702062]`. This is exactly why CONTEXT.md D-50 chose faster-whisper. Do NOT attempt to use TTS marks for Phase 1 subtitles.

**FFmpeg duration probe (used to write `tts/scene_NNN.json` per D-49):**

```python
# infra/ffmpeg_wrapper.py
import subprocess, json
def probe_duration_seconds(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "json", str(path)],
        check=True, capture_output=True, text=True,
    ).stdout
    return float(json.loads(out)["format"]["duration"])
```

### 1.3 faster-whisper 1.x (forced-alignment of TTS audio)

`[VERIFIED: WebSearch + github.com/SYSTRAN/faster-whisper]`

```python
# stages/tts.py — subtitle alignment after audio synthesis
from faster_whisper import WhisperModel

# Lazy-loaded singleton; ~75 MB for tiny.en, ~150 MB for base.en
_model = None
def _get_model(name: str = "tiny.en") -> WhisperModel:
    global _model
    if _model is None:
        _model = WhisperModel(name, device="cpu", compute_type="int8")
    return _model

def transcribe_with_word_timestamps(audio_path: Path, model_name: str = "tiny.en"):
    """Returns iterable of (word_text, start_sec, end_sec) tuples."""
    model = _get_model(model_name)
    segments, info = model.transcribe(
        str(audio_path),
        word_timestamps=True,
        language="en",
        beam_size=1,                # smaller beam = faster, fine for forced-align
        vad_filter=False,           # we generated the audio; no leading silence to trim
    )
    for segment in segments:        # segments is a *generator* (lazy)
        for word in segment.words:
            yield (word.word.strip(), word.start, word.end)
```

**Quirks / gotchas:**
- `segments` is a **generator**. If you iterate twice you get nothing the second time. Materialize to `list(segments)` if you need to.
- First call downloads the model from HuggingFace into `~/.cache/huggingface/hub/`. ~75 MB for `tiny.en`. The first run on a fresh machine is slow; subsequent runs are instant. Plan for this in the smoke test.
- `compute_type="int8"` is mandatory for CPU per CONTEXT.md D-52. `float16` requires CUDA.
- Word `.start` / `.end` are seconds (float). Cumulate per-scene by adding the per-scene `start_offset_in_full_audio` when building the final `subtitles.srt`.
- **Transcribe-and-align algorithm (D-53):** the model returns transcribed *audio*; the script we sent to TTS is the *intent*. Use `difflib.SequenceMatcher` to align tokens:
  ```python
  import difflib
  def align(script_tokens: list[str], whisper_tokens: list[tuple[str, float, float]]):
      """Returns (script_token, start, end) by matching against whisper output."""
      sm = difflib.SequenceMatcher(
          a=[t.lower() for t in script_tokens],
          b=[w[0].lower() for w in whisper_tokens],
      )
      out = []
      for tag, i1, i2, j1, j2 in sm.get_opcodes():
          if tag == "equal":
              for offset in range(i2 - i1):
                  s, e = whisper_tokens[j1 + offset][1], whisper_tokens[j1 + offset][2]
                  out.append((script_tokens[i1 + offset], s, e))
          # 'replace' / 'insert' / 'delete' — log as drift; degrade gracefully (D-79)
      return out
  # Confidence = len(equal_matches) / len(script_tokens). If <0.7, fall back to whisper-only SRT.
  ```
- Use the `srt` Python package for SRT formatting:
  ```python
  import srt, datetime
  subs = [srt.Subtitle(index=i, start=datetime.timedelta(seconds=s),
                       end=datetime.timedelta(seconds=e), content=text)
          for i, (text, s, e) in enumerate(grouped_lines, 1)]
  Path("subtitles.srt").write_text(srt.compose(subs), encoding="utf-8")
  ```

### 1.4 typer 0.25 (CLI)

```python
# src/cli.py
import typer
from typing import Optional
app = typer.Typer(no_args_is_help=True, add_completion=False)

@app.command()
def create(
    topic: str = typer.Argument(..., help="Topic seed for the video"),
    quick: bool = typer.Option(False, "--quick", help="60s test video"),
    dry_run: bool = typer.Option(False, "--dry-run", help="No API calls; print plan + quota estimate"),
    resume: bool = typer.Option(False, "--resume", help="Skip already-completed stages"),
    force: Optional[str] = typer.Option(None, "--force", help="Re-run named stage and downstream"),
    from_stage: Optional[int] = typer.Option(None, "--from-stage", help="Continue from stage N"),
    seed: Optional[int] = typer.Option(None, "--seed", help="Variance seed (default: time_ns)"),
    ignore_quota: bool = typer.Option(False, "--ignore-quota", help="Override quota refusal"),
):
    """Generate a sci-fi video from a topic seed."""
    from src.pipeline import run_pipeline
    exit_code = run_pipeline(
        topic=topic, quick=quick, dry_run=dry_run, resume=resume,
        force=force, from_stage=from_stage, seed=seed, ignore_quota=ignore_quota,
    )
    raise typer.Exit(code=exit_code)

@app.command()
def validate(slug: str):
    """Validate a finished video. (Phase 4)"""
    typer.echo("validate: deferred to Phase 4")
    raise typer.Exit(code=0)

@app.command()
def quota():
    """Show today's API usage."""
    from src.infra.quota_log import summarize_today
    typer.echo(summarize_today())

# src/__main__.py
from src.cli import app
if __name__ == "__main__":
    app()
```

**Quirks / gotchas:**
- `typer.Exit(code=N)` — use this, not `sys.exit(N)`, for testability.
- `add_completion=False` suppresses the `--install-completion` / `--show-completion` boilerplate.
- For Typer 0.16+ the `[all]` extra is no longer needed; `rich` is a soft dependency. Pin `typer>=0.25,<1`. (Even though STACK.md mentions `typer[all]`, it's not required at 0.25.)

### 1.5 pydantic-settings 2.14 (layered config)

`[VERIFIED: WebSearch + docs.pydantic.dev]` Use `settings_customise_sources` to merge sources with **earlier sources winning**:

```python
# src/config.py
from pathlib import Path
from typing import Tuple, Type
from pydantic import Field
from pydantic_settings import (
    BaseSettings, SettingsConfigDict,
    PydanticBaseSettingsSource, YamlConfigSettingsSource,
)

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        yaml_file="config.yaml",
        extra="ignore",          # tolerate unknown fields in yaml
    )

    # SECRETS — env-only (never in yaml)
    gemini_api_key: str = Field(..., alias="GEMINI_API_KEY")
    google_application_credentials: Path = Field(..., alias="GOOGLE_APPLICATION_CREDENTIALS")
    nasa_api_key: str | None = Field(None, alias="NASA_API_KEY")
    pexels_api_key: str | None = Field(None, alias="PEXELS_API_KEY")

    # BEHAVIOR — yaml + defaults
    voice: str = "en-US-Neural2-J"
    speaking_rate: float = 0.93
    quick_duration_sec: int = 60
    target_duration_sec: int = 1500
    output_dir: Path = Path("./output")
    cache_dir: Path = Path("./cache")
    quota_warn_threshold: float = 0.80
    scene_min: int = 100
    scene_max: int = 150
    whisper_model_quick: str = "tiny.en"
    whisper_model_full: str = "base.en"
    whisper_compute_type: str = "int8"
    log_level_console: str = "INFO"
    log_level_file: str = "DEBUG"

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: Type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> Tuple[PydanticBaseSettingsSource, ...]:
        """Priority high→low: CLI args (init) > env > .env > config.yaml > defaults."""
        return (
            init_settings,                         # CLI overrides via Settings(field=val)
            env_settings,                          # OS env
            dotenv_settings,                       # .env
            YamlConfigSettingsSource(settings_cls),# config.yaml
        )
```

**Quirks / gotchas:**
- Sources tuple order is **highest→lowest priority**. The first source to provide a key wins.
- `YamlConfigSettingsSource` is part of pydantic-settings 2.x core; do NOT install `pydantic-settings-yaml` (deprecated shim).
- For a missing required field (e.g. `gemini_api_key`), pydantic raises `ValidationError`. Catch in `cli.py` and exit with code 2 (D-04, D-11).
- CLI args go through `init_settings`: from `pipeline.py`, do `Settings(quick_duration_sec=60)` if `--quick` is set, etc. Or pass a kwargs dict.
- API keys must NEVER appear in `config.yaml`. Enforce by inspection during code review (no dedicated tool).

### 1.6 diskcache 5.6.3 (content-addressed cache)

```python
# src/infra/cache.py
import hashlib, json
from pathlib import Path
from diskcache import Cache

_cache: Cache | None = None
def get_cache(cache_dir: Path = Path("./cache")) -> Cache:
    global _cache
    if _cache is None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        _cache = Cache(str(cache_dir), size_limit=int(10e9))  # 10 GB cap
    return _cache

def cache_key_llm(prompt: str, model: str, temperature: float, seed: int, stage: str) -> str:
    """D-16: sha256(prompt + model + version + temperature + seed + stage)[:16]"""
    h = hashlib.sha256()
    for part in [prompt, model, str(temperature), str(seed), stage]:
        h.update(part.encode("utf-8"))
        h.update(b"|")
    return h.hexdigest()[:16]

def cache_key_tts(text: str, voice: str, speaking_rate: float) -> str:
    """D-19: sha256(text + voice + speaking_rate)"""
    h = hashlib.sha256()
    h.update(text.encode("utf-8"))
    h.update(f"|{voice}|{speaking_rate}".encode("utf-8"))
    return h.hexdigest()[:16]

# Usage:
def cached_call(key: str, ttl_seconds: int, fn, *args, **kwargs):
    cache = get_cache()
    if key in cache:
        return cache[key]
    result = fn(*args, **kwargs)
    cache.set(key, result, expire=ttl_seconds)
    return result
```

**Quirks / gotchas:**
- `diskcache.Cache` is **process-safe** (uses SQLite WAL). Multiple `python -m src create ...` invocations can share the cache.
- `expire=` is in **seconds**. 30 days = `30 * 86400 = 2_592_000`.
- Values must be picklable. For `bytes` (TTS audio), pickle is fine. For pydantic models (Plan, Script), use `model_dump()` → JSON string before caching, or pickle the model directly (works in pydantic v2).
- `size_limit=10e9` (10 GB) is a generous cap. Manual GC: `cache.expire()` (purges expired) and `cache.cull()` (LRU eviction to size limit). Add `python -m src cache clear` later if needed.
- The cache key recipe in CONTEXT.md (D-16) explicitly includes `model_version` — but the LLM API doesn't expose a version distinct from the model name. Treat `model_name` as `model + "@" + version`, where version is a string the executor wires via config (e.g. `gemini-2.5-pro@2026-04` if Google ever surfaces it; otherwise just `gemini-2.5-pro`). Document this in code comments.

### 1.7 tenacity (retry decorator)

`[VERIFIED: WebSearch + github.com/jd/tenacity]`

```python
# src/infra/retry.py
from tenacity import (
    retry, stop_after_attempt, wait_exponential, wait_random,
    retry_if_exception, before_sleep_log,
)
from google.genai import errors as genai_errors
from google.api_core import exceptions as gcloud_errors  # for TTS client
import httpx
from loguru import logger

def _is_transient(exc: BaseException) -> bool:
    """Retry only on 429 / 5xx (D-20). Never on 4xx other than 429."""
    if isinstance(exc, genai_errors.ClientError):
        return getattr(exc, "code", 0) == 429
    if isinstance(exc, genai_errors.ServerError):
        return True
    if isinstance(exc, gcloud_errors.ResourceExhausted):
        return True
    if isinstance(exc, gcloud_errors.ServiceUnavailable):
        return True
    if isinstance(exc, gcloud_errors.DeadlineExceeded):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        s = exc.response.status_code
        return s == 429 or 500 <= s < 600
    if isinstance(exc, (httpx.TimeoutException, httpx.NetworkError)):
        return True
    return False

# Decorator factory — apply per call site
def with_api_retry(label: str):
    return retry(
        retry=retry_if_exception(_is_transient),
        wait=wait_exponential(multiplier=1, min=1, max=60) + wait_random(0, 2),
        stop=stop_after_attempt(5),
        before_sleep=before_sleep_log(logger, "WARNING"),
        reraise=True,
    )
```

**Quirks / gotchas:**
- `wait_exponential(multiplier=1, min=1, max=60)` produces 1, 2, 4, 8, 16... capped at 60s — matches D-21.
- `+ wait_random(0, 2)` adds jitter (anti-thundering-herd; recommended by Google Cloud's 429 doc).
- `reraise=True` — without this, tenacity wraps in a `RetryError` masking the underlying cause. Always reraise for production.
- `before_sleep_log` is the loguru-friendly hook; alternatively use `before_sleep=lambda rs: logger.warning(...)`.
- Token-bucket rate limiters (D-22..D-24) are **separate from retry** — they're a pre-API gate. Implement as a small class:
  ```python
  import time, threading
  class TokenBucket:
      def __init__(self, rate_per_sec: float, capacity: int):
          self.rate, self.capacity, self.tokens = rate_per_sec, capacity, capacity
          self.last = time.monotonic(); self.lock = threading.Lock()
      def take(self):
          with self.lock:
              now = time.monotonic()
              self.tokens = min(self.capacity, self.tokens + (now - self.last) * self.rate)
              self.last = now
              if self.tokens < 1:
                  sleep_for = (1 - self.tokens) / self.rate
                  time.sleep(sleep_for); self.tokens = 0
              else:
                  self.tokens -= 1
  ```
  Pre-instantiate one bucket per API surface: `gemini_pro_bucket = TokenBucket(5/60, 5)` (5 RPM = 5/60 per second, capacity 5).

### 1.8 loguru 0.7.3 (per-video logging)

```python
# Wherever the pipeline starts a run for a slug:
from loguru import logger
import sys

def setup_logging(slug_dir: Path, console_level: str = "INFO", file_level: str = "DEBUG") -> int:
    """Returns a sink ID; caller stores it and removes via logger.remove(sink_id) on completion
    (otherwise sinks accumulate on multi-slug runs in tests)."""
    logger.remove()  # remove default stderr sink
    logger.add(
        sys.stderr,
        level=console_level,
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | {message}",
        colorize=True,
    )
    sink_id = logger.add(
        slug_dir / "_run.log",
        level=file_level,
        rotation="10 MB",
        retention=5,
        serialize=True,            # JSON-serialized per D-66
        backtrace=True,
        diagnose=True,             # variable values in tracebacks
        enqueue=True,              # thread/process-safe
    )
    return sink_id
```

**Quirks / gotchas:**
- Always `logger.remove()` first — the default sink is `sys.stderr` at DEBUG, which double-prints on console.
- `serialize=True` writes JSON lines to the file — perfect for grepability (D-66).
- `enqueue=True` is mandatory if any code path uses `concurrent.futures` or threads (Phase 2 will).
- Loguru is a singleton — to scope to a slug, hold the `sink_id` and remove it at end-of-run. Do this inside a `try/finally` block in `pipeline.py`.

### 1.9 python-slugify

```python
# src/slug.py
from slugify import slugify
from datetime import date
from pathlib import Path

WIN_RESERVED = {"con", "prn", "aux", "nul",
                *{f"com{i}" for i in range(1, 10)},
                *{f"lpt{i}" for i in range(1, 10)}}

def derive_slug(text: str, *, output_root: Path, max_len: int = 60) -> str:
    """D-69, D-70, D-71."""
    base = slugify(text, max_length=max_len, lowercase=True,
                   word_boundary=True, separator="-")
    if not base:
        base = "untitled"
    if base in WIN_RESERVED:
        base = base + "-x"
    dated = f"{date.today():%Y-%m-%d}-{base}"
    # Cap final length again (date prefix adds 11 chars)
    dated = dated[:max_len + 11]
    # Disambiguate duplicates
    candidate = dated
    n = 2
    while (output_root / candidate).exists():
        candidate = f"{dated}-{n}"
        n += 1
    return candidate
```

**Quirks / gotchas:**
- `python-slugify` handles Unicode normalization (emoji → discarded; accented chars → ASCII transliteration).
- Empty input (e.g., topic = `"😀😀😀"` after stripping non-ASCII → `""`) — fall back to `"untitled"`.
- Windows reserved names check is case-insensitive but slugified output is already lowercase, so a simple `in` check suffices.
- Test cases (D-71): `""`, `"😀"`, `"con"`, `"a" * 1000`, `"abandoned mining station on Europa"` (twice = should yield `-2` suffix).

### 1.10 content_scan (demonetized words)

```python
# src/infra/content_scan.py
import re
from pathlib import Path

class ContentScanRejected(Exception):
    def __init__(self, hits: list[str]):
        self.hits = hits
        super().__init__(f"Demonetized words detected: {hits}")

def load_blocklist(path: Path = Path("src/prompts/demonetized_words.txt")) -> list[str]:
    return [w.strip().lower() for w in path.read_text().splitlines()
            if w.strip() and not w.startswith("#")]

def scan(script_text: str, blocklist: list[str]) -> list[str]:
    """Returns list of hit words (case-insensitive whole-word match)."""
    hits = []
    text_lower = script_text.lower()
    for word in blocklist:
        # whole-word match — \b works for ASCII words
        if re.search(rf"\b{re.escape(word)}\b", text_lower):
            hits.append(word)
    return hits

def assert_clean(script_text: str, blocklist: list[str]):
    hits = scan(script_text, blocklist)
    if hits:
        raise ContentScanRejected(hits)
```

**Quirks / gotchas:**
- Blocklist is exact-match per CONTEXT.md "Deferred Ideas" — no context awareness in Phase 1.
- Multi-word phrases ("torn apart") need slightly different regex: `re.escape(word)` then check the whole phrase. The above handles this implicitly because `re.escape("torn apart") = "torn\ apart"`, but `\b` boundaries assume single tokens. For phrases, use `\btorn\ apart\b` — the `\b` only fires at the outer edges, which is correct.
- Starter ~30-word list (Claude's discretion; draft to be reviewed):
  ```
  # graphic violence
  blood, gore, gory, slaughter, mutilate, mutilation, dismember, decapitate
  # body horror (most aggressive — soften via prompt instead)
  intestine, intestines, eyeball, brain-matter, melted-skin
  # explicit harm
  rape, raped, raping, molest, molested
  # suicide
  suicide, suicidal, kill-himself, kill-herself, kill-myself, hanged-himself
  # slurs (any racial/ethnic — leave to drafting)
  # child distress (PITFALLS.md #7 2026 update)
  child-screaming, baby-crying, infant-dying
  ```
- File path: `src/prompts/demonetized_words.txt`. Comments via `#`.

---

## 2. Stage Runner Pattern (skip-if-exists with content-hash invalidation)

### 2.1 The `_run_state.json` format

```json
{
  "slug": "2026-04-28-abandoned-mining-station-on-europa",
  "topic": "abandoned mining station on Europa",
  "seed": 17244089632919000,
  "quick": true,
  "started_at": "2026-04-28T14:32:11Z",
  "stages": {
    "script":   {"status": "complete", "completed_at": "...", "input_hash": "abc123...", "outputs": ["script.txt"]},
    "plan":     {"status": "complete", "completed_at": "...", "input_hash": "def456...", "outputs": ["plan.json"]},
    "tts":      {"status": "complete", "completed_at": "...", "input_hash": "ghi789...", "outputs": ["tts/scene_001.wav", ...]},
    "render":   {"status": "pending"},
    "metadata": {"status": "pending"}
  }
}
```

### 2.2 Stage interface

```python
# src/pipeline.py
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
import hashlib, json, datetime as dt

@dataclass
class StageContext:
    slug_dir: Path
    settings: "Settings"
    cache: "diskcache.Cache"
    quota_log: "QuotaLog"
    seed: int
    quick: bool
    dry_run: bool

@dataclass
class StageResult:
    success: bool
    outputs: list[Path]
    error: str | None = None

@dataclass
class Stage:
    name: str
    depends_on: list[str]                      # for invalidation cascade
    inputs: Callable[[StageContext], list[Path]]    # for input hashing
    outputs: Callable[[StageContext], list[Path]]   # for skip-if-exists check
    run: Callable[[StageContext], StageResult]

# Stage registry (ordered)
STAGES: list[Stage] = [
    Stage(name="script",   depends_on=[],          ...),
    Stage(name="plan",     depends_on=["script"],  ...),
    Stage(name="tts",      depends_on=["plan"],    ...),
    Stage(name="render",   depends_on=["tts"],     ...),
    Stage(name="metadata", depends_on=["script"],  ...),  # parallel to tts/render in theory; sequential in Phase 1
]
```

### 2.3 Skip decision (D-13)

```python
def should_skip(stage: Stage, ctx: StageContext, run_state: dict, force: set[str]) -> bool:
    if stage.name in force:
        return False
    record = run_state.get("stages", {}).get(stage.name, {})
    if record.get("status") != "complete":
        return False
    # All declared outputs must exist
    for out in stage.outputs(ctx):
        if not out.exists():
            return False
    # Inputs hash unchanged
    current_hash = hash_inputs(stage.inputs(ctx))
    if record.get("input_hash") != current_hash:
        return False
    return True

def hash_inputs(paths: list[Path]) -> str:
    h = hashlib.sha256()
    for p in sorted(paths):                # deterministic order
        h.update(p.name.encode())
        if p.exists() and p.is_file():
            h.update(p.read_bytes())
    return h.hexdigest()
```

### 2.4 `--force` cascade (D-14)

```python
def expand_force(force: str | None) -> set[str]:
    """--force <stage> invalidates that stage AND all downstream."""
    if not force:
        return set()
    invalidated = {force}
    # Walk forward through STAGES
    seen_target = False
    for stage in STAGES:
        if stage.name == force:
            seen_target = True
            continue
        if seen_target and force in stage.depends_on or any(d in invalidated for d in stage.depends_on):
            invalidated.add(stage.name)
    return invalidated
```

### 2.5 `--dry-run` mode

`--dry-run` walks every stage and asks each one to produce a "plan" — what API calls it *would* make, what inputs it would read, what outputs it would write — without invoking the real client. The `mock_mode` config flag in clients (D-76) returns deterministic fixtures.

```python
# clients honor settings.mock_mode (or pipeline_ctx.dry_run)
def synthesize_scene(scene_text, ..., *, mock_mode: bool = False):
    if mock_mode:
        return fixture_silent_wav_5s()      # tests/fixtures/silent_5s_48k.wav
    return _real_call(...)
```

A planned dry-run output (printed on `--dry-run`):

```
PLANNED CALLS for "abandoned mining station on Europa" (--quick)
  script:    1× gemini-2.5-pro (~3500 tokens out)
  plan:      1× gemini-2.5-flash (~2500 tokens in/out, structured JSON)
  tts:       5× neural2-J synthesize (~150 chars total)
  metadata:  1× gemini-2.5-flash (~150 tokens out)
QUOTA ESTIMATE
  Today's gemini-2.5-pro:  1 of 25 (4%)
  Today's gemini-2.5-flash: 2 of ~1500 (0.1%)
  Today's tts chars:       150 of 33333 (0.5%)
  → Quota OK. Pipeline would proceed.
```

---

## 3. FFmpeg Minimal Smoke Render Command

`[VERIFIED: WebSearch + ffmpeg.media docs + PITFALLS.md #14]`

The Phase 1 render: take per-scene `.wav` files, concatenate them into one full audio track, loop the placeholder image to that audio's duration, burn the SRT subtitles, and produce the final MP4.

### 3.1 Three-step subprocess plan

**Step 1: Concat per-scene audio into `narration.wav`** — using FFmpeg concat demuxer (lossless if all scenes have matching codec/rate, which they do since we forced 48000 Hz LINEAR16):

```python
# Build a concat list file
list_file = slug_dir / "_concat_audio.txt"
list_file.write_text("\n".join(
    f"file '{p.resolve().as_posix()}'"     # forward slashes; quote
    for p in sorted(slug_dir.glob("tts/scene_*.wav"))
))

subprocess.run([
    "ffmpeg", "-y",                         # -y = overwrite
    "-f", "concat", "-safe", "0",
    "-i", str(list_file),
    "-c:a", "pcm_s16le",                    # keep LINEAR16, no re-encode
    "-ar", "48000", "-ac", "2",             # mono → stereo
    str(slug_dir / "_narration.wav"),
], check=True)
```

**Step 2: Loop image to audio duration + render with subtitles burned in**

```python
sub_path = (slug_dir / "subtitles.srt").resolve().as_posix()
# Escape colons (Windows drive letters) for the subtitles= filter.
# On Windows, "C:/path/x.srt" must become "C\\:/path/x.srt" inside the filter.
sub_path_ff = sub_path.replace(":", r"\:")

font_dir = Path("assets/fonts").resolve().as_posix().replace(":", r"\:")
img_path = (Path("assets/placeholder.png")).resolve().as_posix()
nar_path = (slug_dir / "_narration.wav").resolve().as_posix()

subprocess.run([
    "ffmpeg", "-y",
    "-loop", "1", "-framerate", "30", "-i", img_path,    # input 0: looped image
    "-i", nar_path,                                       # input 1: audio (sets duration)
    "-vf",
    f"scale=1920:1080:force_original_aspect_ratio=decrease,"
    f"pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black,"
    f"subtitles='{sub_path_ff}':fontsdir='{font_dir}':"
    f"force_style='FontName=Montserrat SemiBold,FontSize=24,PrimaryColour=&HFFFFFF&,"
    f"OutlineColour=&H000000&,Outline=2,Alignment=2,MarginV=80'",
    "-shortest",                                          # stop when audio ends
    "-c:v", "libx264",
    "-preset", "fast",                                    # smoke test → fast
    "-crf", "23",
    "-pix_fmt", "yuv420p",                                # PITFALLS.md #14
    "-color_range", "tv",
    "-profile:v", "high", "-level", "4.0",
    "-r", "30", "-fps_mode", "cfr",                       # PITFALLS.md #3 — force CFR
    "-c:a", "aac", "-b:a", "192k",
    "-ar", "48000", "-ac", "2",                           # PITFALLS.md #3 — force 48k stereo
    "-movflags", "+faststart",                            # YouTube prefers
    str(slug_dir / "video.mp4"),
], check=True)
```

**Step 3: ffprobe gate (D-60, PITFALLS.md #3)**

```python
def assert_render_quality(video_path: Path):
    out = subprocess.run([
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=r_frame_rate,pix_fmt",
        "-of", "json", str(video_path),
    ], check=True, capture_output=True, text=True).stdout
    v = json.loads(out)["streams"][0]
    assert v["r_frame_rate"] == "30/1", f"Bad frame rate: {v['r_frame_rate']}"
    assert v["pix_fmt"] == "yuv420p",   f"Bad pix_fmt: {v['pix_fmt']}"

    out_a = subprocess.run([
        "ffprobe", "-v", "error",
        "-select_streams", "a:0",
        "-show_entries", "stream=sample_rate",
        "-of", "json", str(video_path),
    ], check=True, capture_output=True, text=True).stdout
    a = json.loads(out_a)["streams"][0]
    assert a["sample_rate"] == "48000", f"Bad sample_rate: {a['sample_rate']}"
```

### 3.2 FFmpeg gotchas specific to this command

**Subtitles filter path escaping (Windows).** The `subtitles=` filter parses its argument as a libass filter graph string. On Windows, `C:` is interpreted as a filter-graph separator. Two-step escape:
1. Use forward slashes: `C:/path/file.srt` (not `C:\path\file.srt`).
2. Backslash-escape the colon: `C\:/path/file.srt`.

Then wrap the whole filter argument in single quotes inside the f-string. The example above does exactly this. `[CITED: ffmpeg.org/ffmpeg-filters.html#subtitles-1]`

**Font discovery.** The `fontsdir=` parameter tells libass where to find fonts beyond the system font book. Ship `Montserrat-SemiBold.ttf` in `assets/fonts/` and pass that path. The `FontName=Montserrat SemiBold` style must match the *family + style name* embedded in the TTF, not the filename. Verify with `fc-query Montserrat-SemiBold.ttf | grep family` if needed.

**`-loop 1 -framerate 30 -i image.png`** — `-framerate` (not `-r`) on the input side is critical; `-r 30` on the output is also critical (CFR enforcement, PITFALLS.md #3).

**`-shortest`** — stop the output when the shortest input (audio) ends. Without this, the looped image would render forever.

**MoviePy is NOT used** for the smoke render. CONTEXT.md D-56 says "FFmpeg subprocess via `infra/ffmpeg_wrapper.py`" — pure subprocess. MoviePy is in `pyproject.toml` for Phase 3.

**`subprocess.run(..., shell=False)`** — never use `shell=True`. PITFALLS.md security #4. Always pass argument list.

---

## 4. Test Fixtures Pattern

CONTEXT.md D-74..D-76: **mock LLM/TTS clients via canned fixtures**. The same fixtures power tests AND `--dry-run` (single source of truth).

### 4.1 Fixture layout

```
tests/
  fixtures/
    silent_5s_48k_stereo.wav        # ~480 KB; ffmpeg-generated stub
    sample_script.json              # {"acts": [...]} with 5 beats
    sample_plan.json                # {"scenes": [...]} with 5 scenes
    sample_metadata.json
    mock_responses/
      script_writer.txt             # canned Gemini Pro response
      scene_planner.json            # canned Flash structured output
      title_short.txt
  conftest.py
  test_slug.py | test_config.py | test_cache.py | test_quota_log.py | test_content_scan.py
```

### 4.2 Generating the silent WAV stub

Pre-generate once and commit (or generate at test setup):

```bash
ffmpeg -f lavfi -i anullsrc=channel_layout=stereo:sample_rate=48000 \
       -t 5 -c:a pcm_s16le tests/fixtures/silent_5s_48k_stereo.wav
```

For `--quick` (5 scenes × ~12s = 60s), a single 5-second silent WAV is fine if the TTS mock returns the same file every call (the smoke render concatenates 5 copies → 25 seconds; acceptable for `--quick`). If you want exactly 60s, generate `silent_12s_48k_stereo.wav` instead.

### 4.3 Mock client pattern

Each `infra/*_client.py` module checks a `mock_mode: bool` injected via the `Settings` (or via a thin wrapper). Tests set `mock_mode=True`; `--dry-run` likewise.

```python
# src/infra/llm_client.py
from pathlib import Path
class LLMClient:
    def __init__(self, *, mock_mode: bool = False, fixture_dir: Path = Path("tests/fixtures/mock_responses")):
        self.mock_mode = mock_mode
        self.fixture_dir = fixture_dir
        self._real = None  # lazy-create real genai.Client only if not mock

    def generate_text(self, model: str, prompt: str, *, stage: str) -> str:
        if self.mock_mode:
            return (self.fixture_dir / f"{stage}.txt").read_text(encoding="utf-8")
        if self._real is None:
            from google import genai
            self._real = genai.Client()
        # ... real call, with retry + cache + quota log ...
```

### 4.4 pytest patterns

```python
# tests/conftest.py
import pytest
from pathlib import Path
from src.config import Settings

@pytest.fixture
def tmp_output(tmp_path: Path) -> Path:
    """Fresh output dir per test."""
    out = tmp_path / "output"; out.mkdir()
    return out

@pytest.fixture
def mock_settings(tmp_output: Path, tmp_path: Path) -> Settings:
    """Settings with mock_mode=True and isolated dirs."""
    return Settings(
        gemini_api_key="MOCK",
        google_application_credentials=tmp_path / "fake-sa.json",
        output_dir=tmp_output,
        cache_dir=tmp_path / "cache",
    )

# tests/test_slug.py — example
import pytest
from src.slug import derive_slug, WIN_RESERVED

@pytest.mark.parametrize("text,expected_pattern", [
    ("abandoned mining station on Europa", r"\d{4}-\d{2}-\d{2}-abandoned-mining-station-on-europa"),
    ("😀😀😀", r"\d{4}-\d{2}-\d{2}-untitled"),
    ("con", r"\d{4}-\d{2}-\d{2}-con-x"),       # WIN_RESERVED
    ("a" * 1000, r"\d{4}-\d{2}-\d{2}-a{1,60}"),
])
def test_derive_slug_adversarial(text, expected_pattern, tmp_output):
    import re
    s = derive_slug(text, output_root=tmp_output)
    assert re.match(expected_pattern, s)

def test_duplicate_slug_gets_numeric_suffix(tmp_output):
    s1 = derive_slug("test topic", output_root=tmp_output)
    (tmp_output / s1).mkdir()
    s2 = derive_slug("test topic", output_root=tmp_output)
    assert s2 == f"{s1}-2"
```

### 4.5 The single integration test (D-74)

```python
# tests/test_dry_run_smoke.py
def test_dry_run_quick_produces_plan(tmp_output, mock_settings, capsys):
    """--dry-run --quick: pipeline runs through all stages with mock_mode,
    producing the planned-API-call summary. No real APIs. No video.mp4."""
    from src.pipeline import run_pipeline
    rc = run_pipeline(topic="test topic", quick=True, dry_run=True,
                      seed=42, settings=mock_settings)
    assert rc == 0
    captured = capsys.readouterr()
    assert "PLANNED CALLS" in captured.out
    assert "gemini-2.5-pro" in captured.out
    assert "neural2-J" in captured.out.lower()
    # No artifacts written (dry_run)
    assert not any((mock_settings.output_dir).rglob("video.mp4"))
```

---

## 5. pyproject.toml (PEP 621)

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "toolviewyoutube"
version = "0.1.0"
description = "AI sci-fi space horror video producer for YouTube (CLI)"
readme = "README.md"
requires-python = ">=3.11,<3.13"        # CONTEXT.md D-07: NOT 3.13+
license = { text = "MIT" }              # or whatever the user wants; not specified in CONTEXT
authors = [{ name = "ductv", email = "ductv@dft.vn" }]
keywords = ["youtube", "ai", "video", "sci-fi", "tts", "gemini"]
classifiers = [
    "Development Status :: 3 - Alpha",
    "Environment :: Console",
    "Intended Audience :: End Users/Desktop",
    "Operating System :: Microsoft :: Windows",
    "Programming Language :: Python :: 3.11",
    "Programming Language :: Python :: 3.12",
]

dependencies = [
    # AI / LLM
    "google-genai>=1.73,<2",
    "google-cloud-texttospeech>=2.36,<3",
    # Audio / Subtitles
    "faster-whisper>=1.0,<2",
    "srt>=3.5",
    # Video / Image (declared for Phase 2/3; not imported in Phase 1)
    "moviepy>=2.2.1,<3",
    "Pillow>=12.2,<13",
    # HTTP / Resilience (httpx for Phase 2; tenacity used now)
    "httpx>=0.27,<1",
    "tenacity>=9.0,<10",
    # CLI / Config / Infra
    "typer>=0.25,<1",
    "pydantic>=2.7,<3",
    "pydantic-settings>=2.14,<3",
    "PyYAML>=6.0.2",
    "python-dotenv>=1.0",
    "diskcache>=5.6,<6",
    "loguru>=0.7.3,<1",
    "python-slugify>=8.0,<9",
    "rich>=13.0",                       # for typer / progress bars
]

[project.optional-dependencies]
dev = [
    "pytest>=8,<9",
    # NO pytest-cov, pytest-mock, etc. per D-72: "pytest with no extra plugins for Phase 1"
]

[project.scripts]
# Optional: enables `toolviewyoutube create ...` in addition to `python -m src create ...`
# tvy = "src.cli:app"
# Decision: do NOT add a console_script in Phase 1 — CLI invocation is `python -m src create`
# per D-01. Add later if user requests.

[tool.hatch.build.targets.wheel]
packages = ["src"]
```

**Key choices explained:**
- `requires-python = ">=3.11,<3.13"` enforces D-07. With Python 3.14 currently installed on the dev machine, the executor MUST install 3.12 first (see §6.7 Environment Availability).
- `hatchling` build backend — minimal, modern. Alternatives (`setuptools`, `flit`) are also fine; hatchling is the lightest.
- `[project.scripts]` is commented out — D-01 specifies `python -m src create`. Don't add a console script unless user asks.
- Dev deps deliberately minimal per D-72.
- All Phase 2/3/4 packages listed now to avoid `pip install` churn at phase boundaries.

---

## 6. Project Layout — Recommended Creation Order

CONTEXT.md D-05 fixes the layout. The *order* below maximizes iterative testability — each step gets a green test before proceeding.

| Wave | Files created | Why first | Verification |
|------|---------------|-----------|--------------|
| **0. Bootstrap** | `pyproject.toml`, `.gitignore`, `README.md` (stub), `.env.example`, `config.yaml`, `tests/conftest.py` (empty), `src/__init__.py` (empty), `src/__main__.py` (just `from src.cli import app; app()`) | Need installable package before anything else | `pip install -e .[dev]` succeeds |
| **1. Slug** | `src/slug.py`, `tests/test_slug.py` | Pure function; zero deps; baseline test infrastructure | `pytest tests/test_slug.py -v` green; adversarial inputs pass |
| **2. Config** | `src/config.py` (Settings class), `tests/test_config.py` | All later code reads Settings; depends on python-dotenv, pyyaml, pydantic-settings | Test loads `.env` + `config.yaml` correctly; precedence verified |
| **3. CLI shell** | `src/cli.py` (Typer commands, no body), `src/__main__.py` (real entry) | `python -m src --help` works; CLI flag parsing isolated from pipeline | `python -m src create --help` shows all flags |
| **4. Cache** | `src/infra/cache.py`, `tests/test_cache.py` | Foundation for all API clients | Cache hit/miss; TTL expiry test |
| **5. Retry** | `src/infra/retry.py` | No standalone test (per D-72 we cover slug/config/cache/quota_log/content_scan) — exercised via integration | Code review only |
| **6. Quota log** | `src/infra/quota_log.py`, `tests/test_quota_log.py` | Foundation for pre-flight check | Append + summarize today; >80% threshold detection |
| **7. Content scan** | `src/infra/content_scan.py`, `tests/test_content_scan.py`, `src/prompts/demonetized_words.txt` | Independent, easy to test | Hits and misses both detected |
| **8. FFmpeg wrapper** | `src/infra/ffmpeg_wrapper.py` (only `probe_duration`, `probe_render_quality`, no render yet) | Used by tts.py and render.py | Manual: probe a known-good fixture WAV |
| **9. Logging setup** | Add `setup_logging` to `pipeline.py` skeleton | Per-video log per D-64 | Manual: log appears in `output/<slug>/_run.log` |
| **10. Stage runner skeleton** | `src/pipeline.py` (Stage dataclass, registry, skip-if-exists, dry-run plan), `src/models.py` (Scene, Script, Plan pydantic models) | Backbone for stages | `python -m src create --dry-run --quick "topic"` produces the planned-call summary using mocks |
| **11. LLM client** | `src/infra/llm_client.py`, `src/prompts/script_writer.txt`, `src/prompts/scene_planner.txt`, `src/prompts/metadata_basic.txt`, `src/prompts/title_formulas.json` | Used by 3 stages | Manual: mock_mode returns fixture; live call (manual smoke) returns text |
| **12. Script stage** | `src/stages/script.py` | Simplest stage; first real-API touchpoint | `python -m src create --quick "topic"` → `script.txt` exists with expected JSON header + body |
| **13. Plan stage** | `src/stages/plan.py` | Depends on script | `plan.json` exists with 5 scenes (--quick) |
| **14. TTS client + stage** | `src/infra/tts_client.py`, `src/stages/tts.py` | Largest single piece (TTS + faster-whisper + SRT generation) | `tts/scene_*.wav` exist; `subtitles.srt` exists with timestamps |
| **15. Render stage** | `src/stages/render.py`, `assets/placeholder.png`, `assets/fonts/Montserrat-SemiBold.ttf` | Smallest reasonable last step | `video.mp4` exists; ffprobe gate passes |
| **16. Metadata stage** | `src/stages/metadata.py` | Trivial Phase 1 version | `metadata.json` exists with required fields |
| **17. End-to-end smoke** | (No new code; manual run) | Integration check | `python -m src create --quick "abandoned mining station on Europa"` produces valid 60s MP4 |

**Why slug first:** simplest pure function with the most adversarial test cases — gives you a solid pytest setup before anything else depends on it. **Why CLI shell before pipeline:** Typer's `--help` output is the cheapest-to-verify "did I wire flags correctly?" signal.

**Asset acquisition (must happen before Wave 15):**
- Public-domain NASA starfield PNG, 1920x1080. NASA Image API search e.g. `"starfield"` then download highest-res result, crop to 16:9 with Pillow. Save as `assets/placeholder.png`.
- Montserrat-SemiBold.ttf from Google Fonts (SIL Open Font License — bundle is permitted). Save as `assets/fonts/Montserrat-SemiBold.ttf`.
- (Optional, for Phase 4 later) Anton-Regular.ttf from Google Fonts.

---

## 7. Concrete Gotchas (from STACK.md / PITFALLS.md / MWE research)

These are *Phase 1-relevant* gotchas. Every one of them maps to a concrete preventive action.

| # | Gotcha | Source | Phase 1 mitigation |
|---|--------|--------|--------------------|
| G1 | **Neural2 + SSML `<mark>` timepointing returns no marks** | `[CITED: issuetracker.google.com/issues/243702062]` (Aug 2024, still open) | Don't use `enable_time_pointing`. CONTEXT.md D-50 already routes around this — faster-whisper is the Phase 1 subtitle source. |
| G2 | **MoviePy 2.x renamed every method** (`set_*` → `with_*`) | STACK.md §4 | Phase 1 uses NO MoviePy. The `pyproject.toml` declares it for Phase 3; until then, no `import moviepy`. |
| G3 | **Windows path: `C:` interpreted as FFmpeg filter separator in `subtitles=`** | `[CITED: ffmpeg.org/ffmpeg-filters.html#subtitles]` + WebSearch | §3.2 — escape colon as `C\:` and use forward slashes. Implement a small helper `_escape_subtitles_path(p)` and unit-test it. |
| G4 | **FFmpeg defaults to VFR; final video desyncs over 60+ seconds** | PITFALLS.md #3 | Always pass `-r 30 -fps_mode cfr`. Verified by ffprobe gate (D-60). |
| G5 | **Wrong pixel format → black screen on iOS Safari** | PITFALLS.md #14 | Always pass `-pix_fmt yuv420p -color_range tv`. Verified by ffprobe gate. |
| G6 | **TTS LINEAR16 is mono; final must be 48k stereo** | TTS-05 / D-48 | Add `-ac 2` to FFmpeg encode. Mono-source → stereo is automatic. |
| G7 | **`google-genai` errors are `ClientError` / `ServerError` from `google.genai.errors`, NOT `google.api_core.exceptions`** | `[CITED: googleapis/python-genai docs]` | Tenacity predicate must check both error families: `genai.errors.ClientError` (with `code=429`) AND `gcloud_errors.ResourceExhausted` (used by TTS client which still uses google-api-core). |
| G8 | **faster-whisper `segments` is a generator** — single-iteration | `[CITED: SYSTRAN/faster-whisper README]` | `segments = list(model.transcribe(...)[0])` if you need to iterate twice. |
| G9 | **faster-whisper first run downloads model from HuggingFace (~75 MB)** | `[CITED: SYSTRAN/faster-whisper README]` | Pre-download in setup script OR document that first smoke-test takes longer. Optionally cache to a fixed path via `download_root=`. |
| G10 | **`google-generativeai` (deprecated) is NOT the same as `google-genai`** | STACK.md §1; CONTEXT.md tech stack | pyproject.toml MUST list `google-genai`, not `google-generativeai`. CI / `pip list` should NOT show the old package. |
| G11 | **pydantic-settings 2.x: `YamlConfigSettingsSource` is the built-in; do not install `pydantic-settings-yaml` shim** | `[CITED: docs.pydantic.dev/pydantic-settings]` | §1.5 — import from `pydantic_settings` directly. |
| G12 | **diskcache values must be picklable; pydantic v2 models are picklable** | `[CITED: grantjenks.com/docs/diskcache]` | Cache pydantic models directly. For raw bytes (TTS audio), pickle handles bytes natively. |
| G13 | **Loguru singleton accumulates sinks across test runs** | `[CITED: loguru docs]` | Always `logger.remove()` first; capture sink IDs and remove on teardown in tests. |
| G14 | **Windows path length 260-char limit** | PITFALLS.md #17 | Cap slug to 60 chars (D-69); use `pathlib.Path` consistently, never string concat. |
| G15 | **`subprocess.run(..., shell=True)` with topic in args = command injection** | PITFALLS.md security | Always argument list (`["ffmpeg", "-i", str(p), ...]`) with `shell=False` (the default). |
| G16 | **`5,000 byte limit per TTS synthesize request`** | `[CITED: cloud.google.com/text-to-speech/quotas]` | Pre-flight per-scene length check; reject scenes > 4500 chars; for `--quick` (~30 chars/scene) this never fires. |
| G17 | **JSONL append-only without locking can interleave on concurrent runs** | (general) | Phase 1 is single-process per `python -m src create` invocation — no concurrency in writes. Concurrent quota-log readers (a parallel `python -m src quota`) only read. Acceptable. Note for Phase 2/3 if parallelism arrives. |
| G18 | **Python 3.13/3.14 not supported by all packages (CONTEXT.md D-07)** | Empirical (this dev machine has 3.14 only) | First task in execution: install Python 3.12. See §Environment Availability. |
| G19 | **FFmpeg essentials build lacks `subtitles`, `sidechaincompress` filters** | STACK.md §4 | Use **`ffmpeg-release-full`** from gyan.dev. Verify with `ffmpeg -filters | findstr subtitles zoompan xfade sidechain` (Windows `findstr`). |
| G20 | **`audio_encoding=LINEAR16` returns WAV with header**, not raw PCM | `[CITED: cloud.google.com/text-to-speech/docs/reference/rpc/google.cloud.texttospeech.v1#audioencoding]` | Write the bytes straight to `.wav`; FFmpeg parses the header. Do NOT use `MP3` here — LINEAR16 is lossless and FFmpeg-friendly. |

---

## Environment Availability

> Probed on dev machine (Windows 10, working dir `D:\ProjectAI\ToolViewYoutube`).

| Dependency | Required By | Available | Version | Fallback |
|------------|-------------|-----------|---------|----------|
| Python 3.11 or 3.12 | All Phase 1 code (D-07) | ✗ | Only 3.14.4 + 3.14.3 detected | **None — must install 3.12** before any other work |
| pip | Package install | ✓ | 26.0.1 (with Python 3.14) | — |
| FFmpeg 7.1+ release-full | render.py, ffmpeg_wrapper.py | ✗ | not on PATH | **None — must install** |
| ffprobe 7.1+ | TTS scene-duration probe, ffprobe gate | ✗ | not on PATH | Bundled with FFmpeg install |
| GEMINI_API_KEY | LLM client | ✗ | not in env (no `.env` yet) | Document setup in README; first run hard-fails with exit 2 (D-11) |
| GOOGLE_APPLICATION_CREDENTIALS | TTS client | ✗ | not in env | Same as above |
| Internet access (for HuggingFace model download) | faster-whisper first run | ✓ (assumed) | — | Pre-download model in setup script if user is offline-only |
| `assets/placeholder.png` | render stage | ✗ | not yet acquired | Acquire as Wave-15 prerequisite |
| `assets/fonts/Montserrat-SemiBold.ttf` | render stage subtitles burn | ✗ | not yet acquired | Same |

**Missing dependencies with no fallback (must address before execution):**
- Python 3.12 install
- FFmpeg release-full install (`https://www.gyan.dev/ffmpeg/builds/`)
- `assets/placeholder.png` (1920x1080 NASA starfield, public domain)
- `assets/fonts/Montserrat-SemiBold.ttf` (Google Fonts, SIL OFL)

**Missing dependencies with viable fallback / human-action:**
- API keys: don't block scaffold development; first real run will fail loudly with exit code 2 directing user to `.env.example`. The `--dry-run` smoke test works without keys (mock mode).
- HuggingFace model download for faster-whisper: works on first run; fail gracefully with a "downloading whisper tiny.en model (~75MB), one-time" log message.

**Recommended planner action:** the plan should include an explicit "**Wave 0: Environment Setup**" task for Python 3.12 + FFmpeg + asset acquisition + `.env.example` creation, executed before any code is written. Without this, Wave 1 (slug.py creation + tests) cannot run because `pip install -e .[dev]` will fail (Python version constraint).

---

## Code Examples

All MWEs are inlined in §1. The two patterns most likely to be reused verbatim:

### Cache-and-retry-decorated API call

```python
# src/infra/llm_client.py — full example combining cache, retry, quota_log
from src.infra.cache import get_cache, cache_key_llm
from src.infra.retry import with_api_retry
from src.infra.quota_log import log_call

class LLMClient:
    def __init__(self, *, mock_mode: bool = False):
        self.mock_mode = mock_mode
        self._real = None

    @with_api_retry("gemini")
    def _real_call(self, model: str, prompt: str, temperature: float):
        from google import genai
        if self._real is None:
            self._real = genai.Client()
        from google.genai import types
        return self._real.models.generate_content(
            model=model, contents=prompt,
            config=types.GenerateContentConfig(temperature=temperature),
        )

    def generate_text(self, *, model: str, prompt: str, stage: str,
                      temperature: float = 0.7, seed: int = 0,
                      video_slug: str = "") -> str:
        if self.mock_mode:
            from pathlib import Path
            return (Path("tests/fixtures/mock_responses") / f"{stage}.txt").read_text()
        cache = get_cache()
        key = cache_key_llm(prompt, model, temperature, seed, stage)
        if key in cache:
            log_call(model=model, stage=stage, video_slug=video_slug,
                     tokens_in=0, tokens_out=0, success=True, cached=True)
            return cache[key]
        resp = self._real_call(model, prompt, temperature)
        text = resp.text
        cache.set(key, text, expire=30 * 86400)
        usage = resp.usage_metadata
        log_call(model=model, stage=stage, video_slug=video_slug,
                 tokens_in=usage.prompt_token_count,
                 tokens_out=usage.candidates_token_count,
                 success=True)
        return text
```

### Stage with skip-if-exists

```python
# src/stages/script.py
from pathlib import Path
from src.pipeline import Stage, StageContext, StageResult
from src.models import Script

def _inputs(ctx: StageContext) -> list[Path]:
    # Topic is a string, not a file. Use a "synthetic input" file containing the topic
    # so input-hash captures changes. Or hash the topic into the run_state directly.
    return []   # script stage has no file inputs; inputs hash = hash of topic + variance config

def _outputs(ctx: StageContext) -> list[Path]:
    return [ctx.slug_dir / "script.txt"]

def _run(ctx: StageContext) -> StageResult:
    out_path = ctx.slug_dir / "script.txt"
    prompt_template = (Path("src/prompts/script_writer.txt")).read_text()
    # Render prompt with variance knobs (opening style, scene count target, quick mode)
    prompt = prompt_template.format(
        topic=ctx.topic,
        scene_count=5 if ctx.quick else random.randint(ctx.settings.scene_min, ctx.settings.scene_max),
        opening_style=random.choice(["cold_open", "teaser", "question_hook"]),
        word_count_target=150 if ctx.quick else 3600,
    )
    if ctx.dry_run:
        return StageResult(success=True, outputs=[])  # no file written
    text = ctx.llm.generate_text(
        model="gemini-2.5-pro", prompt=prompt, stage="script_writer",
        seed=ctx.seed, video_slug=ctx.slug_dir.name,
    )
    # Validate against pydantic Script schema (D-35)
    script = Script.model_validate_json(text)
    # Optionally store as plain text + JSON header
    out_path.write_text(text, encoding="utf-8")
    # Run content scan (D-38)
    from src.infra.content_scan import assert_clean, load_blocklist
    assert_clean(script.full_text(), load_blocklist())
    return StageResult(success=True, outputs=[out_path])

SCRIPT_STAGE = Stage(name="script", depends_on=[],
                    inputs=_inputs, outputs=_outputs, run=_run)
```

---

## State of the Art

| Old approach | Current approach (Phase 1 uses this) | When changed |
|--------------|---------------------------------------|--------------|
| `google-generativeai` SDK with `GenerativeModel` | `google-genai` SDK with `Client.models.generate_content` | May 2025 (GA), old SDK archived |
| `gTTS` / `pyttsx3` for TTS | `google-cloud-texttospeech` with Neural2/Studio | Long established |
| `openai-whisper` (Python) for forced-alignment | `faster-whisper` (CTranslate2 int8 CPU) | 2023+ |
| `requests` for HTTP | `httpx` (sync+async + HTTP/2) | 2020+ |
| stdlib `logging` boilerplate | `loguru` for app-level CLI | — |
| TTS SSML `<mark>` for word timing | faster-whisper forced-alignment of TTS audio (CONTEXT.md D-50) | Adopted now to route around Neural2 timepoint bug |

**Deprecated / outdated (DO NOT use):**
- `google-generativeai` package (archived as `deprecated-generative-ai-python`)
- MoviePy 1.x APIs (`set_*`, old `subclip` signature)
- Any tutorial referencing `google.generativeai.GenerativeModel(...)`
- `pydantic-settings-yaml` shim (core supports YAML now)
- `imageio-ffmpeg` bundled binary (older, missing filters)

---

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | `genai.Client()` will pick up `GEMINI_API_KEY` from env automatically (no explicit `api_key=` needed) | §1.1 | Low — falls back to explicit pass-through; if env auto-detect fails, `client.api_key = ...` fix is one line |
| A2 | `LINEAR16` audio_encoding returns audio as a WAV file (with header), not raw PCM | §1.2, G20 | Low — if it's raw PCM, FFmpeg ingest needs `-f s16le -ar 48000 -ac 1`. Verify on first real TTS call. |
| A3 | `Settings` `settings_customise_sources` ordering of `(init, env, dotenv, yaml)` gives the precedence order CONTEXT.md D-08 wants (CLI → env → yaml → .env → defaults) | §1.5 | MEDIUM — pydantic-settings has had subtle ordering quirks across minor versions. The planner / executor should verify with a unit test (which is already required by D-73). The order in §1.5 reflects Pydantic 2.x docs. **Verify with explicit test before committing.** |
| A4 | `google.genai.errors.ClientError` exposes `.code` attribute (or `status_code`) for HTTP status | §1.7 | LOW — if not, fall back to checking `str(exc)` for "RESOURCE_EXHAUSTED". Verify with one live failure. |
| A5 | `subtitles=` filter on Windows accepts `C\:/path/file.srt` form (single backslash escape) | §3.2 | MEDIUM — multiple ffmpeg-on-Windows tutorials show this; the alternative is to `cd` into the slug_dir and pass the filename relative. **Recommend fallback: cd into slug_dir before invoking ffmpeg, pass `subtitles.srt` (relative).** This sidesteps escaping entirely. |
| A6 | Single placeholder image looped to full audio renders without re-encoding the static image per frame (FFmpeg's `loop=1` is efficient) | §3 | LOW — verified pattern; FFmpeg encoder receives a stream of identical frames and libx264 deduplicates aggressively (P-frames are tiny). Render time should be ~real-time at 30fps for 60s = ~60s. |
| A7 | Demonetized-words starter list of ~30 words is conservative enough not to false-positive on the smoke-test topic ("abandoned mining station on Europa") | §1.10 | LOW — the topic doesn't contain any blocked words; `--quick` script will be reviewed by author |
| A8 | `python-slugify` 8.x supports `max_length` + `word_boundary=True` together cleanly | §1.9 | LOW — documented in PyPI README; verified pattern |
| A9 | The new `google-genai` `response_schema=PydanticClass` correctly enforces JSON mode and parses to `.parsed` | §1.1 | MEDIUM — feature added in 2024 but stability across minor versions varies. Fallback: use `response_mime_type="application/json"` + manual `Script.model_validate_json(resp.text)`. If `.parsed` is None, fall back. |
| A10 | Per-scene retry (TTS-06) means: when scene N fails, only scene N is retried, and partial scenes 1..N-1 are kept | §1.7 | LOW — this is the natural behavior of per-scene synthesis with file-based skip-if-exists. Resume scans `tts/scene_*.wav` and only synthesizes missing indices. |

---

## Open Questions for the Planner

These could not be locked down by research alone — the planner needs to decide before tasks are written.

1. **Concrete `_run_state.json` schema** — does CONTEXT.md want it pretty-printed (human-readable) or compact JSON? Minor but affects diff-ability of test fixtures. **Recommendation:** pretty-printed (indent=2), since git/diff matters during dev.

2. **Where does the `ScriptWriter` prompt template live and how is it parameterized?** D-37 says variance knobs (opening style) are "passed to the script writer prompt as variable" — Python `.format()` with `{opening_style}` placeholders is the simplest. **Recommendation:** keep `prompts/script_writer.txt` as plain text with Python `.format()` placeholders (`{topic}`, `{opening_style}`, `{scene_count}`, `{word_count_target}`, `{quick_mode}`). No Jinja, no template engine.

3. **Should `metadata.py` (Phase 1) write `metadata.json` AFTER render, or in parallel with TTS?** D-12 and the architecture diagram show metadata as a separate stage. CONTEXT.md doesn't sequence it explicitly. **Recommendation:** Sequential after render in Phase 1 (simplest); parallelize in Phase 4. This keeps the stage runner linear in Phase 1.

4. **Does `--quick` use a different, smaller script-writer prompt, or the same prompt with different parameter values?** D-37 says "5-scene ~150-word miniature with same structure." **Recommendation:** Same prompt template, parameters change (`{word_count_target}=150`, `{scene_count}=5`, plus a "Brief: produce a miniature ~150-word version preserving 3-act structure" footer added when `quick=True`). One prompt file.

5. **Where does the `prompts/title_formulas.json` live and what's the schema?** D-62 says hardcoded library of 7 patterns. **Recommendation:** JSON array of `{pattern: "What Really Happened on {topic}", placeholders: ["topic"]}` — `random.choice` selects one, `.format(**placeholders)` fills it. Allow simple variations (e.g., emoji-free vs. with emoji).

6. **How is `--seed` propagated to API calls?** Gemini supports a `seed` parameter on `GenerateContentConfig`. For determinism, `--seed N` should set `random.seed(N)` AND pass `seed=N` to Gemini's config (where supported). **Recommendation:** propagate to both `random` and `genai.types.GenerateContentConfig(seed=N)`. The `cache_key_llm` recipe in D-16 already includes seed.

7. **Should the demonetized-words content scan run in `--dry-run` mode?** It doesn't cost money — it's a pure regex. **Recommendation:** Yes, always run. In `--dry-run`, pull the scan against a fixture script (since no real Gemini call is made). This catches blocklist regressions during dev.

8. **Test isolation: should `tests/.cache/` and `tests/.output/` be hardcoded paths, or pytest-managed `tmp_path`?** **Recommendation:** `tmp_path` always. Never write to repo paths in tests.

9. **Loguru sink lifecycle in tests** — should each test get its own `setup_logging` call? Or use pytest's `caplog`? **Recommendation:** Loguru integrates poorly with `caplog`. Use a `conftest.py` autouse fixture that calls `logger.remove()` before each test and re-adds a stderr-only sink at WARNING level. Per-video log testing happens via reading the produced file.

10. **What's the canonical "topic" hash for stage-input invalidation?** The `script` stage has no file inputs but its output depends on `topic + seed + scene_count + opening_style`. **Recommendation:** Compute a synthetic input hash for the script stage as `sha256(topic + seed + scene_count + opening_style + word_count_target)` and store in `_run_state.json["stages"]["script"]["input_hash"]`. Re-run if any of these changes between invocations.

---

## Sources

### Primary (HIGH confidence)
- `[CITED: pypi.org/project/google-genai]` — google-genai 1.73.1 published Apr 14 2026
- `[CITED: googleapis.github.io/python-genai]` — Client init pattern, `client.models.generate_content`, structured output via `response_schema`
- `[CITED: pypi.org/project/google-cloud-texttospeech]` — 2.36.0 published Apr 2 2026
- `[CITED: cloud.google.com/text-to-speech/docs/reference]` — synthesize_speech API, AudioConfig, voice selection, 5000-byte limit
- `[CITED: issuetracker.google.com/issues/243702062]` — Neural2 + SSML mark timepoint bug (validates D-50)
- `[CITED: github.com/SYSTRAN/faster-whisper]` — README, WhisperModel constructor, word_timestamps API, generator semantics
- `[CITED: docs.pydantic.dev/latest/concepts/pydantic_settings/]` — settings_customise_sources, YamlConfigSettingsSource
- `[CITED: github.com/jd/tenacity]` — retry / wait_exponential / retry_if_exception
- `[CITED: grantjenks.com/docs/diskcache]` — Cache class, expire param, size_limit
- `[CITED: ffmpeg.org/ffmpeg-filters.html#subtitles]` — subtitles filter, fontsdir, force_style
- `.planning/research/STACK.md` — locked package versions (verified against PyPI)
- `.planning/research/ARCHITECTURE.md` — file-based pipeline, skip-if-exists, two-pass render rationale
- `.planning/research/PITFALLS.md` — 22 pitfalls including #3 (sync drift), #14 (pix_fmt), #17 (Windows paths), #21 (`--quick` flag rationale)
- `.planning/phases/01-foundation-smoke-test/01-CONTEXT.md` — D-01..D-80 (locked decisions)

### Secondary (MEDIUM confidence)
- WebSearch for "google-genai 1.73 client.models.generate_content basic example" — confirmed Client() pattern
- WebSearch for "google-cloud-texttospeech v1beta1 enable_time_pointing SSML mark python example Neural2" — confirmed Neural2 + mark timepoint bug
- WebSearch for "faster-whisper word_timestamps int8 tiny.en CPU" — confirmed compute_type="int8" + word_timestamps=True usage
- WebSearch for "pydantic-settings 2.x YamlConfigSettingsSource yaml_file customise_sources example" — confirmed settings_customise_sources tuple-ordering pattern
- WebSearch for "tenacity retry_if_exception_type 429 google-genai ResourceExhausted rate limit" — confirmed integration pattern with Google APIs
- WebSearch for "ffmpeg burn srt subtitles loop image audio Windows path subtitles filter escape" — confirmed escaping pattern

### Tertiary (LOW confidence)
- None — all research-supported claims trace back to either Context7-equivalent (PyPI/official docs) or cross-verified WebSearch results.

---

## Metadata

**Confidence breakdown:**

| Area | Level | Reason |
|------|-------|--------|
| Standard stack | HIGH | All packages and versions verified against PyPI April 2026 |
| Library APIs (MWEs) | HIGH | Each pattern verified via official docs + WebSearch + cross-checked against STACK.md |
| Stage runner pattern | HIGH | Standard Python idiom; CONTEXT.md provides the contract |
| FFmpeg minimal render | HIGH | Verified via WebSearch + PITFALLS.md (which lists every encode flag); only AMBIGUITY is path-escaping (A5 — has fallback) |
| Test fixtures | HIGH | Standard pytest patterns; D-76 explicit |
| pyproject.toml | HIGH | PEP 621 standard layout; deps copied from STACK.md verified versions |
| Layout creation order | MEDIUM | Recommendation based on dependency-DAG analysis; planner may reorder |
| Concrete gotchas | HIGH | Each gotcha cites a specific source; mitigation is concrete |
| Open questions | MEDIUM | 10 questions surface decisions the planner must make; recommendations included |

**Research date:** 2026-04-28
**Valid until:** 2026-05-28 (30 days — Python and Google API SDKs evolve quarterly; for FFmpeg the 7.1 install is stable for 12+ months)

---

*Phase 1: Foundation + Smoke Test research complete.*
