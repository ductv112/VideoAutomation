# Project Research Summary

**Project:** ToolViewYoutube — AI Sci-Fi Video Producer
**Domain:** Single-user CLI for AI-generated long-form (25-min) faceless YouTube videos (dark sci-fi space horror, English, free-tier APIs, CPU-only Windows dev)
**Researched:** 2026-04-28
**Confidence:** HIGH on technical stack and architecture; MEDIUM-HIGH on niche features; HIGH on pitfalls (especially 2026 YouTube enforcement landscape)

## Executive Summary

This is a batch artifact pipeline, not a streaming or service. The keystone architectural decision is file-based stages with skip-if-exists: each stage (`script → plan → tts ⫽ visuals → render → metadata → thumbnail`) reads files from `output/<slug>/` and writes new files there. That single rule gives free resume-after-crash, free incremental dev, free isolation testing, and is non-negotiable given that a 25-min CPU render can take 15-30 minutes and OOM at minute 22 if anything is held in memory.

The technical stack is largely settled and high-confidence: `google-genai` 1.73 + `google-cloud-texttospeech` 2.36 + FFmpeg 7.1 (primary engine) + MoviePy 2.2 (compositing edge cases only) + Typer/pydantic-settings/diskcache/loguru. Two concrete free-tier path choices have to be made: image generation must route through `gemini-2.5-flash-image` (Nano Banana, 500/day) not Imagen 4 (no free tier); TTS word-timing has to fall back to forced-alignment because Studio voices reject `<mark>` SSML — see Conflicts Resolved below.

The dominant risk is not technical, it is policy. YouTube's January 2026 "Inauthentic Content" enforcement wave wiped 4.7B views and demonetized thousands of faceless AI channels — and the static-image + Ken Burns + TTS pattern this tool produces is precisely the targeted pattern. The user must explicitly decide whether v1 stays at "1 video end-to-end OK" (ship-then-validate) or absorbs human-in-loop checkpoints and structural variance from day one. This decision is a phase-zero gate, not a v2 retrofit. Recommended position: keep the v1 success criterion narrow (one publishable video), but bake two tool affordances into the architecture now — (a) review checkpoints between stages (script → review → narration; render → review → upload), and (b) per-video structural variance knobs (scene count, BGM, opening style) — because retrofitting these later is expensive and the cost to add them now is low.

## Stack (Final, Prescriptive)

**Core AI / API:**
- `google-genai` 1.73.x — unified Google Gen AI SDK (the older `google-generativeai` is deprecated/archived; do not use)
- `google-cloud-texttospeech` 2.36.x — TTS client; use `v1beta1` for `enableTimePointing` returns
- Models: `gemini-2.5-pro` (script, 25 RPD free), `gemini-2.5-flash` (plan/metadata, 15 RPM free), `gemini-2.5-flash-image` aka Nano Banana (image gen, 500 RPD free) — NOT Imagen 4 (no free tier)
- TTS voice: `en-US-Neural2-J` (deep male) as v1 default — Neural2 supports full SSML including `<mark>`. Studio voice (`en-US-Studio-Q`) is the v1.x upgrade target behind a Phase-2 verification spike

**Video / Audio:**
- FFmpeg 7.1+ (system, gyan.dev "release-full") — primary engine: `zoompan` (Ken Burns), `xfade`, `sidechaincompress`, `subtitles`, `loudnorm`, `libx264`
- `moviepy` 2.2.x — compositing edge cases only; never primary render or audio mix (single-core + memory leaks per issues #1189, #1535, #1901)
- `Pillow` 12.2.x — thumbnail composition + image pre-pad/crop
- `pydub` 0.25.1 — simple cuts/fades only (NOT for ducking)
- `faster-whisper` 1.x — forced-alignment subtitle generator (promoted from "fallback" to primary subtitle source per Conflicts Resolved #1)
- `srt` ~3.5 — SRT build/parse

**APIs / HTTP:**
- `httpx` (latest) — direct REST against NASA Image API and Pexels (no wrapper libs worth using)
- `tenacity` (latest) — retry decorator on every external call; retry only on 429/5xx, exp backoff 1-60s, max 5 attempts

**CLI / Infra:**
- `typer` 0.25.x — CLI (`python -m src create "topic"`)
- `pydantic-settings` 2.14.x + `PyYAML` + `python-dotenv` — layered config (.env → config.yaml → CLI args)
- `diskcache` 5.6.3 — content-addressed cache for every API call (key = hash(prompt + model + version + seed + params))
- `loguru` 0.7.3 — logging (this is an app, not a library)
- `python-slugify` — Windows-safe folder name derivation

**System:** Python 3.11 or 3.12; FFmpeg 7.1+ release-full build (verify filters at startup); bundled fonts (Bebas Neue/Anton for thumbnails, Montserrat 600+ for subtitles).

**Image-source priority (locked):** NASA (60-70%) → Pexels (20-25%) → Nano Banana (10-15%, hard cap ≤10 calls/video).
**BGM source (locked for v1):** YouTube Audio Library only — pre-downloaded library shipped in `assets/bgm/`. Pixabay forbidden in v1 (Content ID risk per Pitfall 13).

## Table Stakes (Minimum for v1)

A video missing any of these reads as "AI slop" and fails to retain past minute 2-3.

**Script:** Cold-open hook 20-40s (no "Hello and welcome"); 3-act structure 0-5/5-18/18-25 with mid-roll cliffhanger ~12-13 min; 3,400-3,800 words (140 wpm × 25 min ±10%); first-person POV; cliffhanger ending with Part 2 CTA; demonetization-safe vocabulary (no graphic gore); clearly fictional framing.

**Voiceover:** Neural2 or Studio tier male deep narrator (Standard/WaveNet rejected); ~140 wpm (`speakingRate: 0.92-0.95`); `<break>` after every 3rd-5th sentence; per-scene synthesis (never monolithic).

**Visuals:** 100-150 scenes for 25 min (avg 10-15s, range 6-18s); Ken Burns slow zoom on every still via FFmpeg `zoompan` (NOT MoviePy resize — judder); direction round-robin; 0.6-0.8s `xfade` crossfades + occasional hard cuts at reveals + fade-to-black at act boundaries; 1920×1080 30fps MP4; NASA primary; smart-crop / min-resolution gate; license-filter on NASA results.

**Audio:** Continuous dark-ambient/drone BGM (NOT cinematic-orchestral); VO at -16 LUFS, BGM static -28 to -32 LUFS, sidechain ducked via FFmpeg `sidechaincompress`; final master `loudnorm=I=-14:TP=-1.0:LRA=11`; force 48000 Hz stereo throughout; force CFR `-r 30 -fps_mode cfr`.

**Subtitles:** Burn-in (table stakes); white Montserrat 22-26pt, 2px black outline, bottom-center, MarginV=80; ≤42 chars/line, ≤2 lines, ≤17 CPS, 1.0-5.0s display; generated via forced alignment of actual TTS audio against script.

**Output / Encode:** Explicit final FFmpeg flags `-c:v libx264 -pix_fmt yuv420p -color_range tv -movflags +faststart -profile:v high -level 4.0 -ar 48000 -ac 2`; output folder `video.mp4`, `thumbnail.png`, `subtitles.srt`, `metadata.json`, `script.txt`, `_run.log`.

**Metadata:** Title 50-65 chars from formula library (7 patterns); description = 100-char above-fold hook + 5-7 manual non-spoiler chapters + exactly 3 hashtags; 15 SEO tags within 500-char limit; 1280×720 thumbnail = Nano Banana base + bold 3-5 word overlay (yellow/red on dark) + Pillow text composite; `metadata.json` includes `requires_altered_content_disclosure: true` and `made_for_kids: false`.

## Strategic Risks

### Risk 1 — YouTube 2026 "Inauthentic Content" enforcement targets exactly this pattern
**Severity:** Channel-fatal. Detection is channel-level (uniform structure across uploads), not video-level. The static-image + Ken Burns + TTS narration pattern this tool produces is the targeted pattern.
**Mitigation:** Bake `--pause-after <stage>` review checkpoints into CLI; bake per-video structural variance into config (scene count 100-150 random, BGM track rotation across 8-12 vetted, opening-style toggle, title formula rotation, thumbnail palette variant); cap upload cadence at 1 video / 1-3 days in user docs; mix visual sources (already encoded by NASA-primary policy); diversity audit logged in `_run.log`.
**Phase:** Phase 0 (variance config, pause flags) + Phase 5 (diversity audit logging, prompt-tuning to avoid template echo).

### Risk 2 — Render losing 25 min of work on a single crash
**Severity:** Productivity-fatal. CPU render is 15-30 min; OOM at minute 22 means total restart with re-billed quotas if not checkpointed.
**Mitigation:** File-based skip-if-exists at every stage + per-scene clip caching in render + `_temp_clips/scene_NNN.mp4` artifacts kept until final concat succeeds. CLI flags `--resume`, `--force <stage>`, `--from-stage <n>`.
**Phase:** Phase 0 (foundational, blocks every later phase).

### Risk 3 — Free-tier quota exhaustion mid-pipeline (post-Dec-2025 Google cuts)
**Severity:** Pipeline-fatal. Imagen 2 IPM and Gemini 2.5 Flash ~20 RPD mean naive code dies at scene 30 of 150.
**Mitigation:** Source-priority chain enforced as code (NASA → Pexels → Nano Banana); ≤10 Nano Banana calls/video hard cap (fail planning stage if budget violated); per-call rate-limit wrappers (token-bucket); persistent `output/.quota.jsonl`; pre-flight refuses pipeline start if today's budget > 80%; aggressive disk caching during dev.
**Phase:** Phase 1+ on every API stage; Phase 2 explicit budget enforcer.

### Risk 4 — Altered Content disclosure / demonetization due to script tone
**Severity:** Monetization-fatal but recoverable. AI narration of "realistic-looking documentary" content without disclosure → repeated YPP suspension. Graphic gore vocabulary → yellow-icon limited-ads.
**Mitigation:** Default `requires_altered_content_disclosure: true`; script prompt enforces fictional framing and forbids gore vocabulary; post-script content-scan against demonetized-words list before TTS billing; `made_for_kids: false` explicit; thumbnail prompt enforces dark palette to dodge MFK auto-flag.
**Phase:** Phase 1 (Script prompt + content scan); Phase 4 (Metadata flags + dark-tone enforcement).

### Risk 5 — Audio/video sync + iOS playback failure
**Severity:** Output-quality-fatal but easy to prevent. 1ms/sec drift = 1.5s desync over 25 min; missing `-pix_fmt yuv420p` → black-screen on iOS Safari.
**Mitigation:** Force 48000 Hz stereo at audio mix; force CFR 30fps on final encode; explicit FFmpeg flag set; post-render ffprobe validation gate (asserts r_frame_rate == 30/1, sample_rate == 48000, pix_fmt == yuv420p); manual minute-24 scrub in "Looks Done But Isn't" checklist.
**Phase:** Phase 2 (sample-rate canonicalization); Phase 3 (CFR + explicit encode flags + ffprobe gate).

## Conflicts Resolved

### Conflict 1 — TTS word-timing strategy
**Conflict:** STACK.md recommended Studio voice + `<mark>` SSML + `time_points`. FEATURES.md (verified at Google Cloud docs) states Studio voices do NOT support `<mark>`/`<emphasis>`/`<prosody>`/`<lang>`. PITFALLS.md #8 adds that even where marks are returned, they drift 200-500ms over 25 min.

**Resolution: Hybrid Option A + B + D.**
- **v1 default voice: `en-US-Neural2-J`** (deep male). Neural2 supports the full SSML set including `<mark>`. Quality is "less deep" than Studio but well above slop threshold (FEATURES table-stakes accept Neural2; only Standard/WaveNet rejected). Free tier covers 1M chars/month — same as Studio.
- **Subtitle source = `faster-whisper` forced-alignment of TTS output**, not SSML marks. Even with Neural2's mark support, marks drift 200-500ms over long-form. Cost: one extra ~30s CPU pass at end of TTS stage. Benefit: timing accurate against actual waveform regardless of voice — de-risks future voice swap.
- **Studio voice becomes v1.x upgrade target** behind Phase-2 verification spike (~2 hours): empirically test (a) does Studio actually reject `<mark>`, (b) is `time_points` populated under `v1beta1` even without marks, (c) does the audible quality gap vs Neural2 justify the SSML downgrade.

### Conflict 2 — Imagen quota tightness
**Conflict:** STACK.md recommends Nano Banana (500 RPD). PITFALLS.md #6 notes Dec 2025 cuts and recommends ≤10 Imagen calls/video budget cap.

**Resolution:**
- **Model:** `gemini-2.5-flash-image` (Nano Banana) via `google-genai` `client.models.generate_content(model="gemini-2.5-flash-image", ...)`. Imagen 4 stays out of v1.
- **Strategy:** Source-priority chain enforced in code: NASA (target 60-70%) → Pexels (20-25%) → Nano Banana (≤10 calls/video, hard cap). Plan stage emits per-scene `source_hint`; visuals stage walks the chain per scene with cache; Imagen call only fires after NASA + Pexels both miss.
- **Fallback chain on 429/quota:** retry with exp backoff (1s base, 60s max, 5 attempts); on terminal failure, downgrade scene to neutral Pexels space-stock fallback rather than failing pipeline.
- **Persistent quota log:** `output/.quota.jsonl` tracks daily Nano Banana + Gemini Pro + Gemini Flash + TTS char usage.

### Conflict 3 — Inauthentic Content enforcement vs. v1 minimal scope
Strategic conflict between PROJECT.md's "1 video end-to-end OK" and PITFALLS.md's evidence that the v1 architecture *is* the targeted pattern. **Synthesizer recommendation:** Keep v1 success criterion narrow but add two cheap architectural affordances now (`--pause-after` checkpoints + variance config knobs) because retrofitting them is expensive (~1 day to add now, 3-5 days later).

## Open Questions for User

1. **Inauthentic Content stance** — Add Phase 0 affordances now (recommended) vs. strict minimal v1?
2. **TTS voice tier** — Neural2 (recommended) or Studio (deferred behind spike)?
3. **BGM library** — YouTube Audio Library only (recommended) or accept Pixabay risk?
4. **Variance config knobs** — Acceptable to add scene count / BGM rotation / opening style / title formula / thumbnail palette knobs?
5. **Review-checkpoint UX** — `--pause-after` flags or separate subcommands?
6. **Imagen call budget** — Confirm ≤10/video or lift to 20-30?

## Suggested Phase Boundaries (5 Phases — Coarse Granularity)

### Phase 0: Scaffolding + Foundational Affordances
**Delivers:** project skeleton, slug utility (Windows-safe), stage-runner abstraction, `infra/cache.py`, `infra/retry.py`, `infra/quota_log.py`, CLI flags (`--quick`, `--dry-run`, `--resume`, `--force`, `--pause-after`), variance config keys, loguru per-video `_run.log`.
**Validates:** `python -m src create --quick --dry-run "topic"` prints planned API calls + quota estimate without making calls.

### Phase 1: Skeleton + Smoke Test
**Delivers:** `infra/llm_client.py` (google-genai), `infra/tts_client.py` (Neural2), `infra/ffmpeg_wrapper.py`; `stages/script.py`, `stages/plan.py`, `stages/tts.py`, `stages/render.py` (minimal 1-image), `stages/metadata.py` (with disclosure flags); demonetized-words content scan; faster-whisper forced-alignment subtitles.
**Validates:** `python -m src create --quick "abandoned mining station on Europa"` produces 60s `video.mp4` with audio + subs + `metadata.json`.
**Spike:** Studio voice SSML / `time_points` empirical verification (~2 hrs).

### Phase 2: Visual Pipeline + Audio Mix
**Delivers:** `infra/nasa_client.py` (license filter), `infra/pexels_client.py`, `infra/imagen_client.py` (≤10/video cap); `stages/visuals.py` with NASA→Pexels→Nano Banana fallback; `effects/smart_crop.py`; `effects/audio_mix.py` (FFmpeg sidechain, 48000 Hz, `loudnorm`); BGM library (8-12 YT Audio Library tracks); TTS+Visuals parallel fork.
**Validates:** 5-scene test pulls real images (≥3 NASA, ≤2 Imagen); audio mix shows VO above ducked BGM.

### Phase 3: Production Render
**Delivers:** `effects/ken_burns.py` (FFmpeg `zoompan`); `effects/crossfade.py` (FFmpeg `xfade`); `stages/render.py` upgraded to per-scene FFmpeg → `_temp_clips/scene_NNN.mp4` → concat demuxer → audio mix → subtitle burn-in; explicit final encode flags; ffprobe validation gate.
**Validates:** Full 25-min video renders on CPU in <30 min; resume after kill works; iOS Safari plays result.

### Phase 4: Polish + Resilience
**Delivers:** `stages/thumbnail.py` (Nano Banana + Pillow text overlay); `stages/metadata.py` upgraded (title formula rotation, chapters, exact 3 hashtags, MFK + disclosure flags); subtitle CPS validator; channel diversity audit logging; `--validate` subcommand with "Looks Done But Isn't" checklist.
**Validates:** Three consecutive unattended videos succeed; spot-checks pass.

### Phase 5: Quality Pass
**Delivers:** Iterated `prompts/*.txt`; tuned variance config; BGM library curation via unlisted-test-upload Content ID checks; first publishable video; diversity-audit pass on 5 videos.
**Validates:** First public upload — no Content ID claim 24h, no MFK auto-flag, no demonetization signal at 7 days.

---
*Research completed: 2026-04-28*
*Ready for roadmap: yes — pending user resolution of Open Questions #1-#6.*
