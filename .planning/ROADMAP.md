# Roadmap: ToolViewYoutube — AI Sci-Fi Video Producer

## Overview

Four phases take this project from empty repo to a CLI that produces a publish-ready 25-min dark sci-fi space horror video from a single topic seed. Phase 1 puts the file-based skip-if-exists pipeline in the ground and proves it end-to-end with a 60-second smoke test. Phase 2 wires up the real visual sourcing chain (NASA → Pexels → Nano Banana) and the FFmpeg sidechain audio mix in parallel. Phase 3 upgrades the render to Ken Burns + crossfade + two-pass-with-ffprobe-gate so the full 25-min video actually survives a 30-min CPU render. Phase 4 closes out with thumbnail, full metadata, the `--validate` "Looks Done But Isn't" subcommand, channel-diversity audit logging, and prompt iteration — the polish that turns "video came out" into "video survives YouTube's 2026 Inauthentic Content sweep."

**Granularity:** coarse (4 phases). Consolidated from research's 6-phase suggestion: the original Phase 0 (Foundation) and Phase 1 (Smoke Test) merge into a single Foundation+Smoke phase with the smoke test as its terminal gate, and the original Phase 5 (Quality Pass / prompt iteration) folds into Phase 4 since prompt tuning is iterative work that piggybacks on the existing pipeline rather than a discrete deliverable.

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3, 4): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [x] **Phase 1: Foundation + Smoke Test** — File-based stage runner, infra layer, and a 60-second video produced end-to-end via `--quick` (completed 2026-04-29)
- [ ] **Phase 2: Visual Pipeline + Audio Mix** — Real NASA→Pexels→Nano Banana sourcing chain with budget cap, BGM library, and FFmpeg sidechain ducking
- [ ] **Phase 3: Production Render** — Ken Burns + crossfade two-pass per-scene render that survives full 25-min CPU encode and passes ffprobe gate
- [ ] **Phase 4: Polish + Resilience** — Thumbnail, full metadata, `--validate` checklist, diversity audit, prompt iteration, three-videos-unattended proof

## Phase Details

### Phase 1: Foundation + Smoke Test
**Goal**: Prove the file-based skip-if-exists pipeline end-to-end by producing a watchable 60-second video from a topic seed with a single command.
**Depends on**: Nothing (first phase)
**Requirements**: FOUND-01, FOUND-02, FOUND-03, FOUND-04, FOUND-05, FOUND-06, FOUND-07, FOUND-08, FOUND-09, FOUND-10, FOUND-11, VAR-01, VAR-03, VAR-04, SCRIPT-01, SCRIPT-02, SCRIPT-03, SCRIPT-04, SCRIPT-05, SCRIPT-06, SCRIPT-07, TTS-01, TTS-02, TTS-03, TTS-04, TTS-05, TTS-06, COST-02
**Success Criteria** (what must be TRUE):
  1. `python -m src create --quick "abandoned mining station on Europa"` produces `output/<slug>/video.mp4` (≈60s) with audible Neural2-J narration, burned-in subtitles synced to actual audio (faster-whisper forced-alignment), and a single placeholder still image.
  2. `python -m src create --dry-run "topic"` prints the planned API call list and quota estimate without spending any quota; pre-flight refuses to start if `output/.quota.jsonl` shows today's usage > 80%.
  3. Killing the pipeline mid-stage and re-running the same command resumes from the last completed artifact (skip-if-exists) without re-billing Gemini, TTS, or Nano Banana; `--force <stage>` selectively re-runs one stage.
  4. The demonetized-words content scan rejects scripts containing gore vocabulary *before* TTS billing; rejected scripts trigger one regeneration attempt with a re-prompt.
  5. Each `--quick` run randomizes scene count, opening style, and title formula from variance config; `output/<slug>/_run.log` records which knobs fired.
**Plans:** 3/3 plans complete

**Risks mitigated** (per research/SUMMARY.md):
- Risk #2 (Render losing 25 min on a single crash) — file-based stages + skip-if-exists is foundational
- Risk #3 (Free-tier quota exhaustion mid-pipeline) — quota log + pre-flight + content-addressed cache built in from day one
- Risk #4 partial (Altered Content disclosure / demonetization due to script tone) — script prompt + demonetized-words scan land here
- Pitfall #17 (Windows path issues) — Windows-safe slug utility tested with adversarial input
- Pitfall #20 (Over-engineering v1) — explicit single-CLI single-shot scope, no queue/DB/UI

Plans:
- [x] 01-01-PLAN.md — Wave 1: Environment install (Python 3.12 + FFmpeg 7.1 release-full), pyproject + package skeleton, Typer CLI shell, asset acquisition (placeholder PNG + Montserrat font)
- [x] 01-02-PLAN.md — Wave 2: Infra primitives — slug, layered config, diskcache, tenacity retry + token bucket, JSONL quota log + preflight, demonetized-words content scan, FFmpeg subprocess wrapper + ffprobe gate, loguru per-video logging, Stage runner skeleton (skip-if-exists + --force cascade + --dry-run), all unit tests
- [x] 01-03-PLAN.md — Wave 3: Content pipeline — google-genai LLM client + Cloud TTS Neural2-J client (both with mock_mode), script/plan/tts/render/metadata stages, faster-whisper forced-alignment subtitles, prompt templates + title formula library, mock-mode end-to-end test, then manual API-key + smoke-test gate
**UI hint**: no

---

### Phase 2: Visual Pipeline + Audio Mix
**Goal**: Replace the smoke test's placeholder image and silent-mix with real NASA/Pexels/Nano Banana scene visuals and a sidechain-ducked BGM mix at canonical 48kHz.
**Depends on**: Phase 1
**Requirements**: VISUAL-01, VISUAL-02, VISUAL-03, VISUAL-04, VISUAL-05, VISUAL-06, VISUAL-07, AUDIO-01, AUDIO-02, AUDIO-03, AUDIO-04, VAR-02
**Success Criteria** (what must be TRUE):
  1. A 5-scene `--quick` test pulls images from real APIs with the source-priority chain enforced: ≥3 from NASA (license-filtered to reject named external photographers), ≤2 from Pexels or Nano Banana combined, and Nano Banana never exceeds 10 calls/video (planning fails closed if budget would be violated).
  2. On terminal Nano Banana 429/quota failure, the visuals stage downgrades the affected scene to a neutral Pexels space-stock fallback and the pipeline continues — it does not crash.
  3. Visuals stage runs in parallel with TTS (`asyncio.gather`) on the same `plan.json`, with a per-provider semaphore capping concurrent NASA/Pexels/Nano Banana calls; wall-clock for a 5-scene run is closer to `max(tts, visuals)` than `tts + visuals`.
  4. Audio mix produces a 48kHz stereo file where VO sits at -16 LUFS, BGM static-bed sits at -28 to -32 LUFS, and FFmpeg `sidechaincompress` ducks BGM 6-12 dB under VO with smooth attack/release (no audible "wave" in/out); final master meets `loudnorm=I=-14:TP=-1.0:LRA=11`.
  5. BGM track selected from the 8-12 vetted YouTube Audio Library tracks shipped in `assets/bgm/` rotates per video — no two consecutive runs (tracked in `_run.log`) pick the same track.

**Risks mitigated** (per research/SUMMARY.md):
- Risk #3 (Free-tier quota exhaustion) — explicit ≤10 Nano Banana cap enforced at planning stage
- Risk #5 partial (Audio/video sync) — 48000 Hz canonicalization happens here
- Pitfall #10 (BGM ducking too loud / too aggressive) — sidechain compression with LUFS targets
- Pitfall #11 (Image aspect-ratio chaos) — smart-crop + min-resolution gate in VISUAL-05
- Pitfall #12 (NASA non-PD images) — license filter rejects named external photographers
- Pitfall #13 (Pixabay Content ID) — YouTube Audio Library only, Pixabay forbidden in v1

**Plans**: TBD
**UI hint**: no

---

### Phase 3: Production Render
**Goal**: Upgrade the minimal-render in Phase 1 to a per-scene Ken Burns + crossfade two-pass FFmpeg pipeline that produces a full 25-min 1920×1080 30fps video on CPU and passes the post-render ffprobe validation gate.
**Depends on**: Phase 2
**Requirements**: RENDER-01, RENDER-02, RENDER-03, RENDER-04, RENDER-05, RENDER-06, RENDER-07, RENDER-08, RENDER-09
**Success Criteria** (what must be TRUE):
  1. A full 25-min run on CPU completes in under 30 minutes wall-clock; per-scene clips land in `_temp_clips/scene_NNN.mp4` and final `video.mp4` is concatenated via FFmpeg concat demuxer with `-c copy` (no re-encode).
  2. Killing the render mid-way (e.g., at scene 47 of 120) and re-running resumes from the first missing `_temp_clips/scene_NNN.mp4` — already-rendered scenes are not re-encoded.
  3. Ken Burns motion is visibly smooth at 30fps via FFmpeg `zoompan` (no judder/stepping at slow zoom rates), direction round-robins across scenes, crossfades are 0.6-0.8s `xfade`, hard cuts at marked reveal scenes, and act boundaries get fade-to-black.
  4. Post-render ffprobe gate asserts: `r_frame_rate == 30/1` (CFR), `sample_rate == 48000`, `pix_fmt == yuv420p`, `color_range == tv` — pipeline fails loudly if any assertion misses; the resulting MP4 plays without black-screen on iOS Safari.
  5. Burned subtitles use Montserrat 22-26pt white + 2px black outline at MarginV=80; the SRT itself is CPS-validated (≤17 CPS, ≤42 chars/line, ≤2 lines, 1.0-5.0s display) and a minute-24 spot-check shows no drift between subtitle and waveform.

**Risks mitigated** (per research/SUMMARY.md):
- Risk #2 (Render losing 25 min on a single crash) — per-scene clip cache makes resume cheap
- Risk #5 (Audio/video sync drift + iOS playback failure) — CFR + explicit encode flags + ffprobe gate
- Pitfall #4 (MoviePy memory blow-up) — two-pass-per-scene avoids 25-min single-pass OOM
- Pitfall #9 (Ken Burns judder) — FFmpeg `zoompan` not MoviePy resize
- Pitfall #14 (Wrong pixel format → iOS black-screen) — explicit `-pix_fmt yuv420p -color_range tv`
- Pitfall #19 (Subtitle CPS too high) — automated CPS validator post-render
- Pitfall #22 (Subtitle accuracy) — already on forced-alignment path from Phase 1

**Plans**: TBD
**UI hint**: no

---

### Phase 4: Polish + Resilience
**Goal**: Ship the last assets (thumbnail, full metadata, validation harness) and harden the tool to where three consecutive unattended videos succeed and a manually-uploaded video survives YouTube's 2026 inauthenticity heuristics.
**Depends on**: Phase 3
**Requirements**: META-01, META-02, META-03, META-04, META-05, OUT-01, OUT-02, VAR-05, COST-01, COMPLY-01
**Success Criteria** (what must be TRUE):
  1. `output/<slug>/` contains every required deliverable: `video.mp4`, `thumbnail.png` (1280×720 = Nano Banana base + Pillow text overlay, 3-5 word bold yellow/red on dark), `subtitles.srt`, `metadata.json`, `script.txt`, `_run.log` — and `metadata.json` includes `requires_altered_content_disclosure: true` and `made_for_kids: false`.
  2. Title comes from rotated formula library (7 patterns), is 50-65 chars, and the description has a 100-char above-fold hook + 5-7 manually-formatted non-spoiler chapters + exactly 3 hashtags + 15 SEO tags totaling ≤500 chars.
  3. `python -m src validate <slug>` runs the "Looks Done But Isn't" automated checklist (CPS, audio LUFS, ffprobe CFR/sample-rate/pix_fmt gate, file sizes, metadata flags, subtitle-text-vs-waveform alignment) and exits non-zero if any check fails.
  4. `_run.log` ends with a "Channel Diversity Audit" block summarizing the last 5 videos: scene counts, BGM tracks, opening styles, title formulas, source-mix percentages — visibly varied, not a uniform pattern.
  5. Three consecutive `python -m src create "<topic>"` invocations on different topic seeds produce three complete output folders unattended, all pass `--validate`, and total Gemini + Nano Banana + TTS usage stays under daily free-tier limits per `output/.quota.jsonl`.

**Risks mitigated** (per research/SUMMARY.md):
- Risk #1 (YouTube 2026 Inauthentic Content enforcement) — VAR-05 diversity audit + prompt-tuning iteration + manual-feeling thumbnail variant + structural variance (which was scaffolded in Phase 1) all converge here
- Risk #4 (Altered Content disclosure / demonetization) — explicit `requires_altered_content_disclosure: true` + `made_for_kids: false` flags + dark-tone thumbnail prompt
- Pitfall #15 (MFK misclassification) — dark-tone title/description/thumbnail enforced
- Pitfall #18 (AI thumbnail copyright) — Pillow text overlay always applied
- Pitfall #21 partial (No `--quick` mode) — already covered Phase 1; here we add `--validate`
- Iterative prompt tuning (research's old "Phase 5 Quality Pass") folded in as ongoing work using the now-stable pipeline

**Plans**: TBD
**UI hint**: no

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Foundation + Smoke Test | 3/3 | Complete    | 2026-04-29 |
| 2. Visual Pipeline + Audio Mix | 0/TBD | Not started | - |
| 3. Production Render | 0/TBD | Not started | - |
| 4. Polish + Resilience | 0/TBD | Not started | - |

---

*Roadmap created: 2026-04-28*
*Coverage: 59/59 v1 requirements mapped (no orphans, no duplicates).*
*Note: REQUIREMENTS.md doc-level summary lists "47 total" — actual enumerated REQ-IDs total 59. Discrepancy will be fixed in REQUIREMENTS.md traceability update.*
