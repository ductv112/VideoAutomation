"""edge-tts wrapper — Microsoft Azure Neural voices, free, no API key.

Replaces google-cloud-texttospeech (user pivot 2026-04-29) — drop-in
compatible at the `synthesize_scene()` boundary so the rest of the
pipeline (tts stage, faster-whisper alignment, render) is unchanged.

Why edge-tts:
- Free, unlimited, no key/billing/quota
- Quality comparable to GCP Neural2 (same Azure Neural engine class)
- Many production faceless-YouTube channels use it as primary TTS

API surface (compatible with prior google-cloud-texttospeech client):
- `synthesize_scene(text, voice, speaking_rate, video_slug, scene_idx)`
  returns 48kHz mono LINEAR16 WAV bytes
- voice defaults to `en-US-DavisNeural` (male, deep, dramatic — sci-fi horror)
- speaking_rate (1.0 = normal) is converted to edge-tts rate format
  (e.g. 0.93 → "-7%"); same numerical contract as before
- mock_mode returns the silent fixture WAV (unchanged behavior)
- per-scene retry via `with_api_retry("tts")` (TTS-06)
- 4500-char safety cap kept (Edge has no documented hard limit but very
  long single-shot requests can stall; per-scene synthesis is naturally
  short anyway)

Output format: edge-tts emits MP3. We convert MP3 → 48kHz mono LINEAR16
WAV via FFmpeg subprocess so downstream stages (render `-ac 2` promotion,
ffprobe gate, faster-whisper alignment) keep working without changes.

See:
- CONTEXT.md D-44..D-49 (TTS contract — voice/rate/sample-rate/SSML)
  Note: D-44 voice updated en-US-Neural2-J → en-US-DavisNeural during
  user pivot to edge-tts. The contract (deep male, ~140wpm via 0.93x
  rate, 48kHz output) is preserved.
"""

from __future__ import annotations

import asyncio
import subprocess
import tempfile
from pathlib import Path

from src.infra.cache import cache_key_tts, get_cache
from src.infra.quota_log import log_call
from src.infra.retry import TokenBucket, with_api_retry


# D-24: TTS rate limiter (edge-tts is permissive but keep light throttle)
_tts_bucket = TokenBucket(rate_per_sec=5.0, capacity=5)

_DEFAULT_FIXTURE = Path("tests/fixtures/silent_5s_48k_stereo.wav")
_TTS_PER_SCENE_CHAR_CAP = 4500


def _speaking_rate_to_edge_rate(speaking_rate: float) -> str:
    """Convert numeric rate (1.0 = normal) → edge-tts string format.

    Examples: 0.93 → "-7%", 1.10 → "+10%", 1.0 → "+0%".
    """
    pct = round((speaking_rate - 1.0) * 100)
    return f"+{pct}%" if pct >= 0 else f"{pct}%"


async def _edge_synth_to_mp3(
    text: str, voice: str, rate: str, mp3_path: Path
) -> None:
    """Run edge-tts asynchronously, save MP3 to ``mp3_path``."""
    import edge_tts

    communicate = edge_tts.Communicate(text, voice, rate=rate)
    await communicate.save(str(mp3_path))


def _mp3_to_wav_48k_mono(mp3_path: Path) -> bytes:
    """FFmpeg subprocess: MP3 → 48kHz mono LINEAR16 WAV bytes."""
    cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-i",
        str(mp3_path),
        "-ar",
        "48000",
        "-ac",
        "1",
        "-c:a",
        "pcm_s16le",
        "-f",
        "wav",
        "pipe:1",
    ]
    result = subprocess.run(cmd, capture_output=True, check=True)
    return result.stdout


class TTSClient:
    """Wrapper around edge-tts with mock + cache + retry."""

    def __init__(
        self,
        *,
        mock_mode: bool = False,
        fixture_path: Path = _DEFAULT_FIXTURE,
    ) -> None:
        self.mock_mode = mock_mode
        self.fixture_path = fixture_path
        self._mock_bytes: bytes | None = None

    @with_api_retry("tts")
    def _real_synth(
        self, text: str, voice: str, speaking_rate: float
    ) -> bytes:
        """Synthesize via edge-tts → 48kHz mono WAV bytes.

        Token-bucket gate runs before the call so retries don't bypass
        the per-second rate cap (D-24).
        """
        _tts_bucket.take()
        rate = _speaking_rate_to_edge_rate(speaking_rate)

        # Atomic temp file for MP3, deleted in finally
        tf = tempfile.NamedTemporaryFile(suffix=".mp3", delete=False)
        tf.close()
        mp3_path = Path(tf.name)
        try:
            asyncio.run(_edge_synth_to_mp3(text, voice, rate, mp3_path))
            if not mp3_path.exists() or mp3_path.stat().st_size == 0:
                raise RuntimeError(
                    f"edge-tts produced empty mp3 (voice={voice}, "
                    f"rate={rate}, len={len(text)})"
                )
            return _mp3_to_wav_48k_mono(mp3_path)
        finally:
            mp3_path.unlink(missing_ok=True)

    def synthesize_scene(
        self,
        *,
        text: str,
        voice: str = "en-US-AndrewNeural",  # D-44 (post-pivot): mature male narrator
        speaking_rate: float = 0.93,  # D-45: ~140 wpm
        video_slug: str = "",
        scene_idx: int = 0,
    ) -> bytes:
        """Synthesize one scene's narration. Returns 48kHz mono LINEAR16 WAV bytes.

        Mock mode returns the silent 5-second fixture WAV (cached on instance).
        Real mode caches by (text, voice, speaking_rate); on miss calls
        edge-tts, converts MP3→WAV, logs char count, stores in cache.
        """
        if self.mock_mode:
            if self._mock_bytes is None:
                self._mock_bytes = self.fixture_path.read_bytes()
            return self._mock_bytes

        if len(text) > _TTS_PER_SCENE_CHAR_CAP:
            raise ValueError(
                f"Scene {scene_idx} text is {len(text)} chars; exceeds "
                f"per-scene safety cap ({_TTS_PER_SCENE_CHAR_CAP})"
            )

        cache = get_cache()
        key = cache_key_tts(text, voice, speaking_rate)
        if key in cache:
            log_call(
                model=f"edge-tts:{voice}",
                stage="tts",
                video_slug=video_slug,
                chars=len(text),
                success=True,
                cached=True,
            )
            return cache[key]

        wav_bytes = self._real_synth(text, voice, speaking_rate)
        cache.set(key, wav_bytes, expire=30 * 86400)
        log_call(
            model=f"edge-tts:{voice}",
            stage="tts",
            video_slug=video_slug,
            chars=len(text),
            success=True,
        )
        return wav_bytes
