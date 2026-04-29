"""google-cloud-texttospeech wrapper Neural2-J 48kHz with mock_mode + cache + retry.

Wraps `google.cloud.texttospeech_v1.TextToSpeechClient` for per-scene synthesis:
- `synthesize_scene(text, voice, speaking_rate)` returns LINEAR16 WAV bytes
- voice defaults to `en-US-Neural2-J` (D-44, TTS-01)
- audio defaults to 48000 Hz (D-48, TTS-05) — note: LINEAR16 is mono;
  the render stage promotes to stereo via FFmpeg `-ac 2`
- per-scene retry via `with_api_retry("tts")` (TTS-06)
- 4500-char safety limit (G16; TTS API caps at 5000 bytes per request)

Mock mode (D-74, D-76) returns the bytes of `tests/fixtures/silent_5s_48k_stereo.wav`
read once and cached on the instance.

See:
- CONTEXT.md D-44..D-49 (Neural2-J / per-scene / 48kHz / SSML / duration probe)
- RESEARCH.md §1.2 (TTS MWE) + G6, G7, G16, G20
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from src.infra.cache import cache_key_tts, get_cache
from src.infra.quota_log import log_call
from src.infra.retry import TokenBucket, with_api_retry


# D-24: TTS rate limiter — 5 requests / second
_tts_bucket = TokenBucket(rate_per_sec=5.0, capacity=5)

_DEFAULT_FIXTURE = Path("tests/fixtures/silent_5s_48k_stereo.wav")

# G16 mitigation: cap at 4500 chars to leave headroom under the 5000-byte
# cap (TTS API rejects on byte-count, not char-count, so non-ASCII text
# can hit the limit earlier; we use char-count as a conservative proxy).
_TTS_PER_SCENE_CHAR_CAP = 4500


class TTSClient:
    """Wrapper around `texttospeech_v1.TextToSpeechClient` with mock + cache + retry."""

    def __init__(
        self,
        *,
        mock_mode: bool = False,
        fixture_path: Path = _DEFAULT_FIXTURE,
    ) -> None:
        self.mock_mode = mock_mode
        self.fixture_path = fixture_path
        self._real: Any = None
        self._mock_bytes: bytes | None = None

    def _get_real(self) -> Any:
        """Lazily construct the real `TextToSpeechClient`.

        Auth comes from `GOOGLE_APPLICATION_CREDENTIALS` (RESEARCH.md §1.2).
        """
        if self._real is None:
            from google.cloud import texttospeech_v1 as tts

            self._real = tts.TextToSpeechClient()
        return self._real

    @with_api_retry("tts")
    def _real_synth(self, ssml: str, voice: str, speaking_rate: float) -> Any:
        """Real `synthesize_speech` call. Returns the response object.

        Token-bucket gate runs before the API call so retries don't bypass
        the per-second rate cap (D-24).
        """
        from google.cloud import texttospeech_v1 as tts

        _tts_bucket.take()
        return self._get_real().synthesize_speech(
            input=tts.SynthesisInput(ssml=ssml),
            voice=tts.VoiceSelectionParams(
                language_code="en-US",
                name=voice,
            ),
            audio_config=tts.AudioConfig(
                audio_encoding=tts.AudioEncoding.LINEAR16,
                sample_rate_hertz=48000,  # D-48, TTS-05
                speaking_rate=speaking_rate,
            ),
        )

    def synthesize_scene(
        self,
        *,
        text: str,
        voice: str = "en-US-Neural2-J",  # D-44, TTS-01
        speaking_rate: float = 0.93,  # D-45
        video_slug: str = "",
        scene_idx: int = 0,
    ) -> bytes:
        """Synthesize one scene's narration. Returns LINEAR16 WAV bytes.

        Mock mode returns the silent 5-second fixture WAV (cached on instance).
        Real mode caches by (text, voice, speaking_rate); on miss calls the
        API, logs char count to quota_log, stores in cache.
        """
        if self.mock_mode:
            if self._mock_bytes is None:
                self._mock_bytes = self.fixture_path.read_bytes()
            return self._mock_bytes

        if len(text) > _TTS_PER_SCENE_CHAR_CAP:
            raise ValueError(
                f"Scene {scene_idx} text is {len(text)} chars; exceeds "
                f"TTS per-request cap (G16 / 5000-byte limit)"
            )

        cache = get_cache()
        key = cache_key_tts(text, voice, speaking_rate)
        if key in cache:
            log_call(
                model="tts-neural2-J",
                stage="tts",
                video_slug=video_slug,
                chars=len(text),
                success=True,
                cached=True,
            )
            return cache[key]

        # SSML wrap (D-47) — escape XML-unsafe characters in user content
        ssml = f"<speak>{xml_escape(text)}</speak>"
        response = self._real_synth(ssml, voice, speaking_rate)
        audio = response.audio_content
        cache.set(key, audio, expire=30 * 86400)
        log_call(
            model="tts-neural2-J",
            stage="tts",
            video_slug=video_slug,
            chars=len(text),
            success=True,
        )
        return audio
