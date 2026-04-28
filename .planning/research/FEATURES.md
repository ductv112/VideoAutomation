# Feature Research — Dark Sci-Fi Space Horror YouTube Video Production

**Domain:** AI-generated 25-min long-form narrative YouTube videos (English, faceless, dark/cosmic-horror sci-fi niche)
**Researched:** 2026-04-28
**Confidence:** MEDIUM-HIGH (industry-standard numbers verified across multiple sources; channel-specific patterns from web search are MEDIUM confidence)

> **Downstream use:** Each feature lists its **Implementation Implication** for the script-writer / TTS / render / metadata prompts and pipeline modules.

---

## Executive Summary

Successful 25-min dark sci-fi space horror videos on YouTube share a tight, repeatable formula: a 20-40s cold-open hook before any branding, ~140 wpm narrative voiceover (~3,500 words for 25 min), one image every 8-15 seconds with slow Ken Burns zoom (5-10% over the duration), 0.5-1s crossfades, dark-ambient drone bed ducked 12-18 dB under the voice, burn-in white sans-serif subtitles bottom-third, and 3-5-word high-contrast thumbnail text. The line between "viable channel" and "AI slop" is razor-thin and is dictated by **vocal cadence, image-narration coherence, and pacing variation** — not by the LLM that writes the script. This research catalogues the table-stakes minimum, the differentiators that separate ranked channels from the slop pile, and the anti-features that mathematically tank retention.

---

## Feature Landscape

### Table Stakes (Required for Minimum Viable Video)

These are non-negotiable. A video missing any of these will read as "AI slop" and fail to retain viewers past minute 2-3, regardless of script quality.

#### Script Structure

| Feature | Why Expected | Complexity | Implementation Implication |
|---|---|---|---|
| **Cold-open hook 20-40s before any branding** | First 30s decides retention; biggest single drop is in first 30s | LOW | Script-writer prompt MUST start with concrete action/sensory detail, NOT exposition. Template: `[SCENE: in-medias-res action] + [stakes implied] + [unanswered question]`. NO "Hello and welcome" ever. |
| **3-act structure adapted for 25 min** | Standard narrative beat for retention | LOW | Script prompt structures as: Act 1 setup (0-5 min, ~700w), Act 2 escalation (5-18 min, ~1800w), Act 3 climax + cliffhanger (18-25 min, ~1000w). |
| **3,400-3,800 words total script** | 140 wpm × 25 min ≈ 3,500w (±10% for pauses/SSML) | LOW | Script-writer prompt: target 3,500 words. Reject if <3,200 or >4,000. |
| **140 wpm narration target** | Industry standard for long-form documentary/narrative | LOW | TTS configuration: `speakingRate: 0.92-0.95` for Studio voice (default ~150 wpm). |
| **Pattern interrupts every 60-90 seconds** | Long talking-head segments lose viewers without interrupts | MEDIUM | Script breaks into 100-150 scenes of 10-15s each (per PROJECT.md). Each scene-break = visual + tonal interrupt. |
| **One unanswered question per minute** | Curiosity gap = retention | MEDIUM | Prompt instruction: end most scenes on micro-cliffhanger or ambiguity. |

#### Voiceover

| Feature | Why Expected | Complexity | Implementation Implication |
|---|---|---|---|
| **Male deep-narrative voice (locked)** | Brand consistency + matches dark/cosmic-horror tone | LOW | Use `en-US-Studio-Q` or `en-US-Studio-M` (deep male). Already locked in PROJECT.md Out-of-Scope. |
| **Pace ~140 wpm with rhythm variation** | <130 wpm drags; >160 causes listener fatigue past 5 min | MEDIUM | TTS `speakingRate: 0.92-0.95`. SSML `<break>` after every 3rd-5th sentence. |
| **Dramatic pauses at scene boundaries** | Allows processing time, signals beat changes | LOW | Insert `<break time="800ms"/>` between scenes, `<break time="1500ms"/>` between acts. |
| **Studio-tier voice (NOT Standard/WaveNet)** | Standard voices have detectable robotic cadence = AI slop signal | LOW | **MUST use Studio voices specifically** — Neural2 acceptable, Standard rejected. |
| **No mid-sentence robotic clipping** | Cloned voices with unnatural cadence = #1 AI-slop signal | HIGH | TTS chunking: split on sentence boundaries only, never mid-clause. Concatenate WAVs without re-encoding. |

> **CRITICAL CONSTRAINT (verified at Google Cloud docs):** Studio voices on Google Cloud TTS **do NOT support `<emphasis>`, `<prosody>`, `<mark>`, or `<lang>` SSML tags**. Only `<break>`, `<say-as>`, `<sub>`, `<p>`, `<s>` are usable. Any prompt-engineering plan that depends on `<emphasis level="strong">` will fail silently. Use sentence rewording for emphasis, and `<break>` for pacing.

#### Visual Pacing

| Feature | Why Expected | Complexity | Implementation Implication |
|---|---|---|---|
| **One image visible 8-15s on average** | YouTube long-form retention research recommends visual change every 15-25s; horror-sci-fi niche tends faster (8-12s) | MEDIUM | Scene generator targets 100-150 scenes for 25 min ≈ 10-15s each. Vary 6-18s based on scene gravity. |
| **Ken Burns slow zoom on every still** | Static images = "slop" tell. Movement = production value. | LOW | FFmpeg `zoompan`: zoom 1.00→1.08 (8% over scene duration). Linear ramp. |
| **Direction variation (alternate zoom in/out, pan L/R)** | Repeated same-direction = visual fatigue | LOW | Round-robin across 4 modes: zoom-in-center, zoom-out-center, pan-left, pan-right. |
| **0.5-1.0s crossfade between scenes** | Industry standard; >1.5s = pacing violation | LOW | FFmpeg `xfade` filter, duration 0.6-0.8s default. |
| **Hard cut on shock/reveal moments** | Crossfade everywhere = monotonous; cuts punctuate | MEDIUM | Script tags scenes with `transition: cut|fade|hard`. Renderer respects tag. |
| **1920×1080 30fps MP4 output** | YouTube standard; matches Out-of-Scope spec | LOW | Already specified RENDER-05. |

#### Audio Mix

| Feature | Why Expected | Complexity | Implementation Implication |
|---|---|---|---|
| **Dark ambient / drone BGM continuous** | Genre signal; silence under VO = amateur | LOW | One BGM track for entire video, looped if needed. Genre: dark-ambient/drone (NOT cinematic-orchestral). |
| **VO at -12 LUFS, BGM at -18 to -24 LUFS** | Industry standard for narration over music | LOW | FFmpeg `loudnorm` filter on VO; BGM gain: `-18dB` static OR sidechain ducked. |
| **Sidechain ducking 6-12 dB during speech** | Keeps voice intelligible without manual cuts | MEDIUM | FFmpeg `sidechaincompress`: threshold -25dB, ratio 4:1, attack 5ms, release 250ms. |
| **Loudness normalized for YouTube (-14 LUFS integrated)** | YouTube auto-normalizes; over-loud = weird sound | LOW | Final master pass: `loudnorm=I=-14:TP=-1.0:LRA=11`. |

#### Subtitles

| Feature | Why Expected | Complexity | Implementation Implication |
|---|---|---|---|
| **Burn-in subtitles (not just SRT)** | Faceless narration channels live or die on subtitles — autoplay/silent viewers + accessibility | LOW | RENDER-04 already specified. Both burn-in and standalone SRT in output. |
| **Sans-serif font (Roboto/Montserrat/Inter)** | Sci-fi appropriate; readable at all sizes | LOW | FFmpeg `subtitles` filter with `force_style='FontName=Montserrat,FontSize=22,Bold=1'`. |
| **White text + black semi-transparent box / outline** | Maximum contrast over varied imagery (space = black, nebula = bright) | LOW | `BorderStyle=4` (box) OR `Outline=2,Shadow=1` (outline+shadow). Outline more cinematic. |
| **Bottom-center, 10-15% margin from bottom edge** | Standard placement, avoids YouTube UI overlay zone | LOW | `Alignment=2,MarginV=80` (assuming 1080p). |
| **2 lines max, ~40 chars per line** | Readability standard | LOW | SRT generator splits on word boundary at 40 chars / 2 lines. |
| **Synced word-level OR phrase-level to VO** | Already required by TTS-01 spec | MEDIUM | Use word timings from Cloud TTS to chunk into 2-5s subtitle blocks. |

#### Metadata (Title / Description / Tags / Thumbnail)

| Feature | Why Expected | Complexity | Implementation Implication |
|---|---|---|---|
| **Title 50-65 chars** | Mobile truncates ~50-60; desktop ~60-70 | LOW | Gemini prompt: target 55 chars, hard cap 65. First 40 chars must read as standalone phrase. |
| **Title uses curiosity-gap formula** | Specific patterns proven viral in HFY/cosmic-horror niche | LOW | Prompt with 5-7 known formulas (see "Title Patterns" section below). |
| **Description: hook in first 100 chars** | Above-the-fold = pre-"Show more" | LOW | First line = video promise restated. Rest of description deferred. |
| **3-5 hashtags in description (top of fold)** | YouTube renders top 3 above title; >5 hashtags = YouTube ignores all | LOW | Gemini prompt: exactly 3 hashtags, one broad (#scifi), one niche (#cosmichorror), one specific (#deepspace). |
| **15 SEO tags** | Already in META-03 spec | LOW | See "Tag Strategy" categories below. |
| **Thumbnail 1280×720 with 3-5 word text** | Industry standard CTR driver | LOW | Already in META-04. Imagen prompt + text-overlay step. |
| **Thumbnail high-contrast color (red/yellow on dark)** | CTR data: bright on dark wins for horror/sci-fi | LOW | Text-overlay: yellow `#FFD700` or red `#FF1A1A` on dark navy/black background. |

---

### Differentiators (Separate Successful Channel from AI Slop)

Features that elevate the output from generic-AI to channel-grade. These are the make-or-break attributes.

#### Script-level Differentiators

| Feature | Value Proposition | Complexity | Implementation Implication |
|---|---|---|---|
| **In-medias-res cold open ("I was already dying when the signal came through")** | Highest-CTR opener pattern in HFY/cosmic-horror niche; bypasses "channel intro" cliché | LOW | Hard-code prompt: "Open with first-person crisis already underway. Reveal context after 30s, never before." |
| **First-person POV consistent throughout** | Establishes immersion; "we found something" / "I discovered" patterns dominate the niche | LOW | Lock script prompt to first-person ("I", "we") narration. Reject third-person drafts. |
| **Sensory specificity (sound, smell, temperature)** | LLMs default to visual-only; sensory variety = "real writer" signal | MEDIUM | Prompt: "Each scene must reference at least one non-visual sense (sound, vibration, cold, taste, smell)." |
| **Mid-roll cliffhanger ~12-15 min** | Mid-roll ad placement + retention spike before ad | MEDIUM | Script structure: insert "false climax / new twist" at ~13:00 mark. |
| **End-of-video cliffhanger w/ "Part 2" CTA** | Drives subscribes; serialized hooks proven for retention | LOW | Script prompt: final 30s leaves a major question unanswered. Closing line: "Subscribe — I'll tell you what happened next." |
| **Repeating motif / "anchor phrase"** | Brand recognizability; viewer feels "this channel has voice" | LOW | Prompt instruction: introduce a single repeated phrase (e.g., "the void was watching") at scene boundaries 3-5 times. |
| **Pacing oscillation: calm → burst → calm** | "Burst sequence" of 5-10 quick cuts every 2-3 min boosts retention vs flat pacing | MEDIUM | Scene generator tags every Nth scene cluster as `pacing: burst` with 4-6s images instead of 10-15s. |

#### Visual-level Differentiators

| Feature | Value Proposition | Complexity | Implementation Implication |
|---|---|---|---|
| **NASA imagery primary (60-70% of visuals)** | Real space photos = production-value differentiator over generic SD output; PROJECT.md already commits to this | MEDIUM | VISUAL-01 — query NASA Image API by scene keywords; require "real photo" tag. |
| **AI-generated only for scenes NASA can't cover** | Limits Imagen quota burn AND limits AI-tells (uncanny astronauts, weird hands) | MEDIUM | VISUAL-03 fallback chain: NASA → Pexels → Imagen, in that priority. |
| **Consistent visual color grading** | Random AI images look like slop; unified grade reads cinematic | MEDIUM | Post-render LUT: cool-blue + crushed blacks + slight green tint (cosmic-horror palette). FFmpeg `colorchannelmixer` or `lut3d`. |
| **Image-narration semantic match** | Mismatched visuals = #1 slop tell ("Stock visuals don't quite match the narration") | HIGH | Scene generator outputs image prompt INFERRED from scene text, not generic "space" filler. Validate match w/ keyword overlap check. |
| **Vary direction/zoom per image** | Repeated motion = visual fatigue | LOW | Renderer round-robins zoom direction (in/out/pan-L/pan-R). |
| **Subtle film grain / vignette overlay** | Adds cinematic texture, hides AI-image artifacts | LOW | FFmpeg `noise=alls=8:allf=t` + vignette filter at 5-10% strength. |

#### Audio-level Differentiators

| Feature | Value Proposition | Complexity | Implementation Implication |
|---|---|---|---|
| **Genre-specific BGM (drone, NOT cinematic-orchestral)** | Niche tonal match; orchestral = epic-fantasy, drone = cosmic-horror | LOW | Curate 5-10 dark-ambient/drone tracks. Random select per video. |
| **BGM tonal change at act boundaries** | Music shift signals beat change to listener subconsciously | MEDIUM | v1: single track. v1.x: 2-3 BGM stems triggered by act marker. Defer to differentiator phase. |
| **Subtle SFX punctuation (whoosh, bass-drop) at reveals** | Differentiator signal; raises perceived production value | MEDIUM | v1.x: Optional SFX library, triggered by scene tag `sfx: reveal`. |
| **EQ scoop on BGM 2-4 kHz to make room for VO** | Pro-mix signal (vs. amateurs who only volume-duck) | LOW | FFmpeg `equalizer` filter on BGM: -3dB at 2.5kHz, Q=1.0. |

#### Metadata Differentiators

| Feature | Value Proposition | Complexity | Implementation Implication |
|---|---|---|---|
| **Title formula library (5-7 proven patterns)** | Higher CTR than ad-hoc Gemini titles | LOW | Hard-code formulas, prompt Gemini to pick + fill: see Title Patterns section. |
| **Thumbnail face/figure focal point** | Faces (even astronauts in helmets) outperform pure scenery | MEDIUM | Imagen prompt: "single astronaut/alien/figure, centered, looking toward camera". Not a wide vista. |
| **Thumbnail consistent visual style across channel** | Brand recognizability in subscribed feed | MEDIUM | Lock palette + font + composition template (figure-left, text-right). |
| **Description timestamps 5-7 chapters (NOT auto)** | Manual chapters preserve narrative flow vs auto chapters that spoil twists | MEDIUM | Gemini META prompt: generate 5-7 chapter labels that hint without spoiling (e.g., "The Signal", "What We Found", NOT "The Twist"). |
| **Pinned-comment hook (CTA + question)** | Boosts engagement signal; standard for niche | LOW | OUT-01 metadata.json includes `pinned_comment` field for manual paste. |

---

### Anti-Features (Things That Tank Retention — DO NOT BUILD)

These are common mistakes that mathematically hurt retention or get the video flagged as AI slop. Some may seem like "obvious wins" — they aren't.

| Anti-Feature | Why It Seems Good | Why It's Actually Bad | What to Do Instead |
|---|---|---|---|
| **"Hello and welcome to the channel" intro** | Standard YouTuber pattern | Biggest single retention drop is first 30s; intros = exit cue. Cosmic-horror niche specifically rejects them. | Cold-open with action. Branding deferred to end of video or pinned comment. |
| **Generic Gemini "uplifting" tone** | LLMs default to optimistic narrative arcs | Wrong genre tone; cosmic-horror demands dread + futility | Explicit prompt anti-instructions: "No hope. No redemption. The protagonist does not win. Survive ≠ triumph." |
| **AI-generated images of human faces / hands** | Faceless channels still need protagonists | Uncanny-valley AI faces = #1 detected AI-slop signal | Use astronauts in helmets (no face), shadows, silhouettes, environmental shots. Prefer NASA real photos. |
| **Saturated rainbow / candy-color palette** | "Eye-catching" thumbnails | Specifically flagged as AI-slop visual signal in 2026 advocacy reports | Cool desaturated palette: deep navy, charcoal, blood-red accent only. |
| **Robotic flat-cadence narration (Standard TTS)** | Cheaper / faster | "Cloned voices have unnatural cadences" = explicit slop signal | Studio voice tier minimum; vary `<break>` durations; never use Standard or WaveNet. |
| **Auto-generated YouTube chapters** | Free SEO win | Auto-chapters spoil narrative twists, encourage skip-ahead, hurt retention on story content | Manual chapters in description with non-spoiler labels, OR no chapters at all (acceptable for narrative). |
| **Chapter labels that spoil the story** | Helpful for navigation | Reveal twist points before they happen | Use evocative non-spoiler labels: "Chapter 3: Static" not "Chapter 3: The Alien Reveals Itself". |
| **More than 5 hashtags in description** | "More tags = more discovery" | YouTube ignores ALL hashtags if >15; first 3 are what shows | Exactly 3 hashtags above the fold. |
| **Repetitive scripts circling back on same phrasing** | LLM tendency w/o constraint | "Scripts often circle back on themselves with repetitive phrasing" — explicit slop signal | Post-script lint pass: detect & flag repeated 4+ word n-grams within the script. Reject draft if found. |
| **Cinematic orchestral BGM (Hans Zimmer-style)** | Sounds "epic" | Wrong genre — reads as space-opera, not cosmic-horror | Dark ambient drone only. Single sustained tone preferred over melodic motif. |
| **Music louder than voice (no ducking)** | Atmospheric | Voice intelligibility is non-negotiable for narrative content | Sidechain duck 6-12 dB OR static -18 LUFS BGM under -12 LUFS VO. |
| **Background music with vocals/lyrics** | Variety | Competes with narration phonetically; instant amateur tell | Instrumental-only BGM. Filter at curation step. |
| **Bright always-visible captions (e.g., yellow)** | "Stand out" | Distracts from imagery; cosmic-horror tone wants restraint | White text + thin outline OR semi-transparent black box behind. |
| **Subtitles top-of-frame** | Accessibility innovation | Conflicts with YouTube top-bar UI; non-standard = breaks viewer expectation | Bottom-center, 10-15% margin. |
| **Random transition variety pack (wipes, slides, spins)** | Editing software defaults | "AI-slop" signal; cinematic content uses 2-3 transitions max | Crossfade (default) + hard-cut (reveal moments) + fade-to-black (act boundaries). Three total. |
| **Per-image custom AI generation for everything** | "Higher quality" | Burns Imagen quota fast; introduces inconsistent style; uncanny artifacts in 20%+ of outputs | NASA-first (60-70%), Pexels fallback, Imagen only when needed. PROJECT.md already commits to this. |
| **All scenes 10s flat duration** | Easy math | Flat pacing = retention killer; needs oscillation | Scene durations vary 6-18s. Cluster bursts and lulls. |
| **Auto-upload to YouTube** | Workflow speed | User wants review pre-publish (per PROJECT.md); also out of scope | OUT-01 produces folder for manual upload. |
| **Generic clickbait that breaks promise** | Higher initial CTR | "False emotion thumbnails increase CTR 40-60% but reduce recommendation traffic 80%+ within weeks" | Curiosity-gap titles that the video DELIVERS on. Promise must match content. |
| **Random scene-to-scene visual style** | "Variety" | Inconsistent grade = AI-slop tell | Single LUT applied at render. Forces visual cohesion across mixed sources. |

---

## Specific Implementation Reference Tables

### Script Structure Reference (25-min target)

| Beat | Time | Word Budget | Purpose | Prompt Instruction |
|---|---|---|---|---|
| Cold open / hook | 0:00-0:30 | ~70 words | Stop scroll, raise question | "First-person, in-medias-res, sensory detail. NO branding." |
| Setup / establish | 0:30-3:00 | ~350 words | Who/where/what's at stake | "Reveal protagonist, location, mission/situation. Plant seed of dread." |
| Inciting incident | 3:00-5:00 | ~280 words | Something is wrong | "First strange anomaly. Underplayed, ambiguous." |
| Rising action #1 | 5:00-10:00 | ~700 words | Escalation, isolation | "Loss of contact, equipment fails, allies disappear or change." |
| Mid-roll cliffhanger | ~12:00-13:00 | ~140 words | Retention spike before mid-roll ad | "False resolution OR new horror reveal. Cliffhanger-pause line." |
| Rising action #2 | 13:00-18:00 | ~700 words | Confrontation building | "Discovery of true nature of threat. Protagonist's understanding inverts." |
| Climax | 18:00-22:00 | ~560 words | Confrontation / revelation | "Direct encounter or final knowledge. No triumph." |
| Falling / cliffhanger end | 22:00-25:00 | ~420 words | Resolution that isn't | "Survive without victory. End on unanswered question. CTA: subscribe for Part 2." |

**Total: ~3,220 words narrated** + ~280 words of pause/break = **3,500-word script target**.

### Voiceover Pacing Reference

| Parameter | Value | Source |
|---|---|---|
| Speaking rate (long-form narration) | 130-145 wpm | Industry standard for documentary VO |
| Google TTS `speakingRate` (Studio voice) | 0.92-0.95 | Studio default ~150 wpm; multiply by 0.92 → ~138 wpm |
| Inter-sentence break | 350-500ms | `<break time="400ms"/>` typical |
| Inter-paragraph break | 700-900ms | `<break time="800ms"/>` |
| Scene-boundary break | 800-1200ms | `<break time="1000ms"/>` |
| Act-boundary break | 1500-2000ms | `<break time="1500ms"/>` |
| Pre-cliffhanger pause | 1000-1500ms | Manual placement at narrative weight |

### Visual Pacing Reference

| Parameter | Value | Source |
|---|---|---|
| Scenes per 25-min video | 100-150 | Per PROJECT.md SCRIPT-02 |
| Image avg duration | 10-15s | Math: 25min ÷ 125 scenes = 12s avg |
| Image min duration | 6s | Burst sequences; don't go below — too jarring |
| Image max duration | 18s | Beyond this, viewer attention drops |
| Ken Burns zoom range | 1.00 → 1.06-1.10 | Slow zoom; never >1.15 (jarring) |
| Ken Burns pan range | ±5% of frame width | Subtle; avoid full-frame pan |
| Crossfade duration | 0.6-0.8s | Standard; never >1.5s (slop) |
| Hard cut frequency | ~10-15% of transitions | Reserve for reveals, climaxes |
| Fade-to-black duration | 1.0-1.5s | Act boundaries only; 2-4 per video |
| Source mix target | NASA 60% / Pexels 20% / Imagen 20% | Per PROJECT.md visual sourcing |

### Audio Mix Reference

| Track | Target Loudness | Notes |
|---|---|---|
| Voiceover | -12 LUFS integrated, peaks -3 dBFS | Compressed lightly (3:1, -18dB threshold) |
| BGM static | -18 to -20 LUFS integrated | Under VO baseline |
| BGM ducked (during VO) | -24 to -28 LUFS effective | Sidechain compressed |
| Final master | -14 LUFS integrated | YouTube auto-normalizes to this |
| True peak | -1.0 dBTP | Avoid clipping after YouTube re-encode |
| Sidechain compressor | Threshold -25dB, ratio 4:1, attack 5ms, release 250ms | Standard radio-style ducking |
| BGM EQ scoop | -3dB at 2.5kHz, Q=1.0 | Carve room for vocal range |

### Subtitle Reference

| Parameter | Value | Notes |
|---|---|---|
| Font | Montserrat / Roboto / Inter, weight 600-700 | Sci-fi appropriate sans-serif |
| Font size | 22-26pt at 1080p | ~1.4% of frame height |
| Color | White `#FFFFFF` | Maximum contrast over varied imagery |
| Outline | 2px black with 1px shadow | OR `BorderStyle=4` (semi-transparent box) |
| Position | Bottom-center, MarginV=80 (1080p) | ~10% margin from bottom |
| Max chars per line | 40 | Standard readability |
| Max lines | 2 | Standard readability |
| Min display duration | 1.0s | Even short phrases |
| Max display duration | 5.0s | Split if longer |

### Title Formula Library (Proven Patterns for Niche)

For Gemini META-01 prompt — pick one formula per video:

| Formula | Example | Why It Works |
|---|---|---|
| **"I [survived/witnessed/found] [something on/in] [location]"** | "I Was the Last Human on Europa When the Signal Came" | First-person + survival hook + specific location |
| **"We Found Something on [planet/place] That [shouldn't/can't/wasn't]"** | "We Found Something on Pluto That Wasn't Supposed to Be There" | Curiosity gap + bold claim + plausibility |
| **"The [adjective] Truth About [phenomenon] [verb]"** | "The Terrifying Truth About What's Beyond Neptune's Orbit" | Authority + curiosity gap |
| **"NASA [verb] [discovery] and [reaction]"** | "NASA Detected a Signal From Mars and Immediately Classified It" | Authority anchor + dramatic reaction |
| **"What [authority] [verb] in [place] Will Keep You Awake"** | "What Astronauts Heard on the Dark Side of the Moon Will Keep You Awake" | Authority + sensory + emotional payoff |
| **"[Number] [adjective] [things] That [happened/exist] in [place]"** | "5 Terrifying Things That Happened to the Voyager Probe in Deep Space" | Listicle + adjective + specific anchor |
| **"They Said [X]. They Lied. [Reveal]"** | "They Said the ISS Was Empty. It Wasn't." | Contradiction + bold claim |

**Constraints:**
- 50-65 chars target (max 70)
- First 40 chars must read as standalone phrase (mobile truncation)
- ALL CAPS words allowed: 0-1 only (more = clickbait penalty)
- No emoji in title (genre-inappropriate)
- Personal pronoun ("I", "We", "You") in 70% of titles per data

### Description Structure Template

```
[Hook line — restates video promise, 80-100 chars]

[2-3 sentence summary — keyword-rich, sets tone]

00:00 [Chapter 1: evocative non-spoiler label]
0X:XX [Chapter 2]
...
0X:XX [Chapter 5-7]

#scifi #cosmichorror #spacehorror

---
[Channel disclaimer / AI disclosure / link to next video / etc.]
```

**Rules:**
- First 100 chars = above-the-fold hook
- 5-7 manual chapters (NEVER auto-generated)
- Chapter labels are evocative, NOT descriptive ("The Static" not "The Alien Appears")
- Exactly 3 hashtags (more = ignored)
- Total length: 800-1500 chars (not too sparse, not novel-length)

### Tag Strategy (15 Tags) — Categories

Per META-03, exactly 15 SEO tags. Categories:

| Category | Count | Examples |
|---|---|---|
| **Niche broad** | 3 | `sci-fi story`, `cosmic horror`, `space horror` |
| **Niche specific** | 3 | `dark sci-fi`, `space exploration horror`, `deep space mystery` |
| **Format** | 2 | `narrated story`, `sci fi audiobook` |
| **Topic anchor (per-video)** | 3 | `mars`, `black hole`, `voyager probe` (varies per video) |
| **Audience interest** | 2 | `lovecraft inspired`, `eerie space sounds` |
| **Long-tail competitor** | 2 | `[similar channel name] style`, `hugo sci fi adventure` |

**Total: 15 tags** within YouTube's 500-char limit. Most-relevant first (per YouTube tag-weighting).

### Thumbnail Pattern (1280×720)

| Element | Specification |
|---|---|
| Composition | Rule of thirds — focal figure left-third, text right-third OR centered focal w/ text top |
| Focal element | Single astronaut helmet / alien silhouette / cosmic anomaly. NO crowds, NO landscapes-only. |
| Text | 3-5 words max, weight 700+, sans-serif, ~25-30% of frame |
| Text color | High-saturation (yellow `#FFD700`, red `#FF1A1A`, cyan `#00E5FF`) |
| Background | Dark — deep navy, black, or saturated purple/red gradient |
| Outline on text | Black 4-8px stroke for readability over imagery |
| Face/eyes | If figure has visible face/eye, position in left third, eye-line toward text |
| Avoid | Pure-white backgrounds, low-contrast text, more than 5 words, multiple focal points |

---

## Feature Dependencies

```
Script Generation (SCRIPT-01)
    └──requires──> Gemini API access + dark/horror tone prompt
    └──enables──> Scene Breakdown (SCRIPT-02)
                     └──enables──> TTS Synthesis (TTS-01)
                     │                   └──enables──> Subtitle Generation (RENDER-04)
                     │                   └──enables──> Audio Mix (RENDER-03)
                     └──enables──> Visual Sourcing (VISUAL-01/02/03)
                                       └──enables──> Render Assembly (RENDER-01/02)

Render Assembly (RENDER-01)
    └──requires──> Visual Sourcing complete
    └──requires──> TTS Synthesis complete
    └──requires──> BGM curation (out-of-spec, manual library)
    └──enables──> Final Output (OUT-01)

Metadata Generation (META-01/02/03/04)
    └──requires──> Script complete (for thumbnail prompt + tag extraction)
    └──independent of──> Render pipeline (parallel-able)
```

### Dependency Notes

- **Subtitle generation requires word-level timing from TTS:** Cloud TTS Studio voice supports `enableTimePointing` for `SSML_MARK` only — Studio voices do NOT support `<mark>` tags. **VERIFY:** If word-level timing isn't returnable for Studio voices, fallback is forced alignment via WhisperX or aeneas. (LOW confidence — needs implementation-time verification.)
- **Image-narration semantic match requires scene-aware prompting:** Naive "space scene" prompts to Imagen produce slop. Scene generator must extract concrete nouns from scene text and feed those to image source query/prompt.
- **Sidechain ducking conflicts with static BGM gain:** Pick one technique. Sidechain is more polished but more complex.
- **Manual chapters conflict with narrative spoilers:** Generation prompt must explicitly avoid spoiler-revealing chapter names.

---

## MVP Definition

### Launch With (v1) — Minimum Viable Video

The strict subset that produces a publishable video for the niche. Per PROJECT.md, all of this is in-scope.

- [x] **Cold-open hook + 3-act structure script** (SCRIPT-01) — without this, retention dies
- [x] **3,500-word script @ 100-150 scenes** (SCRIPT-02)
- [x] **Studio-voice TTS @ 140 wpm** (TTS-01) — Standard voice = instant slop
- [x] **NASA-primary visual sourcing w/ Pexels+Imagen fallback** (VISUAL-01/02/03)
- [x] **Ken Burns zoom on every still** (RENDER-01) — static = slop
- [x] **0.5-1s crossfade transitions** (RENDER-02)
- [x] **BGM with VO ducking** (RENDER-03) — flat mix = amateur
- [x] **Burn-in subtitles** (RENDER-04) — non-negotiable for niche
- [x] **1080p30 MP4** (RENDER-05)
- [x] **Title from formula library** (META-01)
- [x] **Description w/ manual chapters + 3 hashtags** (META-02)
- [x] **15 SEO tags** (META-03)
- [x] **Thumbnail w/ figure + 3-5 word text overlay** (META-04)

### Add After Validation (v1.1-v1.5)

Trigger: first 5-10 videos published, retention data analyzed.

- [ ] **Pacing-burst scene clusters** (every 2-3 min, 5-10 quick cuts) — trigger: avg view duration <40%
- [ ] **Multi-track BGM stems with act-boundary swaps** — trigger: viewer feedback says "monotonous"
- [ ] **SFX library punctuation (whoosh, bass-drop)** — trigger: production-value parity gap with competitors
- [ ] **Color-grading LUT pipeline** — trigger: visual cohesion complaints
- [ ] **Repeated motif/anchor-phrase enforcement** — trigger: brand recognition push
- [ ] **Sensory-specificity lint pass on script** — trigger: scripts feeling generic
- [ ] **Pinned-comment generator** — trigger: engagement signal optimization
- [ ] **Mid-roll cliffhanger explicit placement at 12-13 min** — trigger: mid-roll ad enabled

### Future Consideration (v2+)

Defer until product-market fit (i.e., channel monetized).

- [ ] **YouTube Data API auto-upload** (already in PROJECT.md Out-of-Scope for v1)
- [ ] **Bulk queue / batch processing** (Out-of-Scope v1)
- [ ] **Veo 3 integration for cinematic establishing shots** — only if Google AI Pro quota expands
- [ ] **Multi-niche generalization** (Out-of-Scope v1)
- [ ] **Multiple voice options** (Out-of-Scope v1)
- [ ] **Vietnamese / multilingual** (Out-of-Scope v1)
- [ ] **Web UI / dashboard** (Out-of-Scope v1)
- [ ] **Channel-trailer / shorts generation** (Out-of-Scope v1)
- [ ] **A/B title generation w/ analytics feedback** — needs Data API
- [ ] **Per-act BGM stem orchestration** — depth differentiator

---

## Feature Prioritization Matrix

| Feature | User Value | Implementation Cost | Priority | Notes |
|---|---|---|---|---|
| Cold-open hook script structure | HIGH | LOW | **P1** | Single biggest retention factor |
| Studio-voice TTS (not Standard) | HIGH | LOW | **P1** | Tier choice; one-line config |
| NASA-primary visuals | HIGH | MEDIUM | **P1** | Differentiator + free + brand-fit |
| Ken Burns zoom | HIGH | LOW | **P1** | Static = slop; well-known FFmpeg pattern |
| Burn-in subtitles | HIGH | LOW | **P1** | Niche table-stakes |
| BGM ducking | HIGH | LOW | **P1** | FFmpeg sidechain or static gain |
| Title formula library | HIGH | LOW | **P1** | CTR driver; just a prompt template |
| Thumbnail composition pattern | HIGH | MEDIUM | **P1** | Imagen prompt + text overlay |
| Image-narration semantic match | HIGH | HIGH | **P1** | Hardest problem; scene-prompt extraction |
| 3-act script structure | HIGH | LOW | **P1** | Prompt template |
| Manual chapters in description | MEDIUM | LOW | **P1** | Gemini META prompt step |
| 15 SEO tag categories | MEDIUM | LOW | **P1** | Gemini META prompt template |
| Color-grading LUT | MEDIUM | MEDIUM | P2 | Polish; v1.x |
| Pacing-burst clusters | MEDIUM | MEDIUM | P2 | Retention optimization; v1.x |
| Multi-stem BGM act-swap | MEDIUM | HIGH | P2 | Production value; v1.x |
| SFX library | LOW | MEDIUM | P3 | Optional polish; v1.x or v2 |
| Anchor-phrase / motif | MEDIUM | LOW | P2 | Brand-build; v1.x |
| Pinned-comment generator | LOW | LOW | P2 | Engagement signal; v1.x |
| Veo 3 establishing shots | LOW | HIGH | P3 | Quota-blocked; v2+ |
| Auto-upload | LOW | MEDIUM | P3 | Out-of-Scope v1 |

---

## Competitor / Reference Channel Pattern Analysis

| Element | "Hugo's Sci-Fi Adventure"-style channels | "AI Sci-Fi Stories"-style channels | "Space Sphere"-style cosmic-horror | Our Approach (v1) |
|---|---|---|---|---|
| Length | 20-40 min | 15-30 min | 10-25 min | 25 min target |
| Voice | Single deep male, narrative | Variable AI voices (often slop) | Single deep male, ominous | Single deep male Studio voice |
| Visuals | AI-generated heavy, varying quality | Mixed AI + stock | NASA + space photography heavy | NASA primary + AI fallback |
| Pacing | 8-12s per image | 5-10s (faster, slop-leaning) | 12-18s (slower, atmospheric) | 10-15s avg w/ variation |
| BGM | Cinematic-orchestral (often) | Dark ambient | Drone / dark ambient | Drone / dark ambient |
| Hook | In-medias-res first-person | Mixed (often "welcome" intros = weak) | Cold descriptive narration | In-medias-res first-person |
| Title pattern | "I Was/We Found" / HFY style | Generic clickbait | "What [authority] Found" / curiosity | Formula library (mix) |
| Thumbnail | Single figure + bold text | Inconsistent / slop-tier | Cosmic vista + minimal text | Single figure + 3-5 word text |
| Subtitles | Often burned-in, white sans | Inconsistent | Clean burn-in or none | Burn-in white Montserrat |
| Cliffhanger | Yes — "Part 2" common | Sometimes | Less common | Yes — "Part 2" CTA |

> **NOTE on confidence:** Direct verification of specific channel patterns (e.g., "Hugo's Sci-Fi Adventure") via web search returned literary Hugo Award results, not the YouTube channel — could not confirm exact name. Recommend manual review of 5-10 reference channels by the project owner during prompt-engineering phase to validate these patterns. **Confidence on per-channel specifics: LOW. Confidence on aggregate niche patterns: MEDIUM-HIGH (multiple sources triangulated).**

---

## Quality Gate Verification

- [x] Categories clear (table stakes / differentiators / anti-features)
- [x] Concrete numbers given throughout (durations in s, dB levels, image counts, char limits, wpm)
- [x] Reference channel patterns cited (with confidence flag where direct verification failed)
- [x] Implementation implications noted for every table-stakes and differentiator feature

---

## Sources

### High Confidence (Industry-Standard Numbers)

- [Voice Over Script Calculator — Voice Crafters](https://www.voicecrafters.com/voice-over-script-calculator-words-to-time/) — 140 wpm long-form narration standard
- [Long Form Narration Techniques — Steve Gouws](https://www.stevegouwsvo.com/blog/long-form-narration-techniques) — pacing variation, listening fatigue >160 wpm
- [Words Per Minute Speaking — flowshorts](https://flowshorts.app/blog/words-per-minute-speaking) — narration WPM benchmarks
- [Top Tips for Balancing Voiceovers and Background Music — protunesone](https://protunesone.com/blog/top-tips-for-balancing-voiceovers-with-background-music-in-videos/) — VO/BGM dB level standards
- [How to Mix Voiceovers and Background Music — Record Mix Master](https://recordmixandmaster.com/2024-05-how-to-mix-voiceovers-and-background-music) — -12 LUFS VO / -18 LUFS BGM specifics
- [Video Transitions Ultimate Guide — Descript](https://www.descript.com/blog/article/video-transitions) — 0.5-1s crossfade standard
- [Crossfade FFmpeg xfade filter — OTTVerse](https://ottverse.com/crossfade-between-videos-ffmpeg-xfade-filter/) — implementation reference
- [Ken Burns Effect Best Practices — Backstage](https://www.backstage.com/magazine/article/ken-burns-effect-12862/) — slow controlled motion, vary direction
- [Ken Burns Effect Complete Guide — Cloudinary](https://cloudinary.com/guides/image-effects/ken-burns-effect-complete-guide-and-how-to-apply-it) — keyframe technique
- [SSML Cloud Text-to-Speech — Google Cloud Docs](https://docs.cloud.google.com/text-to-speech/docs/ssml) — supported tags
- [How to Use SSML Tags — OneUptime](https://oneuptime.com/blog/post/2026-02-17-how-to-use-ssml-tags-to-control-pronunciation-and-pauses-in-cloud-text-to-speech/view) — Studio voice SSML limitations (NO emphasis/prosody/mark/lang)
- [7 Best Fonts for Subtitles — Rev](https://www.rev.com/blog/7-best-fonts-for-subtitles-and-captions-in-videos) — Roboto/Montserrat/sans-serif standard
- [Subtitle Fonts Comprehensive List — Simplified](https://simplified.com/blog/video/subtitle-fonts) — sci-fi font recommendations
- [YouTube Title Length Guide — humbleandbrag](https://humbleandbrag.com/blog/youtube-title-best-practices) — 40-50 char optimal
- [YouTube Title Length & Truncation Guide — advancedcharactercounter](https://advancedcharactercounter.com/youtube-description-character-limit-and-title-length-guide-2026/) — mobile vs desktop truncation points
- [YouTube Description Best Practices — vidiq](https://vidiq.com/blog/post/youtube-video-descriptions/) — 3-5 hashtag, first 100 char hook
- [YouTube Chapter SEO — ALM Corp](https://almcorp.com/blog/youtube-chapter-seo/) — narrative content & chapter caveats
- [YouTube Thumbnail Design 2026 — unkoa](https://www.unkoa.com/youtube-thumbnail-design-tips/) — 3-5 word text rule, contrast principles
- [YouTube Thumbnail CTR Benchmarks — thumbmagic](https://www.thumbmagic.co/blog/youtube-thumbnail-ctr-benchmarks) — 4-10% CTR ranges, design principles

### Medium Confidence (Niche/Pattern Analysis from Web Search)

- [Hooking a YouTube Audience with Serial Content — Creator Handbook](https://www.creatorhandbook.net/hooking-a-youtube-audience-with-serial-content/) — cliffhanger + Part 2 mechanics
- [Advanced Retention Editing — AIR Media-Tech](https://air.io/en/youtube-hacks/advanced-retention-editing-cutting-patterns-that-keep-viewers-past-minute-8) — burst sequences, pattern interrupts every 2-3 min
- [What Makes a YouTube Hook — PrePublish](https://prepublish.ai/blog/what-is-a-youtube-hook) — cold-open hook types and 30s structure
- [Hook Viewers Fast — 1of10](https://1of10.com/blog/how-to-hook-viewers-in-the-first-30-seconds-of-a-youtube-video/) — first-30s retention dynamics
- [Build Horror Stories Faceless YouTube Channel — Hustle Circuit](https://medium.com/@hustle-circuit/how-to-build-horror-stories-faceless-youtube-channel-fba927a32ee7) — faceless horror channel formula
- [How to Start Faceless YouTube Channel with AI 2026 — GhostShorts](https://ghostshorts.com/blog/how-to-start-a-faceless-youtube-channel-with-ai-2026) — AIDA hook, content cut 20%
- [Mastering Video Length & Pacing — soundimages](https://soundimages.net.au/blog/mastering-video-length-and-pacing/) — visual change every 15-25s, scene change 30-60s
- [Long-Form Video Storytelling Guide — longstories](https://longstories.ai/blog/long-form-video-storytelling-guide) — narrative retention principles
- [Has AI Slop Taken Over YouTube — Unite.AI](https://www.unite.ai/has-ai-slop-taken-over-youtube/) — AI slop detection signals
- [Stop Clicking on Junk: AI Slop Identification — Yahoo Tech](https://tech.yahoo.com/ai/articles/ai-slop-everything-know-terrible-223300875.html) — uncanny voice cadence, mismatched visuals = slop tells
- [What Is AI Slop — Artlist](https://artlist.io/blog/what-is-ai-slop-and-why-it-matters-for-video-creators/) — 2026 slop definition

### Lower Confidence (Niche-Specific, Single Source or Inferred)

- HFY-style title formula examples — inferred from observed YouTube titles surfaced in search results (multiple "I Was/We Found" channels visible in [HFY YouTube search](https://www.youtube.com/results?search_query=HFY+sci-fi+story))
- Specific reference channel format details for "Hugo's Sci-Fi Adventure" / "AI Sci-Fi Stories" / "Space Sphere" — **direct channel URLs and exact statistics not verified**; recommend manual review during prompt-engineering phase
- Color palette / LUT recommendations — derived from cosmic-horror genre conventions, not channel-specific data

---

*Feature research for: dark sci-fi space horror long-form YouTube AI video production*
*Researched: 2026-04-28*
*Researcher: GSD Project Researcher*
