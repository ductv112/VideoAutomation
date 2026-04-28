# Pitfalls Research

**Domain:** AI-generated long-form YouTube video production (faceless dark sci-fi space horror, 25-min English)
**Researched:** 2026-04-28
**Confidence:** HIGH (technical), HIGH (policy — verified against current 2026 YouTube enforcement reporting)

> Scope: pitfalls specific to building a Python pipeline that turns a topic seed into a publishable 25-min YouTube video using Gemini, Google Cloud TTS, NASA/Pexels/Imagen visuals, and MoviePy/FFmpeg rendering. Generic Python advice is excluded.

---

## Critical Pitfalls

These cause channel termination, total render loss, or unusable output.

### Pitfall 1: Inauthentic-content / "AI slop" demonetization wave (2026)

**What goes wrong:**
YouTube's January 2026 enforcement wave terminated thousands of faceless AI channels, wiping ~4.7B views and demonetizing channels with 35M combined subs. The renamed "Inauthentic Content" policy (July 2025) explicitly targets channels whose uploads look "mass-produced, templated, or machine-made without real human effort" — exactly the static-image + Ken Burns + TTS narration formula this project produces.

**Why it happens:**
Detection is **channel-level**, not video-level. The algorithm flags uniform structure (same length, same intro, same voice, same visuals, same upload cadence) as "the rhythm of a bot." Projects often produce 10-50 near-identical videos, get temporarily monetized, then lose YPP retroactively in a sweep.

**How to avoid:**
- **Add measurable human signal per video:** custom hand-picked thumbnail (not formula-generated), human-rewritten intro hook (don't auto-generate), unique title format variation, manual description tweaks.
- **Vary structure:** alternate scene counts (100-150), pacing, BGM track, opening style (cold open vs. teaser vs. question).
- **Cap upload frequency:** 1 video / 1-3 days max. Same-day batch uploads = automation tell.
- **Blend visual sources:** mix NASA + Pexels + Imagen so no single video is "100% AI imagery" (channels with all-AI imagery saw 25-35% lower watch time, an algorithmic signal).
- **Tool design implication:** the CLI should support **assisting** the human, not fully automating. Surface review checkpoints between script → narration → render.

**Warning signs:**
- All your videos have identical opening 5 seconds.
- Channel analytics show watch-time below 40% — algorithm is already tagging the pattern.
- Multiple videos uploaded within an hour of each other.

**Phase to address:**
**Phase 0 / scoping** — bake "human-in-the-loop checkpoints" into the architecture from day one (not a v2 retrofit). Phase 5 (metadata + thumbnail) must support manual override, not pure automation.

---

### Pitfall 2: Missing "Altered content" disclosure → YPP suspension

**What goes wrong:**
YouTube's Altered Content disclosure (effective May 21, 2025) requires Yes-disclosure for content that "could be mistaken for reality" — synthetic scenes depicting real events, real-looking environments, AI voice clones. Repeated non-disclosure = YPP suspension or content removal.

**Why it happens:**
Sci-fi horror sits in a gray zone. Pure fictional sci-fi (clearly impossible scenarios) doesn't require disclosure, but realistic-looking "documentary-style" space scenes with AI voiceover narrating fictional events as if real **do** require disclosure. Auto-generated scripts often unintentionally drift into "realistic depiction" territory ("In 2031, NASA astronauts encountered…").

**How to avoid:**
- **Default to Yes-disclosure** when using AI-generated voice + realistic-looking AI imagery. The cost of disclosing is near-zero (small label in description); the cost of not disclosing is YPP loss.
- **Generated metadata.json should include a `requires_altered_content_disclosure: true` field** so the user remembers at upload time.
- Keep narration **unambiguously fictional** — frame as "story," "scenario," "imagine if" — to reduce the "realistic depiction" risk.
- Do NOT use AI voice clones of identifiable real people (deepfake disclosure tier — strictest).

**Warning signs:**
- Script mentions real organizations (NASA, SpaceX) in fictional events without "imagine," "fictional," "in this story" framing.
- Imagen-generated scenes look photorealistic of "real" places.

**Phase to address:**
**Phase 1 (Script)** — script generator prompt instructs Gemini to use clearly-fictional framing. **Phase 5 (Metadata)** — emit disclosure flag into metadata.json + upload checklist.

Sources: [YouTube Help — Disclosing altered content](https://support.google.com/youtube/answer/14328491), [YouTube Blog — Disclosing AI content](https://blog.youtube/news-and-events/disclosing-ai-generated-content/)

---

### Pitfall 3: Audio-video sync drift over 25 minutes

**What goes wrong:**
Even 1ms/sec drift compounds to 1.5 seconds over 25 minutes — visibly broken lipsync (or in this project, scene-image vs. narration drift). Drift causes: (a) FFmpeg's variable frame rate (VFR) defaulting on long renders, (b) audio sample-rate mismatch (44100 Hz vs 48000 Hz), (c) MoviePy concatenation re-clocking errors when clips have inconsistent fps.

**Why it happens:**
- TTS output from Google Cloud is typically 24000 Hz mono LINEAR16 / 22050 Hz MP3. BGM from Pixabay/YouTube Audio Library is often 44100 or 48000 Hz stereo. Mixing without explicit resampling = drift.
- MoviePy's `concatenate_videoclips` doesn't enforce a uniform timebase across heterogeneous clips.
- FFmpeg without explicit `-r 30 -fps_mode cfr` produces VFR output that desyncs in players.

**How to avoid:**
- **Single sample-rate decision early:** force everything to 48000 Hz stereo at the audio-mix step (`ffmpeg -ar 48000 -ac 2`).
- **Force CFR (constant frame rate):** always pass `-r 30 -fps_mode cfr -vsync cfr` to FFmpeg final encode.
- **Use FFmpeg directly for the concat-and-mix step**, not MoviePy. MoviePy is fine for scene assembly; export each scene as an intermediate file, then `ffmpeg -f concat -safe 0 -i list.txt -c copy` for the final stitch.
- **Validate with ffprobe at end of render:** assert `r_frame_rate == 30/1` and `audio sample_rate == 48000` before declaring success.

**Warning signs:**
- ffprobe reports `avg_frame_rate` differs from `r_frame_rate`.
- Audio track ends N milliseconds before/after video track.
- VLC scrubbing shows drift accumulating.

**Phase to address:**
**Phase 2 (Audio)** — set canonical sample rate. **Phase 4 (Render)** — enforce CFR + post-render ffprobe validation gate.

Sources: [FFmpeg sync drift issue (alien.slackbook.org)](https://alien.slackbook.org/blog/fixing-audio-sync-with-ffmpeg/), [FFmpeg sample-rate mismatch (Quora)](https://www.quora.com/My-video-is-48000-Hz-and-I-have-a-separate-audio-track-at-44100-Hz-that-slowly-moves-out-of-sync-with-the-video-Anyone-have-a-solution)

---

### Pitfall 4: MoviePy memory blow-up on 100-150 clip render

**What goes wrong:**
Loading 100-150 ImageClips + applying Ken Burns transforms + concatenating in a single Python process leaks memory. Reported in MoviePy issues #96, #1189, #1284, #1292, #1535 — `VideoFileClip` has a reference cycle the GC ignores, `close()` doesn't release backing FFmpeg readers, and concatenating ~50+ clips OOMs on 8-16 GB machines. Render crashes at minute 18 of 25 → total loss.

**Why it happens:**
MoviePy lazily loads frames but holds reader handles open. `concatenate_videoclips` materializes intermediate frame buffers. Ken Burns zoom requires upsampled frames per timestep — multiplies memory per clip. CPython's GC can't break reference cycles in C-extension-backed objects (ImageReader → np.array → ImageClip).

**How to avoid:**
- **Render in batches of 10-20 scenes**, write each batch as an intermediate `.mp4` to disk, close all clips, run `gc.collect()`, then concat the intermediate files via FFmpeg concat demuxer (no re-encode needed if codec/fps match).
- **Explicitly call `clip.close()`** on every ImageClip / AudioClip after use.
- **Use `del clip; gc.collect()`** between batches.
- **Prefer FFmpeg zoompan filter** for Ken Burns over MoviePy's resize-per-frame — FFmpeg handles it streaming, no per-frame Python overhead.
- **Set ulimit / memory budget** in the render module — fail fast if RSS > 4GB instead of grinding to OOM crash.

**Warning signs:**
- Process RSS climbs monotonically scene-by-scene (not flat).
- Render time per scene grows (cache thrashing → swap).
- `BrokenPipeError` from FFmpeg subprocess (MoviePy issue #1892 — OOM kill of FFmpeg child).

**Phase to address:**
**Phase 4 (Render)** — design as batched/chunked render from v1, not "concat all scenes in one MoviePy call." Treat single-pass render as the **anti-pattern**, not the default.

Sources: [MoviePy #1189 memory management](https://github.com/Zulko/moviepy/issues/1189), [MoviePy #1535 large RAM usage](https://github.com/Zulko/moviepy/issues/1535), [MoviePy #1901 mitigating memory limits](https://github.com/Zulko/moviepy/issues/1901)

---

### Pitfall 5: No render checkpointing → 25-min loss on crash

**What goes wrong:**
Single-pass render at minute 22 hits OOM, FFmpeg subprocess crash, Windows sleep, or Gemini API failure during late-pipeline metadata gen. Without checkpoints, restart re-runs the entire pipeline: re-bills Gemini quota, re-bills TTS chars, re-bills Imagen quota, re-renders 22 minutes. FFmpeg natively cannot resume mid-encode (per ffmpeg-user mailing list).

**Why it happens:**
Greenfield projects skip checkpointing as "premature." Pipeline stages are tightly coupled in one script. No "resume from stage X" semantics.

**How to avoid:**
- **Stage-based artifact persistence:** every pipeline stage (script → scenes → narration → images → audio mix → video render → metadata) writes its output to `output/<slug>/stages/<n>_<name>.{json,wav,png,mp4}`.
- **Idempotent stages:** if `stages/3_narration.wav` exists and is non-empty, skip the TTS call. Each stage checks its output before running.
- **Render in chunks** (see Pitfall 4) — each 1-2 min chunk is its own checkpoint. Crash at minute 22 only loses the current chunk, not all 22.
- **Hash-based cache invalidation:** stage skips only if input hash matches stored hash; otherwise re-runs.
- CLI flag `--resume` / `--from-stage <n>` for explicit resume.

**Warning signs:**
- A single error mid-pipeline forces full re-run.
- API quota burnt on retries of stages that already succeeded.

**Phase to address:**
**Phase 0 (Scaffolding)** — build the stage-runner abstraction first. Every subsequent phase (1-5) plugs in as a stage. This is foundational, not nice-to-have.

Sources: [FFmpeg-user — resuming after interrupt (no native support)](https://lists.ffmpeg.org/pipermail/ffmpeg-user/2017-June/036335.html)

---

### Pitfall 6: Imagen / Gemini free-tier quota exhaustion mid-pipeline

**What goes wrong:**
Per Dec 7, 2025 Google quota cuts, **Imagen free tier = 2 images/minute** (IPM), and Gemini 2.5 Flash daily cap dropped from ~250 to ~20 RPD. A 25-min video with 100-150 scenes fanned out to Imagen exhausts daily quota in minutes; Gemini 2.5 Pro free is 25 req/day. Pipeline fails at scene 30, leaving partial state with zero output.

**Why it happens:**
Naive design: "for scene in scenes: imagen.generate(scene.prompt)". No batching, no rate limiting, no quota tracking, no fallback chain. Hitting 429 mid-loop kills the whole pipeline.

**How to avoid:**
- **Quota budget per video, declared up-front:** e.g., "this video uses ≤10 Imagen calls; rest must come from NASA/Pexels." Fail at planning stage if budget violated.
- **Source priority chain:** NASA (free, unlimited) → Pexels (free, generous) → Imagen (only for scenes neither stock source matched). Per PROJECT.md decision, NASA-first reduces Imagen burn 60-70%.
- **Rate-limited client wrapper** with token-bucket: enforce 2 IPM and 15 RPM in the client itself, not the server. Use exponential backoff with jitter on 429 (base 1s, max 60s, max 5 retries) per [Google Cloud guidance](https://cloud.google.com/blog/products/ai-machine-learning/learn-how-to-handle-429-resource-exhaustion-errors-in-your-llms).
- **Retry only on 429/500/503/504** — fail fast on 400/401/403/404 (not transient).
- **Persistent quota log** (`output/.quota.jsonl`): track daily Gemini + Imagen + TTS char usage, refuse pipeline start if today's budget already > 80%.

**Warning signs:**
- 429 error in pipeline logs without backoff retry.
- Daily quota exceeded by 9am because yesterday's render didn't track correctly.
- Same prompt re-billed because no caching.

**Phase to address:**
**Phase 1+ (any API stage)** — every API client must wrap with rate-limit + backoff + quota-tracking from first commit. **Phase 3 (Visuals)** — explicit source-priority chain with budget cap.

Sources: [Gemini API rate limits 2026](https://ai.google.dev/gemini-api/docs/rate-limits), [Google Cloud — 429 handling](https://cloud.google.com/blog/products/ai-machine-learning/learn-how-to-handle-429-resource-exhaustion-errors-in-your-llms), [Imagen free-tier 2 IPM after Dec 2025 cuts](https://www.aifreeapi.com/en/posts/google-ai-studio-image-generation-limits)

---

### Pitfall 7: Horror-themed demonetization (advertiser-friendly violation)

**What goes wrong:**
2026 YouTube ad guidelines explicitly flag "scary characters and frightening imagery" and "depictions of blood, injuries, or bodily harm" for limited/no ads. Dark sci-fi horror that leans gore (cosmic-horror "your skin melts," astronaut-body-horror) gets yellow-icon'd. Channels can be entirely demonetized despite "safe for adults."

**Why it happens:**
Auto-generated scripts pulled from horror prompts often escalate intensity ("the creature tore him apart," graphic body-horror descriptions). TTS narrates them; algorithmic ad-suitability check picks up trigger phrases.

**How to avoid:**
- **Demonetization-aware script prompt:** Gemini system prompt explicitly forbids graphic gore vocabulary (no "torn apart," "blood," "screamed in agony," child-in-distress imagery). Substitute with implication ("the signal cut out," "all that remained was silence").
- **Content scan stage:** automated check of script against [demonetized-words list](https://medium.com/no-time/the-youtube-demonetization-words-you-must-avoid-in-2026-41193b743aee) before TTS billing. Fail script regen if hit.
- **Prefer cosmic dread over visceral horror** — fits Lovecraftian niche AND is ad-safe. "Existential threat in the dark" > "graphic violence."
- 2026 update: flag content where subjects "appear to be young, in distress" — avoid child-narrator voices, child characters in distress.

**Warning signs:**
- YouTube Studio yellow-$ icon on uploaded videos.
- Audit-Socials checker flags before upload (run pre-upload).

**Phase to address:**
**Phase 1 (Script)** — Gemini system prompt + post-gen content scan. Fail-closed if violations.

Sources: [YouTube Advertiser-Friendly Guidelines 2026](https://www.auditsocials.com/platforms/youtube-advertiser-friendly-guidelines), [YouTube Help — Advertiser-friendly content](https://support.google.com/youtube/answer/6162278)

---

## Moderate Pitfalls

### Pitfall 8: TTS-reported word timing drift vs. actual audio

**What goes wrong:**
Google Cloud TTS `<mark>` SSML returns timepoints, but **timepoints are SSML-input-text-relative, not actual-audio-relative**, and rounding errors accumulate. By minute 25, burned subtitles trail or lead actual narration by 200-500ms. Known issue: "SSML mark timepointing only returns timepoints until first period" (discuss.google.dev) — partial timing data.

**Why it happens:**
SSML marks measure where the synthesizer *intended* the word to be, not where the audio waveform actually says it. Phoneme durations vary slightly run-to-run. Periods, commas, and SSML breaks add silence not always reflected in mark timings.

**How to avoid:**
- **Don't trust `<mark>` alone for long-form.** Use [`ffsubsync`](https://github.com/smacke/ffsubsync) post-render to align SRT to actual audio waveform.
- **Or use whisper.cpp / faster-whisper locally** to forced-align TTS audio with the source script — produces accurate word-level timestamps from the actual waveform.
- **Sentence-level subtitles, not word-level:** drift tolerance is ~1 second for sentences vs ~50ms for word-level karaoke. Sentence-level is forgiving enough that mark-based timing works.
- **Validate: render with subtitles, scrub to minute 20, check sync visually.** If drift > 300ms, switch to forced-alignment.

**Warning signs:**
- Subtitles visibly trail narration in second half of video.
- `mark` event count < expected word count (silent fail).

**Phase to address:**
**Phase 2 (TTS)** — emit both SSML-mark JSON and a forced-alignment-recomputed JSON; subtitle stage uses forced-alignment.

Sources: [Google TTS SSML mark timepointing issue](https://discuss.google.dev/t/ssml-mark-timepointing-v1beta1-suddenly-only-returns-the-timepoints-until-first-period/104868)

---

### Pitfall 9: Ken Burns judder / aliasing on slow zoom

**What goes wrong:**
MoviePy's resize-per-frame casts width/height to int per frame. At 0.001 zoom-rate, several consecutive frames have identical integer dimensions → visible "step" instead of smooth zoom. Result: judder, aliasing on diagonal edges, twitch artifacts.

**Why it happens:**
- Sub-pixel zoom isn't expressible at integer pixel dimensions.
- PIL/OpenCV resize uses BILINEAR by default — fine for scaling up, bad for slow zoom (no anti-aliasing).
- 30fps × very-slow-zoom = each frame's zoom delta < 1 pixel, integer rounding kills smoothness.

**How to avoid:**
- **Use FFmpeg `zoompan` filter instead of MoviePy** for Ken Burns. `zoompan` operates in floating-point internally and outputs smooth motion: `zoompan=z='min(zoom+0.0015,1.5)':d=125:s=1920x1080:fps=30`.
- **Render Ken Burns at 2× target resolution (3840×2160) then downscale to 1080p** — supersampling kills aliasing. Costs render time but produces cinema-grade smoothness.
- Use **LANCZOS** resampling (`Image.LANCZOS` / FFmpeg `flags=lanczos`) for higher-quality downsizing.
- Limit zoom range: 1.0 → 1.15 over 10s instead of 1.0 → 1.5. Less zoom = less judder.

**Warning signs:**
- Visible "stepping" in slow zoom playback.
- Frame-by-frame stepping shows identical adjacent frames.

**Phase to address:**
**Phase 4 (Render)** — Ken Burns implemented via FFmpeg zoompan, not MoviePy resize.

Sources: [MoviePy zoom-in effect smoothness gist](https://gist.github.com/mowshon/2a0664fab0ae799734594a5e91e518d5), [FFmpeg Ken Burns guide](https://mko.re/blog/ken-burns-ffmpeg/)

---

### Pitfall 10: BGM ducking — too loud or too aggressive

**What goes wrong:**
BGM at -10 dB drowns voiceover; at -30 dB it's inaudible. Ducking that drops to -inf when voice present + sudden return on pause = jarring "wave" in/out. Both kill viewer retention in first 30 seconds — algorithm-fatal for sci-fi horror where atmosphere is the product.

**Why it happens:**
Default MoviePy `audio_fadein/fadeout` is linear; aggressive sidechain compression sounds artificial. Fixed dB values don't account for source loudness variance (some BGM tracks are mastered louder).

**How to avoid:**
- **Industry rule (verified):** BGM = voiceover -15 to -20 dB during narration. Outside narration, BGM ≤ -10 dB below peak voice (still atmospheric, not background-zero).
- **Use sidechain compression with slow attack/release** (attack 100-200ms, release 500-800ms) for natural ducking — not gate-style on/off.
- **Loudness-normalize voiceover to -16 LUFS** (YouTube target) and BGM to -28 to -32 LUFS before mixing. Use `ffmpeg -af loudnorm=I=-16:TP=-1.5:LRA=11` to normalize.
- A/B test: render 60s sample with 3 ducking depths; pick by ear before committing to 25 min.

**Warning signs:**
- BGM "pops" in/out audibly.
- Voiceover sounds quiet on phone speaker but BGM dominates on headphones (both wrong).

**Phase to address:**
**Phase 2 (Audio)** — sidechain mixing module with configured LUFS targets.

Sources: [Inside Editors — voiceover music levels](https://insideeditors.com/how-to-add-music-to-youtube-video/)

---

### Pitfall 11: Image aspect-ratio chaos (NASA mixed ratios → letterbox bars)

**What goes wrong:**
NASA images come in extreme variety: 1024×768 (4:3), 4500×3000 (3:2), 800×800 (square), 2000×1300, etc. Naive "fit-to-1920×1080" produces black bars, or unwanted cropping that cuts off the subject (planet not centered after crop).

**Why it happens:**
NASA archive isn't curated for video. Fixed-rule resize (always-cover or always-contain) fails because subjects aren't centered in source.

**How to avoid:**
- **Smart-crop with subject detection:** use Pillow + simple saliency or a bbox heuristic (e.g., crop around the brightest 60% region for space images — works because subjects are usually well-lit against dark space).
- **Default to "cover" (fill 16:9) with Ken Burns starting at the smart-cropped center** — Ken Burns hides the crop because the camera moves anyway.
- **Reject images < 1920px on the long edge** in the source step — upscaling to 1080p produces softness.
- **For square images:** Ken Burns zoom-out from center is safer than crop.
- Standard pad color = pure black (#000) for letterbox if cover fails, NOT transparent or gray.

**Warning signs:**
- Final video has black bars in some scenes.
- Subjects (planets, ships) appear partially cropped off-screen.

**Phase to address:**
**Phase 3 (Visuals)** — image normalization step with smart-crop + min-resolution gate.

Sources: [Pixotter — aspect ratio guide](https://pixotter.com/blog/change-aspect-ratio-of-image/)

---

### Pitfall 12: NASA "looks like NASA but isn't" — third-party photographer infringement

**What goes wrong:**
Not all images on NASA's API are public domain. NASA hosts third-party photographer/contractor work that retains copyright. Using these in monetized videos = copyright strike. ESA/Hubble images have **separate** licensing (some require attribution). The Vondran Legal note explicitly warns: "More care needs to be taken to make sure you are using a NASA photo (and not something a photographer or videographer has allowed NASA to use)."

**Why it happens:**
NASA Image API doesn't always surface license metadata clearly. Devs assume "if NASA hosts it, it's PD."

**How to avoid:**
- **Filter API results to NASA-employee-attributed only** — check `data[0].photographer` and `data[0].center` fields. Reject if photographer is a named external person without explicit "Public Domain" in keywords.
- **Whitelist NASA centers** known to produce only government work (JPL, GSFC, JSC, MSFC).
- **Avoid astronaut-portrait images** — likely have personality rights / commercial use restrictions per NASA guidelines.
- For Hubble/ESA-Hubble: separate path with attribution required (Hubble images mostly CC BY 4.0; verify per image).

**Warning signs:**
- Image metadata shows external photographer name.
- API result includes commercial-restriction notes ignored by parser.

**Phase to address:**
**Phase 3 (Visuals)** — license-filtering middleware on NASA API client.

Sources: [Vondran Legal — using NASA images](https://www.vondranlegal.com/how-to-legally-use-nasa-images-in-your-youtube-blogs-and-social-media), [NASA Brand Center guidelines](https://www.nasa.gov/nasa-brand-center/images-and-media/)

---

### Pitfall 13: Pixabay music with hidden Content ID claim

**What goes wrong:**
Pixabay music has a "free" license, BUT some contributors **also register the same track with Content ID via a distributor**. Result: track is legal to use, but you still get a YouTube Content ID claim that monetizes the track *to the contributor* not you.

**Why it happens:**
Pixabay is contributor-uploaded; the platform doesn't enforce non-Content-ID submission. Confirmed in the official Pixabay FAQ.

**How to avoid:**
- **Use YouTube Audio Library exclusively** for v1 — guaranteed claim-free.
- If using Pixabay: **upload a 30-sec test video** with the track unlisted, wait 24h, check for Content ID claim. Build a **vetted whitelist** of safe Pixabay tracks rather than random selection.
- Avoid any music labeled "Suno" or AI-generated unless you generated it yourself with explicit commercial license.
- Epidemic Sound is the safe paid option ($0/mo not in scope, but flag for v2 if claims become problem).

**Warning signs:**
- Content ID claim immediately on upload.
- Pixabay track popular enough to be re-distributed by aggregators.

**Phase to address:**
**Phase 2 (Audio)** — BGM source = YouTube Audio Library only for v1. Document this in STACK.md.

Sources: [Pixabay FAQ — Content ID warning](https://pixabay.com/service/faq/), [Epidemic Sound music for YouTube](https://www.epidemicsound.com/youtube/music-for-youtube/)

---

### Pitfall 14: Wrong pixel format = video doesn't play on iOS / Quicktime

**What goes wrong:**
H.264 video without `-pix_fmt yuv420p` defaults to yuv444p or yuvj420p. Result: video plays in VLC/Chrome but **black screen on iOS Safari, Quicktime, and YouTube preview**. Some platforms reject upload.

**Why it happens:**
FFmpeg's H.264 encoder picks the most efficient pixel format for input source. If source is RGB (typical for images), it picks yuv444p which iOS doesn't decode.

**How to avoid:**
- **Always pass `-pix_fmt yuv420p`** in final FFmpeg encode. Explicit, never inferred.
- **Always pass `-color_range tv`** (BT.709 limited range) — full-range yuvj420p causes wash-out on YouTube.
- Standard YouTube-compatible flags: `-c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -color_range tv -movflags +faststart -profile:v high -level 4.0`.

**Warning signs:**
- iOS Safari shows black video, audio plays.
- ffprobe shows `pix_fmt=yuv444p` or `yuvj420p`.

**Phase to address:**
**Phase 4 (Render)** — final encode command in code review must include explicit pixel format.

Sources: [Hacker News — yuv420p compatibility](https://news.ycombinator.com/item?id=20036971)

---

### Pitfall 15: Made For Kids misclassification (sci-fi horror flagged as MFK)

**What goes wrong:**
YouTube auto-classifies based on title + thumbnail + content. Words like "space," "stars," "rocket" + colorful planet thumbnail → MFK auto-flag. MFK = no targeted ads, no comments, no playlist save → 60-90% revenue loss. Also: **wrongly NOT marking as MFK when content attracts children = $10M FTC fine** (Disney 2026 settlement) — though sci-fi horror should never qualify.

**Why it happens:**
Channel-level "audience" setting can override per-video. Algorithmic detection scans title/thumbnail keywords. Bright space imagery + simple language reads as "kid-friendly space content."

**How to avoid:**
- **Explicit Not Made For Kids in metadata.json + upload checklist.**
- **Title/thumbnail must signal adult tone:** dark imagery, "horror," "darkness," "they never returned" framing. Avoid cartoonish planet thumbnails.
- **Include adult-tone keywords in description:** "psychological horror," "dark sci-fi" — algorithmic signals.
- Avoid: bright primary colors in thumbnails, sing-song narration, playful music. All these trigger MFK heuristic.
- COPPA reverse-risk is near-zero for genuine sci-fi horror; the actual risk is MFK over-flag costing revenue.

**Warning signs:**
- YouTube Studio "audience" defaults to "Yes, made for kids" on upload.
- View duration drops sharply at minute 1 = wrong audience matched.

**Phase to address:**
**Phase 5 (Metadata)** — generate dark-tone titles/descriptions; thumbnail prompt enforces dark palette.

Sources: [FTC Disney $10M settlement on MFK misclassification](https://www.zwillgen.com/privacy/ftc-puts-content-creators-notice-10-million-coppa-settlement-with-disney/), [YouTube Made For Kids API](https://developers.google.com/youtube/v3/guides/made_for_kids_status)

---

## Minor Pitfalls

### Pitfall 16: Cache key collisions (same prompt, different seed/version)

**What goes wrong:**
Caching Imagen results by `hash(prompt)` means a prompt re-used across videos returns the same cached image — every video has identical "asteroid" scene. Or: changing model version (Imagen 3 → 4) doesn't invalidate cache, returns stale Imagen-3-quality images.

**Why it happens:**
Cache key is too coarse.

**How to avoid:**
- Cache key = `hash(prompt + model_version + seed + size + style_params)`.
- Include **video slug** in cache namespace if you want per-video uniqueness: `cache/<video_slug>/<hash>.png`.
- Cache TTL based on model version — invalidate on Imagen model bump.

**Phase to address:** Phase 3 (Visuals).

---

### Pitfall 17: Windows path issues — slugs with colons, slashes, emoji

**What goes wrong:**
Topic seed "Mars: The Final Frontier?" → slug `mars:_the_final_frontier?` → Windows can't create folder (`:` and `?` reserved). Or: forward-slash in title → nested directory created. Backslash escapes in script text → corrupted JSON.

**Why it happens:**
Naive slug = lower + replace-spaces. Doesn't sanitize Windows-reserved chars: `< > : " / \ | ? *`.

**How to avoid:**
- Use `python-slugify` or custom regex `[^a-zA-Z0-9_-]+ → -`. Reserved Windows names (CON, PRN, AUX, NUL, COM1-9, LPT1-9) → suffix with `_`.
- Cap slug length at 80 chars (Windows 260-char path limit + nested dirs).
- Use **`pathlib.Path`** consistently, never string concat — pathlib handles Windows separators automatically.
- Always raw strings `r"..."` for hardcoded Windows paths (`\U`, `\n` escape collisions).
- Test slug generator with adversarial inputs: emoji, RTL text, unicode, long titles.

**Phase to address:** Phase 0 (Scaffolding) — slug utility tested before any pipeline stage uses it.

Sources: [Adam Geitgey — pathlib for cross-platform paths](https://medium.com/@ageitgey/python-3-quick-tip-the-easy-way-to-deal-with-file-paths-on-windows-mac-and-linux-11a072b58d5f)

---

### Pitfall 18: AI-generated thumbnail copyright = no copyright protection

**What goes wrong:**
Imagen-generated thumbnail with no human edits is **not eligible for US copyright protection** (US Copyright Office position 2023+). Anyone can re-use your thumbnail without infringement. For monetized channel, this matters: competitors can lift thumbnails verbatim.

**Why it happens:**
Pure AI output without "creative human direction beyond prompting" doesn't pass the human-authorship threshold.

**How to avoid:**
- **Always overlay text + small manual edits** on thumbnail (text positioning, contrast tweak, color grade). Adds human-authorship.
- Document the human-decision step: prompt, selection from N candidates, edits — strengthens copyright argument.
- For v1 with manual upload, this is acceptable risk; flag for v2 if competitor copy becomes issue.

**Phase to address:** Phase 5 (Metadata) — thumbnail = Imagen + PIL text overlay.

Sources: [Picwand — AI image copyright 2026](https://www.picwand.ai/ai-generation/ai-generated-images-copyright-ruling/)

---

### Pitfall 19: Subtitle character density (CPS) too high → unreadable

**What goes wrong:**
TTS narrates at 150 wpm. Auto-generated subtitles with 1 line per sentence may show 80+ characters for 3 seconds = 27 CPS. Industry standard is 17 CPS max for readable subtitles. Viewers can't read → bounce rate spikes.

**Why it happens:**
Sentence-level alignment doesn't enforce readability constraints.

**How to avoid:**
- Enforce ≤ 42 chars per line, ≤ 2 lines per subtitle, ≤ 17 CPS, ≤ 6 seconds duration.
- Auto-split long sentences at clause boundaries (commas, conjunctions).
- Validate post-render: SRT parser asserts max CPS.

**Phase to address:** Phase 4 (Subtitles).

Sources: [Transloadit — CLI subtitle workflow with CPS limits](https://transloadit.com/devtips/cli-subtitle-workflow-generate-convert-and-burn/)

---

## Process Pitfalls

### Pitfall 20: Over-engineering v1 (queue/dashboard before single video works)

**What goes wrong:**
Greenfield AI pipeline projects spend Phase 1-2 building a job queue, web dashboard, multi-video state management — never produce a single working video. PROJECT.md explicitly puts these out of scope; stay disciplined.

**Why it happens:**
Architecture-first thinking. "We'll need it eventually" justifies premature complexity.

**How to avoid:**
- **CLI-only, single-shot, sync execution for v1.** No async, no queues, no DB, no web UI.
- Pipeline = top-to-bottom Python script with stage checkpoint files. That's it.
- **Success metric:** can you produce ONE complete 25-min video end-to-end? Until yes, every line of queue code is wasted.

**Phase to address:** Phase 0 — explicitly scoped to single-video CLI in PROJECT.md "Out of Scope." Re-confirm at every phase boundary.

---

### Pitfall 21: Not testing with 30-60s sample first

**What goes wrong:**
Debug 25-min render = 15-30 min iteration cycle. Discover bug at minute 22 → 30 min lost per attempt. Total dev time blown on render-debug.

**Why it happens:**
Ego: "I'll make a real video as the test." Or laziness: not building short-mode flag.

**How to avoid:**
- **CLI flag `--quick` or `--duration 60`** that runs the entire pipeline at 60s output. Same code path, same stages, just shorter script + fewer scenes.
- **Run `--quick` after every code change** before running full 25-min render.
- Full 25-min render = "publishing rehearsal," not "debug iteration."

**Phase to address:** Phase 0 — `--quick` mode as a first-class CLI flag, present from first commit.

---

### Pitfall 22: Skipping subtitle accuracy check (auto-burned subtitles can be wrong)

**What goes wrong:**
TTS-narrated script ≠ TTS-pronounced script. Numbers ("2031" → "twenty thirty-one" vs "two thousand thirty-one"), abbreviations ("NASA" → "nasa" vs "N-A-S-A"), and SSML breaks introduce text-vs-audio mismatch. Burned-in subtitles say one thing; voice says another. Viewer-facing failure.

**Why it happens:**
Subtitle source is the original script text, not the actual TTS output.

**How to avoid:**
- **Generate subtitles from forced-alignment of audio against script,** not from script text directly.
- Or: **transcribe TTS output via whisper** and use whisper's transcript as subtitle source — guarantees text matches audio.
- Manual review checkpoint: render `--quick` 60s with subs, verify text matches what you hear.

**Phase to address:** Phase 4 (Subtitles) — forced-alignment, not raw script.

---

## Technical Debt Patterns

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| Hardcode prompt templates in code | Faster iteration v1 | Can't tune without redeploy | v1 only, refactor to config files by 5th video |
| Single-pass MoviePy render | Simple code | OOMs at 25-min, 100+ clips | Never — batch from day one |
| Cache by prompt-only key | Quick to implement | Stale on model bump, cross-video collision | Never — include model_version + seed |
| Skip rate-limit wrapper on API calls | Fewer abstractions | One hit on 429 kills 22-min pipeline | Never |
| String-concat file paths instead of pathlib | Familiar | Windows path bugs guaranteed | Never on Windows-first project |
| Burn subtitles from script text | Trivial | Off-sync after 5 min | Sample/quick mode only |
| BGM track = single hardcoded file | Fast | Channel-pattern flag risk | First 3 videos OK, must vary by video 4 |
| No `--quick` mode | Saves an hour writing flag | 50+ hours of 25-min debug renders | Never |
| One Imagen call per scene without budget cap | Naturally simple | Quota-blown at scene 30 | Never |
| FFmpeg without explicit `-pix_fmt yuv420p` | Defaults look fine in VLC | iOS users see black screens | Never on YouTube delivery |

---

## Integration Gotchas

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| Gemini API | No retry on 429 → pipeline crash | Tenacity decorator with exponential backoff (1s base, 60s max, 5 retries), retry only on 429/5xx |
| Google Cloud TTS | Trust SSML `<mark>` timepoints for long-form | Use forced-alignment (whisper) on actual audio for >5min content |
| NASA Image API | Treat all results as public domain | Filter by photographer field; whitelist NASA centers; reject identifiable persons |
| Pexels API | Mix into thumbnails/slideshows directly | Use only as larger-creative-work component; don't redistribute as standalone |
| Pixabay Music | Assume "free" = no Content ID | Test each track on unlisted upload OR use YouTube Audio Library only |
| Imagen API | Loop over 100+ scenes | Source-priority chain (NASA→Pexels→Imagen), budget cap ≤10 Imagen calls/video |
| MoviePy | Concat 100+ ImageClips in one pass | Batch 10-20 scenes, write intermediates, FFmpeg concat demuxer for final |
| FFmpeg final encode | Default flags | Explicit `-c:v libx264 -pix_fmt yuv420p -r 30 -fps_mode cfr -movflags +faststart -ar 48000 -ac 2` |
| YouTube Audio Library | Download via API | YouTube Audio Library has no API; pre-download tracks, ship with tool, license per-track |
| Whisper (forced alignment) | Run on full 25-min audio in one call | Chunk by silence detection, align per-chunk, stitch timestamps |

---

## Performance Traps

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| All-clips-in-memory MoviePy concat | RSS climbs to 8GB+, OOM kill | Batch render → FFmpeg concat demuxer | 50+ clips |
| Per-frame Python Ken Burns | 30-min render for 25-min video, CPU 100% | FFmpeg zoompan filter, pure C | Any zoom on >50 scenes |
| Sequential API calls (Gemini, Imagen) | Wall-clock dominated by network latency | asyncio.gather for independent calls; respect rate limits | 100+ scenes per video |
| Re-encoding on concat | Final stitch takes 10+ min | Use `-c copy` if codec/fps/timebase match across intermediates | 25-min target with 10+ chunks |
| No `-movflags +faststart` | YouTube upload re-muxes, slow | Add flag to encode | Always |
| Reading all images into RAM up front | OOM before render starts | Lazy-load per scene | 150+ images at >2K resolution |
| `gc.collect()` not called between batches | Memory not released between renders | Explicit GC after each batch + `del clip` | Multi-video batch (out of scope v1, but design for it) |

---

## Security Mistakes

| Mistake | Risk | Prevention |
|---------|------|------------|
| Committing Google Cloud / Gemini API keys to git | Quota exhausted by stranger, billing surprise | `.env` file + `.gitignore`; load via `python-dotenv` |
| Logging full API responses (with auth headers) | Tokens leak in logs | Redact auth headers in logger; log redaction tested |
| Accepting unsanitized topic seed → shell command | Command injection if any subprocess uses topic in args | Pass user input only as args list (never `shell=True`); validate slug regex |
| `subprocess.run(ffmpeg_cmd, shell=True)` | Topic with shell metachars → arbitrary execution | `subprocess.run([list], shell=False)` always |
| Caching API responses without expiry | Stale prompts cached forever | TTL on cache (7-30 days), invalidate on model bump |
| Topic-seed → file path without sanitization | Path traversal (topic = `../../etc/passwd`) | Slug regex strictly `[a-z0-9-]+`; assert path within output dir |
| Trusting Pexels image URLs without download validation | Hosted file changes / SSRF if redirected | Download to temp, verify image header, hash-verify |

---

## UX Pitfalls

For a single-user CLI, "UX" = developer/operator UX.

| Pitfall | User Impact | Better Approach |
|---------|-------------|-----------------|
| Silent stage failures | User doesn't know which scene failed → re-runs everything | Stage-level logging with scene index + clear error |
| No progress indicator on long stages | User assumes hung at minute 12 of TTS, kills process | tqdm progress bar per stage; ETA based on scene count |
| All-or-nothing pipeline | User can't manually fix one bad scene | `--from-stage <n>` resume + `--only-scenes 5,7,12` partial re-run |
| Output files scattered | Hard to find the final mp4 vs intermediates | Single `output/<slug>/` folder, intermediates in `stages/` subdir, final assets at root |
| No `--dry-run` mode | User can't see what API calls will be made / cost | `--dry-run` prints planned API calls + estimated quota usage |
| Configuration only via code | Can't tune voice / BGM / palette without editing | TOML/YAML config in repo + per-video overrides |
| Generic error messages | "TTS failed" with no code or context | Wrap exceptions with stage name + scene index + actionable message |

---

## "Looks Done But Isn't" Checklist

- [ ] **Final video plays on iOS Safari** — pixel format yuv420p, color range tv. Test on actual iPhone.
- [ ] **Audio still synced at minute 24** — scrub to last minute, verify lipsync. Drift commonly invisible at minute 1, glaring at minute 24.
- [ ] **Subtitles match spoken words** — random-spot-check 5 timecodes, compare visual subtitle to heard narration.
- [ ] **No black bars in any scene** — manually scrub all scene transitions; smart-crop may have failed silently.
- [ ] **No Content ID claim 24h after unlisted test upload** — true claim-free state can only be confirmed by YouTube itself.
- [ ] **Thumbnail readable at 168×94 px** — YouTube mobile shows tiny thumbnails. Test at smallest size.
- [ ] **Title ≤ 60 chars displays without truncation in YouTube search** — common AI output is 70-100 chars and gets cut.
- [ ] **Description includes timestamps** — chapters require `00:00 Intro` lines exactly; off-by-one breaks chapter feature.
- [ ] **Tags ≤ 500 chars total** — YouTube hard limit; auto-gen often overshoots.
- [ ] **metadata.json includes `requires_altered_content_disclosure: true`** — manual upload checklist needs this flag.
- [ ] **Output folder doesn't include API keys** — config files, debug dumps may have leaked secrets.
- [ ] **Render survives a Wi-Fi drop mid-pipeline** — kill network during stage 3, verify `--resume` works.
- [ ] **Output file size < 2GB** — YouTube 256GB limit fine, but >2GB makes manual upload painful.
- [ ] **Subtitle CPS ≤ 17 throughout** — automated check, not eyeball.
- [ ] **Loudness == -16 LUFS integrated** — verify with `ffmpeg -af loudnorm=print_format=summary` post-render.
- [ ] **Channel pattern varies across videos** — open last 5 videos side-by-side, do they look like different humans made them?

---

## Recovery Strategies

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| Render crash at minute 22 | LOW (with checkpoints) / HIGH (without) | `python -m src create "topic" --resume <slug>`; verify last-good stage; re-run from there |
| 429 mid-pipeline | LOW | Auto-backoff retries; if quota truly exhausted for day, exit cleanly with "resume tomorrow" message |
| Content ID claim on uploaded video | MEDIUM | If using whitelisted YouTube Audio Library — dispute claim. Otherwise — delete + re-render with safe BGM. Add track to blocklist |
| YouTube demonetizes channel | HIGH | Pause uploads. Diversify content (custom thumbnails, varied structure, live elements). Wait 30+ days, request review. May not recover. |
| Video flagged as MFK incorrectly | MEDIUM | Studio → Audience → Switch to "Not Made For Kids." If recurring, audit thumbnails/titles for child-aligned signals |
| Audio-video drift discovered post-upload | LOW (just unlisted) / HIGH (live with views) | Take down. Re-render with CFR + uniform sample-rate enforcement. Re-upload as new video |
| Sync drift in TTS-driven subtitles | LOW | Re-run subtitle stage with whisper forced-alignment instead of mark-based; render only subtitle burn-in step |
| Imagen quota exhausted before pipeline complete | LOW | Stage cache means partial Imagen results retained; fallback to Pexels/NASA for remaining scenes |
| Wrong pixel format on shipped video | LOW | Re-encode with explicit `-pix_fmt yuv420p` (no re-render needed, just re-mux/encode); replace upload |

---

## Pitfall-to-Phase Mapping

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| 1. Inauthentic content / AI slop wave | Phase 0 + Phase 5 | Channel diversity audit; manual review checkpoint exists |
| 2. Altered Content disclosure missing | Phase 1 + Phase 5 | metadata.json contains disclosure flag; script uses fictional framing |
| 3. Audio-video sync drift | Phase 2 + Phase 4 | ffprobe assertion: CFR 30/1, audio 48000 Hz; minute-24 scrub test |
| 4. MoviePy memory blow-up | Phase 4 | Render runs in batches; RSS stays flat across batches |
| 5. No render checkpointing | Phase 0 | Stage artifacts persist; `--resume` flag works in test |
| 6. API quota exhaustion | Phase 1, 2, 3 (every API stage) | Rate-limit wrapper unit-tested; quota log emitted |
| 7. Horror demonetization | Phase 1 | Demonetized-words scan passes; advertiser-friendly checker run pre-upload |
| 8. TTS word-timing drift | Phase 2 + Phase 4 | Forced-alignment subtitles, not mark-based; minute-24 sub-sync test |
| 9. Ken Burns judder | Phase 4 | Use FFmpeg zoompan; visual smoothness check at slow zoom rates |
| 10. BGM ducking errors | Phase 2 | LUFS-normalized; sidechain compression; 60s A/B sample reviewed |
| 11. Image aspect chaos | Phase 3 | Smart-crop module; no black bars in render; min-resolution gate |
| 12. NASA non-PD images | Phase 3 | License-filter on NASA client; whitelist NASA centers |
| 13. Pixabay Content ID | Phase 2 | YouTube Audio Library only for v1; documented in STACK.md |
| 14. Wrong pixel format | Phase 4 | Explicit `-pix_fmt yuv420p` in encode; iOS playback test |
| 15. MFK misclassification | Phase 5 | Title/thumbnail tone analysis; metadata.json: `made_for_kids: false` |
| 16. Cache key collisions | Phase 3 | Cache key includes model_version + seed; test prompt-collision scenario |
| 17. Windows path issues | Phase 0 | Slug utility unit tests with adversarial input (emoji, reserved names) |
| 18. AI thumbnail copyright | Phase 5 | Text overlay always applied; document human-curation step |
| 19. Subtitle CPS too high | Phase 4 | Automated CPS validation post-render |
| 20. Over-engineering v1 | Phase 0 (re-confirm at all transitions) | Single-video CLI only; no queue/DB/UI |
| 21. No `--quick` mode | Phase 0 | `--quick` flag works end-to-end at 60s output |
| 22. Subtitle accuracy | Phase 4 | Forced-alignment from audio, not script text |

---

## Sources

**YouTube Policy (2026):**
- [YouTube Help — Disclosing altered/synthetic content](https://support.google.com/youtube/answer/14328491) — HIGH confidence (official)
- [YouTube Blog — Disclosing AI-generated content](https://blog.youtube/news-and-events/disclosing-ai-generated-content/) — HIGH (official)
- [YouTube Help — Advertiser-friendly content guidelines](https://support.google.com/youtube/answer/6162278) — HIGH (official)
- [YouTube Help — Content ID](https://support.google.com/youtube/answer/2797370) — HIGH (official)
- [Flocker — Inauthentic Content AI Enforcement Wave 2026](https://flocker.tv/posts/youtube-inauthentic-content-ai-enforcement/) — MEDIUM (industry reporting, multiple corroborating sources)
- [Medium / Aman Singh — Faceless YouTube Playbook 2026](https://medium.com/@monkscript/the-faceless-youtube-playbook-just-broke-what-youtubes-2026-inauthentic-content-policy-says-eaebb0e62746) — MEDIUM
- [MilX — AI slop suspension wave](https://milx.app/en/news/why-youtube-just-suspended-thousands-of-ai-channels-and-how-to-protect-yours) — MEDIUM
- [TechCrunch — YouTube relaxes monetization 2026](https://techcrunch.com/2026/01/16/youtube-relaxes-monetization-guidelines-for-some-controversial-topics/) — HIGH (mainstream press)
- [AuditSocials — YouTube advertiser-friendly guidelines 2026](https://www.auditsocials.com/platforms/youtube-advertiser-friendly-guidelines) — MEDIUM

**Image / Music Licensing:**
- [NASA Brand Center — Images and Media Guidelines](https://www.nasa.gov/nasa-brand-center/images-and-media/) — HIGH (official)
- [Vondran Legal — Using NASA Images on YouTube](https://www.vondranlegal.com/how-to-legally-use-nasa-images-in-your-youtube-blogs-and-social-media) — MEDIUM
- [Pexels — Commercial use FAQ](https://help.pexels.com/hc/en-us/articles/360042295214) — HIGH (official)
- [Pixabay — Intellectual Property Explained](https://pixabay.com/blog/posts/intellectual-property-explained-441/) — HIGH (official)
- [Epidemic Sound — YouTube music licensing](https://www.epidemicsound.com/youtube/music-for-youtube/) — HIGH

**Technical Issues:**
- [MoviePy issue #1189 — memory management](https://github.com/Zulko/moviepy/issues/1189) — HIGH (project's own bug tracker)
- [MoviePy issue #1535 — large RAM with concat/edit](https://github.com/Zulko/moviepy/issues/1535) — HIGH
- [MoviePy issue #1901 — mitigating memory limits (recommended workaround)](https://github.com/Zulko/moviepy/issues/1901) — HIGH
- [MoviePy issue #1284 — close() doesn't release memory](https://github.com/Zulko/moviepy/issues/1284) — HIGH
- [MoviePy issue #1892 — BrokenPipeError from OOM](https://github.com/Zulko/moviepy/issues/1892) — HIGH
- [MoviePy issue #2372 — TextClip memory issue](https://github.com/Zulko/moviepy/issues/2372) — HIGH
- [Alien Pastures — fixing audio sync with FFmpeg](https://alien.slackbook.org/blog/fixing-audio-sync-with-ffmpeg/) — MEDIUM
- [FFmpeg-user mailing list — resume not natively supported](https://lists.ffmpeg.org/pipermail/ffmpeg-user/2017-June/036335.html) — HIGH
- [Hacker News — yuv420p for compatibility](https://news.ycombinator.com/item?id=20036971) — MEDIUM
- [FFmpeg Ken Burns slideshow guide (mko.re)](https://mko.re/blog/ken-burns-ffmpeg/) — MEDIUM
- [MoviePy zoom-in smoothness gist (mowshon)](https://gist.github.com/mowshon/2a0664fab0ae799734594a5e91e518d5) — MEDIUM

**API Quotas:**
- [Gemini API rate limits (official)](https://ai.google.dev/gemini-api/docs/rate-limits) — HIGH
- [Google Cloud — handling 429 errors](https://cloud.google.com/blog/products/ai-machine-learning/learn-how-to-handle-429-resource-exhaustion-errors-in-your-llms) — HIGH
- [AIFreeAPI — Gemini free-tier limits 2026](https://www.aifreeapi.com/en/posts/gemini-api-free-tier-rate-limits) — MEDIUM
- [AIFreeAPI — Imagen free-tier 2 IPM](https://www.aifreeapi.com/en/posts/google-ai-studio-image-generation-limits) — MEDIUM
- [Google TTS SSML mark timepoint issue](https://discuss.google.dev/t/ssml-mark-timepointing-v1beta1-suddenly-only-returns-the-timepoints-until-first-period/104868) — MEDIUM (developer forum)

**COPPA / MFK:**
- [FTC Disney $10M COPPA settlement (Zwillgen)](https://www.zwillgen.com/privacy/ftc-puts-content-creators-notice-10-million-coppa-settlement-with-disney/) — HIGH
- [YouTube Made For Kids API guide](https://developers.google.com/youtube/v3/guides/made_for_kids_status) — HIGH (official)

**Subtitle / Audio Mixing:**
- [Transloadit — CLI subtitle workflow with CPS limits](https://transloadit.com/devtips/cli-subtitle-workflow-generate-convert-and-burn/) — MEDIUM
- [Inside Editors — voiceover music levels](https://insideeditors.com/how-to-add-music-to-youtube-video/) — LOW (industry blog)

**Path Handling:**
- [Adam Geitgey — pathlib for cross-platform](https://medium.com/@ageitgey/python-3-quick-tip-the-easy-way-to-deal-with-file-paths-on-windows-mac-and-linux-11a072b58d5f) — MEDIUM

---

*Pitfalls research for: AI YouTube long-form sci-fi horror video producer*
*Researched: 2026-04-28*
