"""TTS stage — per-scene Neural2-J synthesis + faster-whisper forced-alignment subtitles.

Per CONTEXT.md D-44..D-54, TTS-01..06:
- Reads `output/<slug>/plan.json` to enumerate scenes.
- Synthesizes each scene to `output/<slug>/tts/scene_NNN.wav` (skip-if-exists
  per-scene within the stage so a partial failure can resume).
- Probes each WAV for actual duration via FFprobe → writes `tts/scene_NNN.json`
  with `{idx, duration_sec, char_count}` (D-49).
- Forced-aligns transcribed words against script tokens via difflib.SequenceMatcher
  (D-53). On confidence < 0.7, logs WARNING and falls back to whisper-only
  output (D-79). Silent mock audio (no transcription possible) falls back to
  uniform-timestamp slicing of script tokens — keeps the mock pipeline producing
  a valid SRT for FFmpeg's burn-in step.
- Writes a single `subtitles.srt` for the full video, with cumulative
  scene start_offsets applied (D-54).

The faster-whisper model is loaded once per stage invocation (lazy in
`_get_whisper`) and shared across scenes.
"""

from __future__ import annotations

import datetime as dt
import difflib
import json
from pathlib import Path
from typing import Any

import srt as srtlib
from loguru import logger

from src.infra.ffmpeg_wrapper import probe_duration_seconds
from src.models import Plan
from src.pipeline import Stage, StageContext, StageResult


# Lazy-loaded faster-whisper model (~75MB tiny.en, ~150MB base.en).
_whisper_model: Any = None
_whisper_model_name: str | None = None


def _get_whisper(name: str, compute_type: str) -> Any:
    """Lazy-load a faster-whisper WhisperModel. Singleton across calls."""
    global _whisper_model, _whisper_model_name
    if _whisper_model is None or _whisper_model_name != name:
        from faster_whisper import WhisperModel

        logger.info(f"Loading faster-whisper model={name} compute_type={compute_type}")
        _whisper_model = WhisperModel(name, device="cpu", compute_type=compute_type)
        _whisper_model_name = name
    return _whisper_model


def _inputs(ctx: StageContext) -> list[Path]:
    return [ctx.slug_dir / "plan.json"]


def _outputs(ctx: StageContext) -> list[Path]:
    """Subtitles + per-scene wav + per-scene metadata.

    plan.json may not exist when this is first called (skip-check) — return
    just the subtitles file in that case; the run() path will produce all
    expected outputs once plan.json is available.
    """
    plan_path = ctx.slug_dir / "plan.json"
    out: list[Path] = [ctx.slug_dir / "subtitles.srt"]
    if plan_path.exists():
        try:
            plan = Plan.model_validate_json(
                plan_path.read_text(encoding="utf-8")
            )
            tts_dir = ctx.slug_dir / "tts"
            for s in plan.scenes:
                out.append(tts_dir / f"scene_{s.idx:03d}.wav")
                out.append(tts_dir / f"scene_{s.idx:03d}.json")
        except Exception:
            # If plan.json is unreadable, fall back to subtitles-only listing;
            # the run() function will surface a hard error.
            pass
    return out


def _align_scene(
    wav_path: Path, script_text: str, ctx: StageContext
) -> list[tuple[str, float, float]]:
    """Forced-align script tokens against whisper transcription of `wav_path`.

    Returns list of (token, start_sec_in_scene, end_sec_in_scene). Caller adds
    the per-scene `start_offset` to convert to global timestamps.

    Silent mock audio path: when whisper returns no words, slice the script
    tokens uniformly across the audio duration (mock-friendly fallback —
    keeps SRT generation deterministic for tests).

    Low-confidence path: when alignment matches < 70% of script tokens (D-79),
    log WARNING and use whisper-only output rather than synthetic timestamps.
    """
    model = _get_whisper(
        ctx.settings.whisper_model_quick if ctx.quick else ctx.settings.whisper_model_full,
        ctx.settings.whisper_compute_type,
    )
    segments, _info = model.transcribe(
        str(wav_path),
        word_timestamps=True,
        language="en",
        beam_size=1,
        vad_filter=False,
    )
    whisper_words: list[tuple[str, float, float]] = []
    for seg in segments:
        if not getattr(seg, "words", None):
            continue
        for w in seg.words:
            whisper_words.append(
                (w.word.strip(), float(w.start), float(w.end))
            )

    script_tokens = [t for t in script_text.split() if t]
    if not whisper_words:
        # Mock-friendly fallback: silent audio → uniform timestamps over duration
        duration = probe_duration_seconds(wav_path)
        return _uniform_timestamps(script_tokens, duration)

    # difflib alignment on lowercased / punct-stripped tokens (D-53)
    sm = difflib.SequenceMatcher(
        a=[t.lower().strip(".,!?;:\"'") for t in script_tokens],
        b=[w[0].lower().strip(".,!?;:\"'") for w in whisper_words],
    )
    aligned: list[tuple[str, float, float]] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for off in range(i2 - i1):
                _, s, e = whisper_words[j1 + off]
                aligned.append((script_tokens[i1 + off], s, e))

    confidence = len(aligned) / max(len(script_tokens), 1)
    if confidence < 0.7:
        logger.warning(
            "Forced-alignment confidence {:.2f} < 0.7; falling back to whisper-only output",
            confidence,
        )
        return list(whisper_words)
    return aligned


def _uniform_timestamps(
    tokens: list[str], total_duration: float
) -> list[tuple[str, float, float]]:
    """Mock-friendly fallback: assign equal-duration slot per token."""
    if not tokens or total_duration <= 0:
        return []
    per = total_duration / len(tokens)
    return [(tok, i * per, (i + 1) * per) for i, tok in enumerate(tokens)]


def _write_srt(srt_path: Path, aligned: list[tuple[str, float, float]]) -> None:
    """Group aligned words into SRT cues (≤ 6 words per cue, ≤ 4.5 sec).

    Phase 1 keeps the cue grouping simple — Phase 3 adds CPS validation per
    FEATURES.md (RENDER-06). For mock-mode silent audio with one cue per
    scene's worth of tokens, this still produces a valid SRT FFmpeg can burn.
    """
    if not aligned:
        # Empty SRT is valid (filename: "subtitles.srt"). FFmpeg subtitles
        # filter accepts empty input gracefully — no burned text but also
        # no crash. Better than missing the file entirely.
        srt_path.write_text("", encoding="utf-8")
        return

    cues: list[tuple[str, float, float]] = []
    current_words: list[str] = []
    current_start: float | None = None
    current_end: float | None = None
    for word, start, end in aligned:
        if current_start is None:
            current_start = start
        current_words.append(word)
        current_end = end
        if (
            len(current_words) >= 6
            or (current_end - current_start) >= 4.5
        ):
            cues.append(
                (" ".join(current_words), current_start, current_end)
            )
            current_words = []
            current_start = None
            current_end = None
    if current_words and current_start is not None and current_end is not None:
        cues.append((" ".join(current_words), current_start, current_end))

    subs = []
    for i, (text, s, e) in enumerate(cues, start=1):
        # Guard against zero-length / inverted cues (FFmpeg subtitles filter
        # rejects start >= end). Pad to 0.5s minimum.
        start_sec = max(0.0, s)
        end_sec = max(start_sec + 0.5, e)
        subs.append(
            srtlib.Subtitle(
                index=i,
                start=dt.timedelta(seconds=start_sec),
                end=dt.timedelta(seconds=end_sec),
                content=text,
            )
        )
    srt_path.write_text(srtlib.compose(subs), encoding="utf-8")


def _run(ctx: StageContext) -> StageResult:
    plan_path = ctx.slug_dir / "plan.json"
    if not plan_path.exists():
        return StageResult(
            success=False,
            outputs=[],
            error=f"TTS: missing prerequisite {plan_path}",
        )
    try:
        plan = Plan.model_validate_json(plan_path.read_text(encoding="utf-8"))
    except Exception as e:
        return StageResult(success=False, outputs=[], error=f"TTS_PARSE_INPUT: {e}")

    if ctx.tts is None:
        return StageResult(success=False, outputs=[], error="TTS client not injected")

    tts_dir = ctx.slug_dir / "tts"
    tts_dir.mkdir(parents=True, exist_ok=True)

    outputs: list[Path] = []
    cumulative_offset = 0.0
    all_aligned: list[tuple[str, float, float]] = []

    for scene in plan.scenes:
        wav_path = tts_dir / f"scene_{scene.idx:03d}.wav"
        meta_path = tts_dir / f"scene_{scene.idx:03d}.json"

        # Per-scene skip-if-exists (within the stage). Per TTS-06 — one
        # failed scene out of N doesn't lose the others' progress.
        if not wav_path.exists():
            try:
                audio = ctx.tts.synthesize_scene(
                    text=scene.text,
                    voice=ctx.settings.voice,
                    speaking_rate=ctx.settings.speaking_rate,
                    video_slug=ctx.slug_dir.name,
                    scene_idx=scene.idx,
                )
                wav_path.write_bytes(audio)
            except Exception as e:
                logger.error(f"TTS scene {scene.idx} failed: {e}")
                return StageResult(
                    success=False,
                    outputs=outputs,
                    error=f"TTS_SCENE_{scene.idx}: {e}",
                )

        duration = probe_duration_seconds(wav_path)
        meta_path.write_text(
            json.dumps(
                {
                    "idx": scene.idx,
                    "duration_sec": duration,
                    "char_count": len(scene.text),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        outputs.extend([wav_path, meta_path])

        # Forced-alignment per scene; shift to global offset
        scene_aligned = _align_scene(wav_path, scene.text, ctx)
        for word, s, e in scene_aligned:
            all_aligned.append(
                (word, s + cumulative_offset, e + cumulative_offset)
            )
        cumulative_offset += duration

    srt_path = ctx.slug_dir / "subtitles.srt"
    _write_srt(srt_path, all_aligned)
    outputs.append(srt_path)

    return StageResult(success=True, outputs=outputs)


TTS_STAGE = Stage(
    name="tts",
    depends_on=["plan"],
    inputs=_inputs,
    outputs=_outputs,
    run=_run,
)
