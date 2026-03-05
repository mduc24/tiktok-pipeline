"""AudioGen: Vietnamese TTS via edge-tts with voice routing, SHA-256 cache, and exponential backoff."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from pathlib import Path

import edge_tts

from pipeline.cache import CacheManager
from pipeline.config import AppConfig

logger = logging.getLogger(__name__)

# Exponential backoff delays (seconds) matching assets.py pattern across phase.
BACKOFF_DELAYS = [1.0, 2.0, 4.0]


def _audio_cache_key(text: str, voice: str) -> str:
    """
    Return SHA-256 hex digest of the (text, voice) pair.

    Voice MUST be included in the key — same text with different voices
    must produce different cache entries.
    """
    payload = json.dumps({"text": text, "voice": voice}, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


class AudioGen:
    """
    Generate Vietnamese voiceover audio via edge-tts.

    Voice is resolved from AppConfig.niches[niche].voice — configured in niches.yaml.
    Results are cached by (text, voice) SHA-256 key so repeat runs skip TTS.
    Implements exponential backoff retry (up to 3 attempts) on TTS failure.

    generate() is ``async def`` throughout — never calls asyncio.run() internally,
    making it safe to await inside Gradio event handlers.
    """

    def __init__(self, cache: CacheManager) -> None:
        self._cache = cache

    async def generate(self, text: str, niche: str, output_path: Path) -> None:
        """
        Generate audio for *text* using the voice configured for *niche*.

        On cache hit: write cached bytes directly to *output_path* (no TTS call).
        On cache miss: call edge-tts, write to *output_path*, store result in cache.
        On all 3 TTS failures: log error and return None — caller decides on skip.

        Args:
            text: The Vietnamese text to convert to speech.
            niche: Must be a key in AppConfig.niches (e.g. "tien_hiep").
            output_path: Destination path for the MP3 file.

        Returns:
            None on success or after retry exhaustion.

        Raises:
            KeyError: If *niche* is not found in AppConfig.niches.
        """
        # 1. Resolve voice for this niche.
        if niche not in AppConfig.niches:
            raise KeyError(
                f"Unknown niche '{niche}'. Available niches: {list(AppConfig.niches.keys())}. "
                f"Check niches.yaml at the project root."
            )
        voice = AppConfig.niches[niche].voice

        # 2. Compute cache key — must include voice to avoid cross-voice collisions.
        key = _audio_cache_key(text, voice)

        # 3. Cache check — return early if we have a hit.
        cached = self._cache.get(key)
        if cached is not None:
            output_path.write_bytes(cached)
            logger.debug("Cache hit for niche=%s, writing %d bytes to %s", niche, len(cached), output_path)
            return

        # 4. TTS with exponential backoff retry.
        for attempt, delay in enumerate(BACKOFF_DELAYS, start=1):
            try:
                communicate = edge_tts.Communicate(text, voice)
                await communicate.save(str(output_path))
                audio_bytes = output_path.read_bytes()
                self._cache.set(key, audio_bytes)
                logger.debug(
                    "TTS success on attempt %d for niche=%s (%d bytes)", attempt, niche, len(audio_bytes)
                )
                return
            except Exception as exc:
                logger.warning(
                    "TTS attempt %d/%d failed for niche=%s: %s — retrying in %.1fs",
                    attempt, len(BACKOFF_DELAYS), niche, exc, delay,
                )
                await asyncio.sleep(delay)

        # 5. All retries exhausted.
        logger.error(
            "TTS failed after %d attempts for niche=%s. Returning None — caller should skip this slide.",
            len(BACKOFF_DELAYS), niche,
        )
        return None
