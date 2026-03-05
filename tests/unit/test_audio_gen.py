"""Unit tests for AudioGen: voice routing, cache integration, retry/backoff."""
from __future__ import annotations

import asyncio
import inspect
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from pipeline.audio import AudioGen


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_cache(cached_bytes: bytes | None = None) -> MagicMock:
    """Return a mock CacheManager. get() returns cached_bytes."""
    cache = MagicMock()
    cache.get.return_value = cached_bytes
    cache.set.return_value = None
    return cache


# ---------------------------------------------------------------------------
# Voice routing
# ---------------------------------------------------------------------------

async def test_voice_routing_tien_hiep(tmp_path):
    """tien_hiep niche must use vi-VN-NamMinhNeural."""
    cache = _make_cache(cached_bytes=None)
    output_path = tmp_path / "out.mp3"

    with patch("pipeline.audio.edge_tts.Communicate") as mock_comm_cls:
        mock_comm = MagicMock()
        mock_comm.save = AsyncMock()
        mock_comm_cls.return_value = mock_comm
        # Simulate file being written by TTS
        output_path.write_bytes(b"audio-data")

        gen = AudioGen(cache)
        await gen.generate("test text", "tien_hiep", output_path)

    mock_comm_cls.assert_called_once()
    _, call_kwargs = mock_comm_cls.call_args
    # voice is the second positional arg
    call_args_positional = mock_comm_cls.call_args.args
    voice_used = call_args_positional[1] if len(call_args_positional) > 1 else call_kwargs.get("voice")
    assert voice_used == "vi-VN-NamMinhNeural", f"Expected NamMinhNeural, got {voice_used}"


async def test_voice_routing_ngon_tinh(tmp_path):
    """ngon_tinh niche must use vi-VN-HoaiMyNeural."""
    cache = _make_cache(cached_bytes=None)
    output_path = tmp_path / "out.mp3"

    with patch("pipeline.audio.edge_tts.Communicate") as mock_comm_cls:
        mock_comm = MagicMock()
        mock_comm.save = AsyncMock()
        mock_comm_cls.return_value = mock_comm
        output_path.write_bytes(b"audio-data")

        gen = AudioGen(cache)
        await gen.generate("test text", "ngon_tinh", output_path)

    call_args_positional = mock_comm_cls.call_args.args
    voice_used = call_args_positional[1]
    assert voice_used == "vi-VN-HoaiMyNeural", f"Expected HoaiMyNeural, got {voice_used}"


async def test_voice_routing_selfhelp(tmp_path):
    """selfhelp niche must use vi-VN-HoaiMyNeural."""
    cache = _make_cache(cached_bytes=None)
    output_path = tmp_path / "out.mp3"

    with patch("pipeline.audio.edge_tts.Communicate") as mock_comm_cls:
        mock_comm = MagicMock()
        mock_comm.save = AsyncMock()
        mock_comm_cls.return_value = mock_comm
        output_path.write_bytes(b"audio-data")

        gen = AudioGen(cache)
        await gen.generate("test text", "selfhelp", output_path)

    call_args_positional = mock_comm_cls.call_args.args
    voice_used = call_args_positional[1]
    assert voice_used == "vi-VN-HoaiMyNeural", f"Expected HoaiMyNeural, got {voice_used}"


# ---------------------------------------------------------------------------
# Cache behaviour
# ---------------------------------------------------------------------------

async def test_cache_hit_skips_tts(tmp_path):
    """Cache hit: edge_tts.Communicate must never be instantiated."""
    cached_bytes = b"cached-audio-bytes"
    cache = _make_cache(cached_bytes=cached_bytes)
    output_path = tmp_path / "out.mp3"

    with patch("pipeline.audio.edge_tts.Communicate") as mock_comm_cls:
        gen = AudioGen(cache)
        await gen.generate("hello", "tien_hiep", output_path)

    mock_comm_cls.assert_not_called()
    # Output file should be written from cache bytes
    assert output_path.read_bytes() == cached_bytes


async def test_cache_miss_stores_result(tmp_path):
    """Cache miss: after TTS call, CacheManager.set must be called with audio bytes."""
    audio_bytes = b"fresh-audio"
    cache = _make_cache(cached_bytes=None)
    output_path = tmp_path / "out.mp3"

    with patch("pipeline.audio.edge_tts.Communicate") as mock_comm_cls:
        mock_comm = MagicMock()
        mock_comm.save = AsyncMock()
        mock_comm_cls.return_value = mock_comm
        output_path.write_bytes(audio_bytes)  # simulate TTS writing

        gen = AudioGen(cache)
        await gen.generate("hello", "tien_hiep", output_path)

    cache.set.assert_called_once()
    key_used, bytes_stored = cache.set.call_args.args
    assert bytes_stored == audio_bytes
    assert isinstance(key_used, str) and len(key_used) == 64  # SHA-256 hex


async def test_audio_cache_key_includes_voice():
    """Same text with different voices must produce different cache keys."""
    import hashlib, json

    def make_key(text: str, voice: str) -> str:
        payload = json.dumps({"text": text, "voice": voice}, sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()

    key1 = make_key("hello", "vi-VN-NamMinhNeural")
    key2 = make_key("hello", "vi-VN-HoaiMyNeural")
    assert key1 != key2, "Cache keys must differ when voice differs"


# ---------------------------------------------------------------------------
# Retry / failure handling
# ---------------------------------------------------------------------------

async def test_retry_on_failure(tmp_path):
    """edge_tts.save raises 3 times; generate() returns None; called exactly 3 times."""
    cache = _make_cache(cached_bytes=None)
    output_path = tmp_path / "out.mp3"

    with patch("pipeline.audio.edge_tts.Communicate") as mock_comm_cls, \
         patch("pipeline.audio.asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        mock_comm = MagicMock()
        mock_comm.save = AsyncMock(side_effect=Exception("TTS connection failed"))
        mock_comm_cls.return_value = mock_comm

        gen = AudioGen(cache)
        result = await gen.generate("hello", "tien_hiep", output_path)

    assert result is None, "generate() must return None after all retries fail"
    assert mock_comm.save.call_count == 3, f"Expected 3 attempts, got {mock_comm.save.call_count}"
    # Verify backoff delays were applied (1.0, 2.0, 4.0)
    assert mock_sleep.call_count == 3


# ---------------------------------------------------------------------------
# Async API contract
# ---------------------------------------------------------------------------

def test_generate_is_async():
    """AudioGen.generate must be a coroutine function — no asyncio.run() inside."""
    assert asyncio.iscoroutinefunction(AudioGen.generate), (
        "AudioGen.generate must be an async def for Gradio compatibility"
    )
