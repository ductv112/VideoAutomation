---
phase: 01-foundation-smoke-test
plan: 01
subsystem: infra
tags: [python, ffmpeg, typer, hatchling, pyproject, venv, pillow, montserrat, nasa]

# Dependency graph
requires:
  - phase: (none — first plan of first phase)
    provides: Decisions D-01..D-80 in 01-CONTEXT.md and the locked dep matrix in 01-RESEARCH.md §5
provides:
  - "Installable package skeleton: `pip install -e .[dev]` succeeds on Python 3.12"
  - "`python -m src` entry point with three subcommands (create / validate / quota)"
  - "`create` exposes all 7 D-02 flags (--quick, --dry-run, --resume, --force, --from-stage, --seed, --ignore-quota) — bodies still stub-level, ready for Plan 01-03 to wire pipeline"
  - "Layered config layout: pyproject.toml (deps), config.yaml (defaults), .env.example (secrets template)"
  - "Render-stage assets bundled in repo: 1920x1080 NASA placeholder PNG + Montserrat-SemiBold TTF"
  - "Python 3.12.10 venv recorded; FFmpeg 8.1-full_build (gyan.dev) verified with all four required filters (subtitles/zoompan/xfade/sidechaincompress)"
affects:
  - "Plan 01-02 (slug + config + cache + retry + quota_log primitives) — can `import typer`, `import diskcache`, `import tenacity`, `import loguru`, `import slugify`, `import pydantic_settings`"
  - "Plan 01-03 (stage runner + LLM/TTS clients + pipeline) — wires `create` body, uses bundled assets in render stage"
  - "Phase 2/3/4 plans — install graph already resolves on Python 3.12; no `pip install` churn at phase boundaries"

# Tech tracking
tech-stack:
  added:
    - "google-genai 1.73.1 (Gemini SDK — script + plan + metadata)"
    - "google-cloud-texttospeech 2.36.0 (Neural2-J TTS)"
    - "faster-whisper 1.2.1 (forced-alignment subtitles, int8 CPU)"
    - "moviepy 2.2.1 (declared for Phase 3; not imported in Phase 1)"
    - "Pillow 11.3.0 (image processing — placeholder fit-and-resize, font verification)"
    - "typer 0.25.0 (CLI shell)"
    - "pydantic 2.13.3 + pydantic-settings 2.14.0 (typed config)"
    - "diskcache 5.6.3 (content-addressed API cache)"
    - "tenacity 9.1.4 (retry decorator)"
    - "loguru 0.7.3 (per-video structured logs)"
    - "python-slugify 8.0.4 (Windows-safe slugs)"
    - "rich 15.0.0, httpx 0.28.1, srt 3.5.3, PyYAML 6.0.3, python-dotenv 1.2.2"
    - "pytest 8.4.2 (no plugins per D-72)"
    - "hatchling build backend"
    - "FFmpeg 8.1-full_build (system-level)"
  patterns:
    - "PEP 621 pyproject with hatchling + `[tool.hatch.build.targets.wheel] packages = [\"src\"]`"
    - "`python -m src` invocation (no console_script per D-01)"
    - "Layered config separation: deps in pyproject, runtime defaults in config.yaml, secrets in .env (gitignored), .env.example tracked"
    - "Bundled-assets pattern: render-time inputs (placeholder image + TTF) shipped in `assets/` with provenance recorded in `assets/.gitkeep`"

key-files:
  created:
    - "pyproject.toml — 17 runtime deps + pytest dev extra; requires-python >=3.11,<3.13 (D-07)"
    - "src/__main__.py — `from src.cli import app; app()` entry"
    - "src/cli.py — Typer app: create (full flag set, stub body) / validate / quota"
    - ".env.example — GEMINI_API_KEY, GOOGLE_APPLICATION_CREDENTIALS, NASA_API_KEY, PEXELS_API_KEY"
    - "config.yaml — D-10 defaults (voice=en-US-Neural2-J, rate 0.93, scene 100-150, whisper tiny.en/base.en int8)"
    - ".gitignore — .venv/ .env output/ cache/ + Python build artifacts"
    - "README.md — setup walkthrough + bundled-assets pointer"
    - "src/{__init__,stages/__init__,infra/__init__}.py — empty package markers"
    - "src/prompts/.gitkeep — directory placeholder"
    - "tests/{__init__.py,conftest.py} — empty scaffolding for Plan 01-02+"
    - "assets/placeholder.png — 1920x1080 PNG, smart-cropped from NASA PIA17005 (4095x2842)"
    - "assets/fonts/Montserrat-SemiBold.ttf — 454,716 bytes, embedded family Montserrat / SemiBold"
    - "assets/.gitkeep — provenance + license notes for both bundled assets"
  modified: []

key-decisions:
  - "Pillow pinned to >=11,<12 instead of plan's >=12.2,<13: moviepy 2.2.1 caps pillow<12.0; Pillow 11.x covers all Phase-1 needs (Image.open / resize / save / ImageFont.truetype). Re-evaluate when MoviePy lifts the cap."
  - "Used static Montserrat-SemiBold TTF (Julieta Ulanovsky GitHub) rather than the Google Fonts variable font Montserrat[wght].ttf — FFmpeg libass lookup is more reliable on static TTFs and the embedded family/style ('Montserrat', 'SemiBold') matches FFmpeg's `force_style=FontName=Montserrat SemiBold` exactly."
  - "Picked NASA PIA17005 ('Hubble Frontier Field — Abell 2744 / Pandora's Cluster') — a high-res 4095x2842 deep-field starfield. Public domain per NASA Image Use Policy. Smart-cropped 16:9 then LANCZOS-resized to 1920x1080."

patterns-established:
  - "Atomic per-task commits with conventional-commit prefixes (`chore`/`feat`/`chore`) scoped to `(01-01)`"
  - "Bundled-asset provenance: every TTF/PNG/etc. shipped in repo gets source URL + license recorded in a `.gitkeep` next to it"
  - "Throwaway acquisition scripts: one-shot tasks (asset download) run from repo root and deleted before the commit (only the artifact is tracked, not the fetcher)"

requirements-completed:
  - FOUND-02

# Metrics
duration: ~10min
completed: 2026-04-28
---

# Phase 1 Plan 01: Foundation Floor Summary

**Project floor laid: Python 3.12.10 venv with the locked Phase-1 dep set (google-genai, google-cloud-texttospeech, faster-whisper, typer, pydantic-settings, diskcache, tenacity, loguru, …), Typer CLI shell exposing all 7 D-02 flags, and bundled NASA + Montserrat render assets — `python -m src create --help` runs end-to-end without any pipeline code yet.**

## Performance

- **Duration:** ~10 min (asset download + dep resolution dominate)
- **Started:** 2026-04-28T13:32:00Z (approx, plan execution kickoff)
- **Completed:** 2026-04-28T13:42:00Z
- **Tasks:** 3 of 3
- **Files created:** 16 (13 source/config + 3 bundled assets)

## Accomplishments

- `pip install -e .[dev]` resolves cleanly on Python 3.12.10 — 17 runtime deps + pytest, no version conflicts after Pillow adjustment
- `python -m src --help` lists all three subcommands (create / validate / quota); `python -m src create --help` lists all 7 D-02 flags by literal name
- 1920x1080 NASA public-domain starfield (PIA17005) + Montserrat-SemiBold TTF with verified embedded family/style live in `assets/` — Phase 3 render stage no longer blocks on asset acquisition
- FFmpeg 8.1-full_build (gyan.dev) confirmed on PATH (via winget Links dir) with all four mission-critical filters: `subtitles`, `zoompan`, `xfade`, `sidechaincompress`

## Task Commits

Each task was committed atomically:

1. **Task 1: Install Python 3.12 + FFmpeg 7.1+ release-full** — `94c8c23` (chore)
   - Performed by orchestrator before agent spawn; this commit records the exact installed versions (Python 3.12.10, FFmpeg 8.1-full_build) and stages the two PLAN.md files produced by the planner.
2. **Task 2: pyproject + package skeleton + Typer CLI shell** — `3783ab9` (feat)
3. **Task 3: NASA placeholder + Montserrat-SemiBold asset bundle** — `addba9d` (chore)

**Plan metadata:** Pending — orchestrator will commit this SUMMARY.md alongside its STATE.md/ROADMAP.md updates per execution contract.

## Files Created/Modified

### Created
- `pyproject.toml` — PEP 621, hatchling, requires-python `>=3.11,<3.13` (D-07), 17 runtime deps + pytest dev extra (D-72)
- `.gitignore` — venv, output, cache, Python build artifacts
- `.env.example` — D-09 secrets template (GEMINI_API_KEY, GOOGLE_APPLICATION_CREDENTIALS, NASA_API_KEY, PEXELS_API_KEY)
- `config.yaml` — D-10 runtime defaults (voice, rate, scene range, whisper models)
- `README.md` — setup steps + bundled-assets pointer
- `src/__init__.py` — empty package marker
- `src/__main__.py` — `from src.cli import app; app()` entry per D-01
- `src/cli.py` — Typer app with create / validate / quota; create exposes all D-02 flags as Typer Options; bodies are stubs printing 'not implemented' and exiting 0
- `src/stages/__init__.py` — empty (Plan 01-03 fills with script/plan/tts/render/metadata)
- `src/infra/__init__.py` — empty (Plan 01-02 fills with cache/retry/quota_log/content_scan/llm_client/tts_client/ffmpeg_wrapper)
- `src/prompts/.gitkeep` — directory placeholder (Plan 01-03 adds prompt templates)
- `tests/__init__.py` — empty test package marker
- `tests/conftest.py` — empty fixture stub (Plans 01-02/03 populate)
- `assets/placeholder.png` — 1920x1080 PNG (3.3 MB) — NASA PIA17005 smart-cropped + LANCZOS-resized from 4095x2842
- `assets/fonts/Montserrat-SemiBold.ttf` — 454,716 bytes (Julieta Ulanovsky / SIL OFL 1.1)
- `assets/.gitkeep` — source URLs + licenses for both bundled assets

### Modified
- (none — greenfield plan)

## Decisions Made

1. **Pillow pin: `>=11,<12` instead of `>=12.2,<13`** — moviepy 2.2.1 hard-pins `pillow<12.0`, creating an unresolvable conflict against the plan's pin. Pillow 11.3 covers every Phase-1 use (Image.open / resize / save / ImageFont.truetype). Documented inline in pyproject.toml as a `# NOTE (Rule 3 deviation)` comment so the next planner notices it.
2. **Static TTF over variable font** for Montserrat-SemiBold — FFmpeg libass `force_style=FontName=Montserrat SemiBold` lookup keys on the *embedded* family/style strings, not the filename. Static TTFs ship those reliably; variable fonts can confuse libass on FontName resolution.
3. **NASA PIA17005 chosen over a generic Hubble starfield** — high-res 4095x2842 source gives a clean LANCZOS downscale to 1920x1080 with no aliasing; the cropped center frame reads as deep-space which fits the dark/horror sci-fi brand. Provenance recorded in `assets/.gitkeep`.
4. **Throwaway acquisition script not committed** — `_get_assets.py` was used to download the placeholder + font, then deleted. Only the artifacts ship; reproduction info lives in `assets/.gitkeep`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 — Blocking issue] Pillow pin conflicts with moviepy 2.2.1**
- **Found during:** Task 2 (`pip install -e .[dev]`)
- **Issue:** Plan specified `Pillow>=12.2,<13` but moviepy 2.2.1 declares `pillow<12.0,>=9.2.0`. pip's resolver bailed with `ResolutionImpossible`.
- **Fix:** Loosened the Pillow constraint to `Pillow>=11,<12`. Phase 1 only uses Image.open / resize / save / ImageFont.truetype — all stable in Pillow 11.x. Added an inline comment in `pyproject.toml` flagging this for the next planner.
- **Files modified:** `pyproject.toml`
- **Verification:** `pip install -e .[dev]` exits 0 with Pillow 11.3.0 selected; Task 3 image fit-and-resize pipeline works end-to-end.
- **Committed in:** `3783ab9` (Task 2)

---

**Total deviations:** 1 auto-fixed (Rule 3 — blocking install conflict)
**Impact on plan:** Zero scope impact. The plan's must_haves still hold (`pyproject.toml exists with locked deps`; `pip install -e .[dev]` succeeds; render stage will get an ample-quality Pillow). The pin should be revisited once moviepy lifts its cap.

## Issues Encountered

None. The Pillow conflict was caught and resolved during Task 2 install (logged above as a Rule-3 deviation, not as a planning issue).

## Authentication Gates

None. Plan 01-01 makes no API calls — only system installs (handled by orchestrator before spawn) and local file writes / pip resolves.

## User Setup Required

None for Plan 01-01 itself. The user will need to populate `.env` (copy from `.env.example`) before Plan 01-03's first non-`--dry-run` execution; that requirement was already documented in the README.

## Known Stubs

These are **planned scaffolding stubs** (explicit per the plan's `<action>`), not data-flow stubs blocking the project goal. They exist to satisfy CLI shape (Plan 01-01) so subsequent plans can fill bodies without restructuring imports.

| File | Symbol | Reason | Resolved by |
|------|--------|--------|-------------|
| `src/cli.py` | `create()` body | Plan 01-01 establishes the flag surface; pipeline wiring is Plan 01-03's job | Plan 01-03 |
| `src/cli.py` | `validate()` body | D-03: reserved for Phase 4 | Phase 4 |
| `src/cli.py` | `quota()` body | D-28: defined now, body trivial; wired to `infra.quota_log.summarize_today` | Plan 01-02 |
| `tests/conftest.py` | (empty) | Plan 01-02/03 add real fixtures | Plan 01-02 |
| `src/{stages,infra}/__init__.py` | (empty) | Empty package markers; Plans 01-02/03 add modules | Plans 01-02 / 01-03 |
| `src/prompts/.gitkeep` | (empty file) | Directory placeholder; Plan 01-03 adds prompt templates | Plan 01-03 |

All stubs print "not implemented" and exit 0 cleanly — no silent NoOps that could be mistaken for completed features.

## Verification Snapshot

```
$ py -3.12 --version
Python 3.12.10

$ "C:/Users/Admin/AppData/Local/Microsoft/WinGet/Links/ffmpeg.exe" -version | head -1
ffmpeg version 8.1-full_build-www.gyan.dev Copyright (c) 2000-2026 the FFmpeg developers

$ ffmpeg -hide_banner -filters | grep -E "(^| )(subtitles|zoompan|xfade|sidechaincompress) "
 .. sidechaincompress AA->A      Sidechain compressor.
 .. subtitles         V->V       Render text subtitles onto input video using the libass library.
 .S xfade             VV->V      Cross fade one video with another video.
 .. zoompan           V->V       Apply Zoom & Pan effect.

$ .venv/Scripts/python.exe --version
Python 3.12.10

$ .venv/Scripts/python.exe -m src --help
 Usage: python -m src [OPTIONS] COMMAND [ARGS]...
 ...
 create    Generate a sci-fi video from a topic seed.
 validate  Validate a finished video (Phase 4).
 quota     Show today's API usage.

$ .venv/Scripts/python.exe -m src create --help | grep -cE '\-\-quick|\-\-dry-run|\-\-resume|\-\-force|\-\-from-stage|\-\-seed|\-\-ignore-quota'
7

$ .venv/Scripts/python.exe -c "from PIL import Image, ImageFont; \
  img=Image.open('assets/placeholder.png'); assert img.size==(1920,1080); \
  f=ImageFont.truetype('assets/fonts/Montserrat-SemiBold.ttf',24); n=f.getname(); \
  assert 'Montserrat' in n[0] and 'SemiBold' in n[1]; print('OK',img.size,n)"
OK (1920, 1080) ('Montserrat', 'SemiBold')
```

All plan-level acceptance criteria pass.

## Self-Check: PASSED

All 17 claimed files exist on disk; all 3 task commits exist in git history (`94c8c23`, `3783ab9`, `addba9d`).
