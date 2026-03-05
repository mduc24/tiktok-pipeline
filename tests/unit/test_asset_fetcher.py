"""Unit tests for AssetFetcher (pipeline/assets.py).

All tests mock ImageFetcher.fetch_for_slide and AudioGen.generate.
No live HTTP or TTS calls.
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch, call

import pytest

from pipeline.assets import AssetFetcher, ImageFetcher
from pipeline.audio import AudioGen
from pipeline.models import Slide, SlideAssets


# ---------------------------------------------------------------------------
# Helpers / fixtures
# ---------------------------------------------------------------------------

def _make_slide(index: int, text: str = "slide text") -> Slide:
    return Slide(index=index, text=text)


def _make_image_fetcher(return_bytes: bytes | None = b"img-bytes") -> ImageFetcher:
    """Return a mock ImageFetcher."""
    fetcher = MagicMock(spec=ImageFetcher)
    fetcher.fetch_for_slide = AsyncMock(return_value=return_bytes)
    fetcher.get_fallback_path = MagicMock(return_value=Path("/tmp/fallback.png"))
    fetcher.fetch_pexels_pool = AsyncMock(return_value=[])
    return fetcher


def _make_audio_gen() -> AudioGen:
    """Return a mock AudioGen."""
    gen = MagicMock(spec=AudioGen)
    gen.generate = AsyncMock(return_value=None)
    return gen


def _make_asset_fetcher(
    image_fetcher=None,
    audio_gen=None,
) -> AssetFetcher:
    return AssetFetcher(
        image_fetcher=image_fetcher or _make_image_fetcher(),
        audio_gen=audio_gen or _make_audio_gen(),
    )


# ---------------------------------------------------------------------------
# Test 1: Music path resolved for existing file
# ---------------------------------------------------------------------------

async def test_music_path_resolved(tmp_path):
    """fetch_all() returns Path to assets/music/selfhelp.mp3 as second tuple element."""
    from pipeline.config import AppConfig

    # Create the music file in a temp assets dir
    music_dir = tmp_path / "music"
    music_dir.mkdir()
    music_file = music_dir / "selfhelp.mp3"
    music_file.write_bytes(b"music-data")

    original_assets_dir = AppConfig.assets_dir
    AppConfig.assets_dir = tmp_path

    # selfhelp uses pexels — need to configure niche
    from pipeline.config import NicheConfig
    original_niches = AppConfig.niches
    AppConfig.niches = {
        "selfhelp": NicheConfig(
            style_prefix="cinematic motivational,",
            voice="vi-VN-HoaiMyNeural",
            image_source="pexels",
        )
    }

    image_fetcher = _make_image_fetcher(return_bytes=b"img")
    audio_gen = _make_audio_gen()
    fetcher = AssetFetcher(image_fetcher=image_fetcher, audio_gen=audio_gen)

    # Patch write_bytes on paths so no real disk writes needed
    slides = [_make_slide(0)]
    with patch.object(Path, "write_bytes", return_value=None):
        assets, music_path = await fetcher.fetch_all(
            slides=slides,
            niche="selfhelp",
            job_id="job-001",
            output_dir=tmp_path / "output",
        )

    assert music_path == music_file

    AppConfig.assets_dir = original_assets_dir
    AppConfig.niches = original_niches


# ---------------------------------------------------------------------------
# Test 2: Missing music file → returns None, no crash
# ---------------------------------------------------------------------------

async def test_music_missing_returns_none(tmp_path):
    """When assets/music/tien_hiep.mp3 does not exist, returns None (no raise)."""
    from pipeline.config import AppConfig, NicheConfig

    # assets_dir has no music subdirectory
    original_assets_dir = AppConfig.assets_dir
    AppConfig.assets_dir = tmp_path  # empty dir — no music/tien_hiep.mp3

    original_niches = AppConfig.niches
    AppConfig.niches = {
        "tien_hiep": NicheConfig(
            style_prefix="xianxia fantasy art,",
            voice="vi-VN-NamMinhNeural",
            image_source="pollinations",
        )
    }

    image_fetcher = _make_image_fetcher(return_bytes=b"img")
    audio_gen = _make_audio_gen()
    fetcher = AssetFetcher(image_fetcher=image_fetcher, audio_gen=audio_gen)

    slides = [_make_slide(0)]
    with patch.object(Path, "write_bytes", return_value=None):
        assets, music_path = await fetcher.fetch_all(
            slides=slides,
            niche="tien_hiep",
            job_id="job-002",
            output_dir=tmp_path / "output",
        )

    assert music_path is None

    AppConfig.assets_dir = original_assets_dir
    AppConfig.niches = original_niches


# ---------------------------------------------------------------------------
# Test 3: One slide failure does not cancel others
# ---------------------------------------------------------------------------

async def test_one_slide_failure_does_not_cancel_others(tmp_path):
    """4 slides, first slide fetch raises; other 3 succeed; result list has 3 SlideAssets.

    Uses 4 slides so 1 failure = 25% which is below the 30% PipelineError threshold.
    This test verifies per-slide exception isolation, not threshold behavior.
    """
    from pipeline.config import AppConfig, NicheConfig

    original_niches = AppConfig.niches
    AppConfig.niches = {
        "selfhelp": NicheConfig(
            style_prefix="cinematic motivational,",
            voice="vi-VN-HoaiMyNeural",
            image_source="pexels",
        )
    }
    original_assets_dir = AppConfig.assets_dir
    AppConfig.assets_dir = tmp_path

    # First slide raises, remaining 3 succeed (1/4 = 25% < 30% threshold)
    image_fetcher = MagicMock(spec=ImageFetcher)
    image_fetcher.fetch_pexels_pool = AsyncMock(return_value=[])
    image_fetcher.fetch_for_slide = AsyncMock(
        side_effect=[Exception("network error"), b"img2", b"img3", b"img4"]
    )
    image_fetcher.get_fallback_path = MagicMock(return_value=Path(tmp_path / "fallback.png"))

    audio_gen = _make_audio_gen()
    fetcher = AssetFetcher(image_fetcher=image_fetcher, audio_gen=audio_gen)

    slides = [_make_slide(0), _make_slide(1), _make_slide(2), _make_slide(3)]
    with patch.object(Path, "write_bytes", return_value=None):
        assets, _ = await fetcher.fetch_all(
            slides=slides,
            niche="selfhelp",
            job_id="job-003",
            output_dir=tmp_path / "output",
        )

    assert len(assets) == 3
    assert all(isinstance(a, SlideAssets) for a in assets)

    AppConfig.niches = original_niches
    AppConfig.assets_dir = original_assets_dir


# ---------------------------------------------------------------------------
# Test 4: >30% failure raises PipelineError
# ---------------------------------------------------------------------------

async def test_30pct_failure_raises(tmp_path):
    """10 slides, 4 fail (40% > 30%); raises PipelineError with slide counts in message."""
    from pipeline.config import AppConfig, NicheConfig
    from pipeline.assets import PipelineError

    original_niches = AppConfig.niches
    AppConfig.niches = {
        "selfhelp": NicheConfig(
            style_prefix="cinematic motivational,",
            voice="vi-VN-HoaiMyNeural",
            image_source="pexels",
        )
    }
    original_assets_dir = AppConfig.assets_dir
    AppConfig.assets_dir = tmp_path

    # 4 failures, 6 successes (indices 0..9)
    side_effects = [Exception("fail")] * 4 + [b"img"] * 6
    image_fetcher = MagicMock(spec=ImageFetcher)
    image_fetcher.fetch_pexels_pool = AsyncMock(return_value=[])
    image_fetcher.fetch_for_slide = AsyncMock(side_effect=side_effects)
    image_fetcher.get_fallback_path = MagicMock(return_value=Path(tmp_path / "fallback.png"))

    audio_gen = _make_audio_gen()
    fetcher = AssetFetcher(image_fetcher=image_fetcher, audio_gen=audio_gen)

    slides = [_make_slide(i) for i in range(10)]
    with patch.object(Path, "write_bytes", return_value=None):
        with pytest.raises(PipelineError) as exc_info:
            await fetcher.fetch_all(
                slides=slides,
                niche="selfhelp",
                job_id="job-004",
                output_dir=tmp_path / "output",
            )

    assert "4" in str(exc_info.value)
    assert "10" in str(exc_info.value)

    AppConfig.niches = original_niches
    AppConfig.assets_dir = original_assets_dir


# ---------------------------------------------------------------------------
# Test 5: Exactly 30% failure does NOT raise
# ---------------------------------------------------------------------------

async def test_exactly_30pct_does_not_raise(tmp_path):
    """10 slides, 3 fail (30% = threshold, not >); must NOT raise PipelineError."""
    from pipeline.config import AppConfig, NicheConfig

    original_niches = AppConfig.niches
    AppConfig.niches = {
        "selfhelp": NicheConfig(
            style_prefix="cinematic motivational,",
            voice="vi-VN-HoaiMyNeural",
            image_source="pexels",
        )
    }
    original_assets_dir = AppConfig.assets_dir
    AppConfig.assets_dir = tmp_path

    side_effects = [Exception("fail")] * 3 + [b"img"] * 7
    image_fetcher = MagicMock(spec=ImageFetcher)
    image_fetcher.fetch_pexels_pool = AsyncMock(return_value=[])
    image_fetcher.fetch_for_slide = AsyncMock(side_effect=side_effects)
    image_fetcher.get_fallback_path = MagicMock(return_value=Path(tmp_path / "fallback.png"))

    audio_gen = _make_audio_gen()
    fetcher = AssetFetcher(image_fetcher=image_fetcher, audio_gen=audio_gen)

    slides = [_make_slide(i) for i in range(10)]
    with patch.object(Path, "write_bytes", return_value=None):
        # Should NOT raise
        assets, _ = await fetcher.fetch_all(
            slides=slides,
            niche="selfhelp",
            job_id="job-005",
            output_dir=tmp_path / "output",
        )

    assert len(assets) == 7

    AppConfig.niches = original_niches
    AppConfig.assets_dir = original_assets_dir


# ---------------------------------------------------------------------------
# Test 6: gather preserves input slide index order
# ---------------------------------------------------------------------------

async def test_gather_preserves_order(tmp_path):
    """Slides returned in same index order as input list (not arbitrary gather order)."""
    from pipeline.config import AppConfig, NicheConfig

    original_niches = AppConfig.niches
    AppConfig.niches = {
        "selfhelp": NicheConfig(
            style_prefix="cinematic motivational,",
            voice="vi-VN-HoaiMyNeural",
            image_source="pexels",
        )
    }
    original_assets_dir = AppConfig.assets_dir
    AppConfig.assets_dir = tmp_path

    image_fetcher = _make_image_fetcher(return_bytes=b"img")
    image_fetcher.fetch_pexels_pool = AsyncMock(return_value=[])
    audio_gen = _make_audio_gen()
    fetcher = AssetFetcher(image_fetcher=image_fetcher, audio_gen=audio_gen)

    # Provide slides in shuffled order to test sorting/ordering
    slides = [_make_slide(3), _make_slide(1), _make_slide(0), _make_slide(2)]
    with patch.object(Path, "write_bytes", return_value=None):
        assets, _ = await fetcher.fetch_all(
            slides=slides,
            niche="selfhelp",
            job_id="job-006",
            output_dir=tmp_path / "output",
        )

    assert len(assets) == 4
    indices = [a.slide_index for a in assets]
    assert indices == sorted(indices), f"Expected sorted indices, got {indices}"

    AppConfig.niches = original_niches
    AppConfig.assets_dir = original_assets_dir


# ---------------------------------------------------------------------------
# Test 7: Semaphore limits concurrency to max 4
# ---------------------------------------------------------------------------

async def test_semaphore_limits_concurrency(tmp_path):
    """Max concurrent _fetch_one calls never exceeds 4 (BoundedSemaphore(4))."""
    from pipeline.config import AppConfig, NicheConfig

    original_niches = AppConfig.niches
    AppConfig.niches = {
        "selfhelp": NicheConfig(
            style_prefix="cinematic motivational,",
            voice="vi-VN-HoaiMyNeural",
            image_source="pexels",
        )
    }
    original_assets_dir = AppConfig.assets_dir
    AppConfig.assets_dir = tmp_path

    concurrent_count = 0
    max_concurrent = 0
    call_event = asyncio.Event()

    async def slow_fetch_for_slide(*args, **kwargs):
        nonlocal concurrent_count, max_concurrent
        concurrent_count += 1
        max_concurrent = max(max_concurrent, concurrent_count)
        await asyncio.sleep(0)  # yield to event loop
        concurrent_count -= 1
        return b"img"

    image_fetcher = MagicMock(spec=ImageFetcher)
    image_fetcher.fetch_pexels_pool = AsyncMock(return_value=[])
    image_fetcher.fetch_for_slide = slow_fetch_for_slide
    image_fetcher.get_fallback_path = MagicMock(return_value=Path(tmp_path / "fallback.png"))

    audio_gen = _make_audio_gen()
    fetcher = AssetFetcher(image_fetcher=image_fetcher, audio_gen=audio_gen)

    # Run 8 slides — semaphore(4) should limit concurrency to max 4
    slides = [_make_slide(i) for i in range(8)]
    with patch.object(Path, "write_bytes", return_value=None):
        assets, _ = await fetcher.fetch_all(
            slides=slides,
            niche="selfhelp",
            job_id="job-007",
            output_dir=tmp_path / "output",
        )

    assert len(assets) == 8
    assert max_concurrent <= 4, f"Expected max 4 concurrent, got {max_concurrent}"

    AppConfig.niches = original_niches
    AppConfig.assets_dir = original_assets_dir


# ---------------------------------------------------------------------------
# Test 8: Successful results are SlideAssets instances
# ---------------------------------------------------------------------------

async def test_successful_result_is_slide_assets(tmp_path):
    """Returned objects are SlideAssets with slide_index, image_path, audio_path."""
    from pipeline.config import AppConfig, NicheConfig

    original_niches = AppConfig.niches
    AppConfig.niches = {
        "selfhelp": NicheConfig(
            style_prefix="cinematic motivational,",
            voice="vi-VN-HoaiMyNeural",
            image_source="pexels",
        )
    }
    original_assets_dir = AppConfig.assets_dir
    AppConfig.assets_dir = tmp_path

    image_fetcher = _make_image_fetcher(return_bytes=b"img-data")
    image_fetcher.fetch_pexels_pool = AsyncMock(return_value=[])
    audio_gen = _make_audio_gen()
    fetcher = AssetFetcher(image_fetcher=image_fetcher, audio_gen=audio_gen)

    slides = [_make_slide(0, "hello world")]
    output_dir = tmp_path / "output"
    with patch.object(Path, "write_bytes", return_value=None):
        assets, _ = await fetcher.fetch_all(
            slides=slides,
            niche="selfhelp",
            job_id="job-008",
            output_dir=output_dir,
        )

    assert len(assets) == 1
    asset = assets[0]
    assert isinstance(asset, SlideAssets)
    assert asset.slide_index == 0
    assert asset.image_path is not None
    assert asset.audio_path is not None

    AppConfig.niches = original_niches
    AppConfig.assets_dir = original_assets_dir
