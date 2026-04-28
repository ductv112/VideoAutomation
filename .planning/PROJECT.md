# ToolViewYoutube — AI Sci-Fi Video Producer

## What This Is

A Python CLI tool that generates publish-ready 25-minute English sci-fi space horror videos for YouTube — script, narration, visuals, subtitles, thumbnail, title/description/tags — all from a single topic seed. Output is a complete folder ready for manual upload to YouTube. Built for one user (the owner) running a faceless YouTube channel in the dark/cosmic-horror sci-fi niche.

## Core Value

**One command in, one publishable video out.** If the tool can't reliably produce a complete 25-min video with all upload assets from a single command, nothing else matters.

## Requirements

### Validated

(None yet — ship to validate)

### Active

- [ ] **SCRIPT-01**: Generate 25-min dark/horror sci-fi space story script (~3500-4000 words) from a topic seed via Gemini API
- [ ] **SCRIPT-02**: Break script into 100-150 timed scenes with image prompts and mood tags
- [ ] **TTS-01**: Convert script to male-deep-narrative voiceover via Google Cloud TTS (Studio voice) with word-level timing
- [ ] **VISUAL-01**: Source images from NASA Image API (primary, public domain) for space shots
- [ ] **VISUAL-02**: Fallback to Pexels for B-roll when NASA doesn't match
- [ ] **VISUAL-03**: Generate custom scenes via Imagen API when stock sources don't fit
- [ ] **RENDER-01**: Assemble video with Ken Burns effect (slow zoom/pan on stills)
- [ ] **RENDER-02**: Add crossfade transitions between scenes (0.5-1s)
- [ ] **RENDER-03**: Mix BGM (sci-fi/dark ambient) with voiceover ducking
- [ ] **RENDER-04**: Burn-in English subtitles synced to voiceover
- [ ] **RENDER-05**: Output 1920x1080 MP4 at 30fps
- [ ] **META-01**: Generate CTR-optimized title (60-70 chars) via Gemini
- [ ] **META-02**: Generate description with timestamps and hashtags
- [ ] **META-03**: Generate 15 SEO tags
- [ ] **META-04**: Generate 1280x720 thumbnail (Imagen + text overlay)
- [ ] **CLI-01**: Single command entry point: `python -m src create "topic seed"`
- [ ] **OUT-01**: Output folder per video: video.mp4, thumbnail.png, subtitles.srt, metadata.json, script.txt
- [ ] **COST-01**: Stay within free tier of Gemini API + Google Cloud TTS for normal usage (1 video/day)

### Out of Scope

- **Auto-upload to YouTube** — User uploads manually; YouTube Data API integration deferred to v2
- **Bulk queue / batch processing** — v1 targets 1 video at a time; multi-video queue deferred
- **Web UI / dashboard** — CLI-only for v1; visual queue management deferred
- **Other niches** (educational, motivation, news, kids) — v1 specialized for dark sci-fi space horror; generalizing later
- **Other languages** — English-only for v1; Vietnamese/multilingual deferred
- **Shorts (30-60s)** — v1 produces 25-min long-form only
- **Veo 3 video generation** — Limited to 3 clips × 8s/day on Google AI Pro, not viable for 25-min content
- **Stable Diffusion local** — User has no GPU, falls back to Imagen API only
- **GPU-accelerated rendering** — CPU-only render acceptable (15-30 min/video)
- **View-inflation / sub-bot / engagement bot features** — Originally explored, ruled out as ToS violation and ineffective
- **Female / configurable voice** — Single male-deep voice for v1 brand consistency
- **Multiple story tones** — v1 locked to dark/horror; epic/mystery deferred

## Context

**Project origin:** User initially proposed an auto-view bot for YouTube. After being shown that view-botting is detected and risks channel termination, the project pivoted to a legitimate AI content production tool serving the same underlying goal (grow a YouTube presence).

**User's available resources:**
- Google AI Pro subscription (used manually via web UI for brainstorming, NOT in automation)
- Google Cloud free tier (TTS: 1M chars/month Neural2/Studio voices)
- Gemini API free tier (15 RPM Flash, 25 req/day Pro 2.5 — sufficient for 1 video/day)
- No GPU on dev machine
- No paid third-party services budgeted (e.g., ElevenLabs ruled out)

**Niche context (dark sci-fi space horror):**
- High RPM ($8-25 CPM) on YouTube
- Established channel pattern: static images + Ken Burns + voiceover (e.g., "AI Sci-Fi Stories", "Hugo's Sci-Fi Adventure", "Space Sphere")
- 25-min length optimal for mid-roll ads + watch-time signal
- YouTube requires "Altered content" disclosure for AI-generated content (compliance, not blocker)

**Technical environment:**
- Windows 10 dev machine
- Python 3.11+ (to be installed/verified)
- FFmpeg required (to be installed/verified)

## Constraints

- **Tech stack**: Python 3.11+ — chosen for mature ecosystem (MoviePy, google-cloud-texttospeech, google-generativeai)
- **Budget**: $0/month for tool operations — must stay within free tiers
- **Compute**: CPU-only — no GPU acceleration; render time 15-30 min/video acceptable
- **API quotas**: Gemini API free tier limits cap output at ~1 video/day; designed accordingly
- **Compliance**: Output must be YouTube ToS compliant; AI content disclosure handled at upload time by user
- **Platform**: Windows-first dev; cross-platform is bonus, not required for v1

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Use Gemini API (not Google AI Pro web UI) | Pro web UI cannot be called from automation; Gemini API free tier sufficient for 1 video/day | — Pending |
| No video generation (no Veo/SD) | Veo limited to 3×8s/day on Pro, no GPU for SD; static images + Ken Burns is industry standard for this niche | — Pending |
| NASA primary image source | Unlimited public-domain space imagery is gold mine for niche; reduces Imagen quota burn 60-70% | — Pending |
| Single male-deep voice | Brand consistency for v1; fits dark sci-fi tone | — Pending |
| Manual upload (not auto-upload) | Simpler v1 scope; user wants review before publishing | — Pending |
| CPU-only rendering | User has no GPU; acceptable tradeoff at 1 video/day cadence | — Pending |
| Pivot from view-bot to content production | View-botting violates ToS, easily detected, harms channel; producing real content addresses underlying goal | ✓ Good |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-04-28 after initialization*
