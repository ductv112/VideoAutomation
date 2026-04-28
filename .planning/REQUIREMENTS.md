# Requirements: ToolViewYoutube

**Defined:** 2026-04-28
**Core Value:** One command in, one publishable 25-min dark sci-fi space horror video out — script, narration, visuals, subtitles, thumbnail, metadata — all from a single topic seed, free-tier APIs only.

## v1 Requirements

Requirements for initial release. Each maps to roadmap phases.

### Foundation

- [ ] **FOUND-01**: Stage runner with file-based skip-if-exists pipeline (`output/<slug>/` artifacts)
- [ ] **FOUND-02**: CLI entry point `python -m src create "topic seed"` via Typer
- [ ] **FOUND-03**: Layered config (`.env` → `config.yaml` → CLI args) via pydantic-settings
- [ ] **FOUND-04**: `--quick` flag (60s test video) and `--dry-run` flag (no API calls, print plan + quota estimate)
- [ ] **FOUND-05**: `--resume` and `--force <stage>` flags for crash recovery
- [ ] **FOUND-06**: Persistent quota log `output/.quota.jsonl` (Gemini + TTS + Nano Banana usage)
- [ ] **FOUND-07**: Pre-flight quota check refuses pipeline start if today's usage > 80%
- [ ] **FOUND-08**: Content-addressed cache (`infra/cache.py` via diskcache) keyed by hash(prompt + model + version + seed + params)
- [ ] **FOUND-09**: Retry wrapper (`infra/retry.py` via tenacity) with exp backoff 1-60s, max 5 attempts, 429/5xx only
- [ ] **FOUND-10**: Per-video log `output/<slug>/_run.log` via loguru
- [ ] **FOUND-11**: Windows-safe slug derivation (handles reserved chars, emoji, length limits)

### Variance (Anti-Slop)

- [ ] **VAR-01**: Random scene count per video (100-150) for pacing variation
- [ ] **VAR-02**: BGM track rotation across 8-12 vetted tracks (no two consecutive videos same track)
- [ ] **VAR-03**: Opening style randomization (cold-open / teaser / question hook)
- [ ] **VAR-04**: Title formula rotation across 7 patterns
- [ ] **VAR-05**: Channel diversity audit logged in `_run.log` (last-5-videos summary)

### Script Generation

- [ ] **SCRIPT-01**: Generate 3,400-3,800 word dark sci-fi space horror script via `gemini-2.5-pro` from topic seed
- [ ] **SCRIPT-02**: Cold-open hook 20-40s (no "Hello and welcome" patterns)
- [ ] **SCRIPT-03**: 3-act structure with mid-roll cliffhanger ~12-13 min
- [ ] **SCRIPT-04**: First-person POV, fictional framing, cliffhanger ending with Part 2 CTA
- [ ] **SCRIPT-05**: Demonetized-words content scan (gore vocabulary blocklist) before TTS billing
- [ ] **SCRIPT-06**: Break script into 100-150 timed scenes via `gemini-2.5-flash` with image prompts and mood tags
- [ ] **SCRIPT-07**: Each scene specifies `source_hint` (NASA / Pexels / Imagen) based on content

### Voiceover (TTS)

- [ ] **TTS-01**: Voice = `en-US-Neural2-J` (deep male) via Google Cloud TTS — Studio voice deferred to v1.x behind verification spike
- [ ] **TTS-02**: Per-scene synthesis (never monolithic) at ~140 wpm via `speakingRate: 0.92-0.95`
- [ ] **TTS-03**: SSML `<break>` tags every 3-5 sentences for natural pacing
- [ ] **TTS-04**: Word-level subtitle timing via `faster-whisper` forced-alignment of TTS audio (NOT raw script or SSML marks)
- [ ] **TTS-05**: Force 48000 Hz stereo output throughout pipeline
- [ ] **TTS-06**: Per-scene retry on TTS failure (no full re-synthesis on partial failure)

### Visuals

- [ ] **VISUAL-01**: NASA Image and Video Library client (`httpx`) with license filter (reject named external photographers)
- [ ] **VISUAL-02**: Pexels client (`httpx`) for B-roll fallback
- [ ] **VISUAL-03**: Nano Banana (`gemini-2.5-flash-image`) client with hard cap ≤10 calls/video
- [ ] **VISUAL-04**: Source priority chain: NASA (60-70%) → Pexels (20-25%) → Nano Banana (≤10/video)
- [ ] **VISUAL-05**: Smart-crop / saliency-based 16:9 normalization with min-resolution gate
- [ ] **VISUAL-06**: Async parallel image fetch with semaphore (visuals stage runs parallel with TTS)
- [ ] **VISUAL-07**: On terminal Imagen quota failure, downgrade scene to neutral Pexels fallback (don't fail pipeline)

### Audio Mix

- [ ] **AUDIO-01**: Dark ambient/drone BGM library curated from YouTube Audio Library (8-12 tracks, shipped in `assets/bgm/`)
- [ ] **AUDIO-02**: VO at -16 LUFS, BGM static -28 to -32 LUFS via FFmpeg `loudnorm`
- [ ] **AUDIO-03**: Sidechain ducking via FFmpeg `sidechaincompress` (6-12 dB duck under VO)
- [ ] **AUDIO-04**: Final master `loudnorm=I=-14:TP=-1.0:LRA=11`

### Render

- [ ] **RENDER-01**: Ken Burns effect via FFmpeg `zoompan` (1.00→1.06-1.10 zoom over scene duration, direction round-robin)
- [ ] **RENDER-02**: Crossfade 0.6-0.8s via FFmpeg `xfade` between scenes; hard cuts at reveals; fade-to-black at act boundaries
- [ ] **RENDER-03**: Per-scene render to `_temp_clips/scene_NNN.mp4` (avoids OOM on 25-min single-pass)
- [ ] **RENDER-04**: Final concat via FFmpeg concat demuxer with `-c copy` (lossless, fast)
- [ ] **RENDER-05**: Burn-in subtitles via FFmpeg `subtitles` filter (Montserrat 22-26pt white + 2px black outline, bottom-center, MarginV=80)
- [ ] **RENDER-06**: CPS-validated subtitles (≤17 CPS, ≤42 chars/line, ≤2 lines, 1.0-5.0s display)
- [ ] **RENDER-07**: Final encode flags `-c:v libx264 -pix_fmt yuv420p -color_range tv -movflags +faststart -profile:v high -level 4.0 -ar 48000 -ac 2 -r 30 -fps_mode cfr`
- [ ] **RENDER-08**: Post-render ffprobe validation gate (asserts CFR 30/1, sample_rate 48000, pix_fmt yuv420p)
- [ ] **RENDER-09**: Per-scene clip cache (skip re-render if `_temp_clips/scene_NNN.mp4` exists and source unchanged)

### Metadata

- [ ] **META-01**: Generate title 50-65 chars from rotated formula library (7 patterns) via `gemini-2.5-flash`
- [ ] **META-02**: Generate description: 100-char above-fold hook + 5-7 manual non-spoiler chapters + exactly 3 hashtags
- [ ] **META-03**: Generate 15 SEO tags within 500-char total limit
- [ ] **META-04**: Generate 1280×720 thumbnail = Nano Banana base + Pillow text overlay (3-5 word, bold sans-serif yellow/red on dark)
- [ ] **META-05**: `metadata.json` includes `requires_altered_content_disclosure: true` and `made_for_kids: false`

### Output

- [ ] **OUT-01**: Output folder `output/<slug>/` containing: `video.mp4`, `thumbnail.png`, `subtitles.srt`, `metadata.json`, `script.txt`, `_run.log`
- [ ] **OUT-02**: `--validate` subcommand runs "Looks Done But Isn't" automated checklist (subtitle timing, audio levels, ffprobe gate, file sizes)

### Cost / Compliance

- [ ] **COST-01**: Stay within free tier of Gemini API + Google Cloud TTS at 1 video/day cadence
- [ ] **COST-02**: Disk caching for all API responses to reduce dev iteration cost
- [ ] **COMPLY-01**: All `metadata.json` flags set for YouTube compliance (altered content disclosure, MFK=false)

## v2 Requirements

Deferred to future release. Tracked but not in current roadmap.

### Voice Upgrade

- **TTS-V2-01**: Studio voice (`en-US-Studio-Q`) upgrade behind Phase-2 verification spike
- **TTS-V2-02**: Voice A/B test framework (config-driven voice selection)

### Auto-Upload

- **UPLOAD-V2-01**: YouTube Data API v3 integration for auto-upload
- **UPLOAD-V2-02**: Scheduled publishing (cron-driven daily upload)
- **UPLOAD-V2-03**: Auto-set "Altered content" disclosure on upload

### Bulk / Queue

- **BULK-V2-01**: Multi-video queue with priority
- **BULK-V2-02**: Web UI for queue management
- **BULK-V2-03**: Preview render before final encode

### Channel Quality

- **CHAN-V2-01**: Real-channel telemetry feedback loop (fetch analytics, tune prompts)
- **CHAN-V2-02**: Pixabay BGM library expansion after Content-ID vetting

### Other Niches

- **NICHE-V2-01**: Educational / motivation / news niche templates
- **NICHE-V2-02**: Vietnamese language support
- **NICHE-V2-03**: Shorts (30-60s) format

## Out of Scope

| Feature | Reason |
|---------|--------|
| View-inflation / sub-bot / engagement bot | YouTube ToS violation; detected and reversed; risks channel termination |
| Veo 3 video generation | Limited to 3×8s/day on Google AI Pro; not viable for 25-min content |
| Stable Diffusion local | User has no GPU; Imagen API + NASA + Pexels covers needs |
| Imagen 4 | No free tier as of 2026; Nano Banana is the free-tier path |
| `google-generativeai` SDK | Deprecated; archived as `deprecated-generative-ai-python`; use `google-genai` instead |
| MoviePy as primary render engine | Single-core bottleneck + memory leaks (#1189, #1535, #1901); FFmpeg subprocess is primary |
| Pixabay BGM in v1 | Content ID risk per Pixabay's own FAQ; YouTube Audio Library only for v1 |
| `<mark>` SSML tags on Studio voice | Studio voices reject these; Neural2 supports them but forced-alignment is more accurate anyway |
| `--pause-after` review checkpoints | User reviews only final video; no intermediate stage review |
| Female / configurable voice in v1 | Brand consistency for v1 — single male-deep voice |
| Multiple story tones in v1 | v1 locked to dark/horror sci-fi |
| Auto-upload to YouTube | User wants manual review before publishing |
| GPU-accelerated rendering | User has no GPU; CPU render at 15-30 min/video acceptable |

## Traceability

Updated during roadmap creation (2026-04-28). Every v1 requirement maps to exactly one phase.

| Requirement | Phase | Status |
|-------------|-------|--------|
| FOUND-01 | Phase 1 | Pending |
| FOUND-02 | Phase 1 | Pending |
| FOUND-03 | Phase 1 | Pending |
| FOUND-04 | Phase 1 | Pending |
| FOUND-05 | Phase 1 | Pending |
| FOUND-06 | Phase 1 | Pending |
| FOUND-07 | Phase 1 | Pending |
| FOUND-08 | Phase 1 | Pending |
| FOUND-09 | Phase 1 | Pending |
| FOUND-10 | Phase 1 | Pending |
| FOUND-11 | Phase 1 | Pending |
| VAR-01 | Phase 1 | Pending |
| VAR-02 | Phase 2 | Pending |
| VAR-03 | Phase 1 | Pending |
| VAR-04 | Phase 1 | Pending |
| VAR-05 | Phase 4 | Pending |
| SCRIPT-01 | Phase 1 | Pending |
| SCRIPT-02 | Phase 1 | Pending |
| SCRIPT-03 | Phase 1 | Pending |
| SCRIPT-04 | Phase 1 | Pending |
| SCRIPT-05 | Phase 1 | Pending |
| SCRIPT-06 | Phase 1 | Pending |
| SCRIPT-07 | Phase 1 | Pending |
| TTS-01 | Phase 1 | Pending |
| TTS-02 | Phase 1 | Pending |
| TTS-03 | Phase 1 | Pending |
| TTS-04 | Phase 1 | Pending |
| TTS-05 | Phase 1 | Pending |
| TTS-06 | Phase 1 | Pending |
| VISUAL-01 | Phase 2 | Pending |
| VISUAL-02 | Phase 2 | Pending |
| VISUAL-03 | Phase 2 | Pending |
| VISUAL-04 | Phase 2 | Pending |
| VISUAL-05 | Phase 2 | Pending |
| VISUAL-06 | Phase 2 | Pending |
| VISUAL-07 | Phase 2 | Pending |
| AUDIO-01 | Phase 2 | Pending |
| AUDIO-02 | Phase 2 | Pending |
| AUDIO-03 | Phase 2 | Pending |
| AUDIO-04 | Phase 2 | Pending |
| RENDER-01 | Phase 3 | Pending |
| RENDER-02 | Phase 3 | Pending |
| RENDER-03 | Phase 3 | Pending |
| RENDER-04 | Phase 3 | Pending |
| RENDER-05 | Phase 3 | Pending |
| RENDER-06 | Phase 3 | Pending |
| RENDER-07 | Phase 3 | Pending |
| RENDER-08 | Phase 3 | Pending |
| RENDER-09 | Phase 3 | Pending |
| META-01 | Phase 4 | Pending |
| META-02 | Phase 4 | Pending |
| META-03 | Phase 4 | Pending |
| META-04 | Phase 4 | Pending |
| META-05 | Phase 4 | Pending |
| OUT-01 | Phase 4 | Pending |
| OUT-02 | Phase 4 | Pending |
| COST-01 | Phase 4 | Pending |
| COST-02 | Phase 1 | Pending |
| COMPLY-01 | Phase 4 | Pending |

**Coverage:**
- v1 requirements: 59 total (corrected from earlier "47" doc-level summary; the enumerated REQ-IDs total 59)
- Mapped to phases: 59
- Unmapped: 0 ✓
- Duplicates: 0 ✓

**Per-phase counts:**
- Phase 1 (Foundation + Smoke Test): 28 requirements
- Phase 2 (Visual Pipeline + Audio Mix): 12 requirements
- Phase 3 (Production Render): 9 requirements
- Phase 4 (Polish + Resilience): 10 requirements

---
*Requirements defined: 2026-04-28*
*Last updated: 2026-04-28 — traceability filled in by roadmapper, coverage validated*
