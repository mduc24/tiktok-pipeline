"""Unit tests for ImageFetcher (pipeline/assets.py).

All tests mock network calls — no live HTTP.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from pipeline.assets import ImageFetcher
from pipeline.cache import CacheManager
from pipeline.config import AppConfig, NicheConfig
from pipeline.models import Slide


# ---------------------------------------------------------------------------
# Helpers / fixtures
# ---------------------------------------------------------------------------

def _make_cache(cached_bytes: bytes | None = None) -> CacheManager:
    """Return a mock CacheManager."""
    cache = MagicMock(spec=CacheManager)
    cache.get.return_value = cached_bytes
    cache.set.return_value = None
    return cache


def _make_slide(index: int = 0, text: str = "test slide text") -> Slide:
    return Slide(index=index, text=text)


def _make_niche_config(image_source: str, style_prefix: str = "xianxia fantasy art,") -> NicheConfig:
    return NicheConfig(
        style_prefix=style_prefix,
        voice="vi-VN-NamMinhNeural",
        image_source=image_source,
    )


def _pexels_response(photo_ids: list[int]) -> dict:
    return {
        "photos": [
            {"id": pid, "src": {"large2x": f"https://images.pexels.com/photos/{pid}/large2x.jpg"}}
            for pid in photo_ids
        ]
    }


# ---------------------------------------------------------------------------
# Test 1: selfhelp routes to Pexels endpoint
# ---------------------------------------------------------------------------

async def test_selfhelp_uses_pexels():
    """fetch_for_slide with image_source='pexels' calls api.pexels.com/v1/search."""
    cache = _make_cache(cached_bytes=None)
    fetcher = ImageFetcher(cache=cache)

    image_bytes = b"pexels-image-bytes"
    photo_id = 12345

    # Mock the httpx client
    search_response = MagicMock()
    search_response.raise_for_status = MagicMock()
    search_response.json.return_value = _pexels_response([photo_id])

    download_response = MagicMock()
    download_response.raise_for_status = MagicMock()
    download_response.content = image_bytes

    client = AsyncMock(spec=httpx.AsyncClient)
    client.get = AsyncMock(side_effect=[search_response, download_response])

    niche_cfg = _make_niche_config("pexels")

    with patch.dict(
        "pipeline.config.AppConfig.__dict__",
        {},
        clear=False,
    ):
        AppConfig.pexels_api_key = "test-pexels-key"
        AppConfig.niches = {"selfhelp": niche_cfg}

        pool = await fetcher.fetch_pexels_pool(query="motivational", client=client)
        result = await fetcher.fetch_for_slide(
            slide=_make_slide(),
            niche="selfhelp",
            used_ids=set(),
            client=client,
            pexels_pool=pool,
        )

    # Verify Pexels search was called
    calls = client.get.call_args_list
    search_call = calls[0]
    assert "api.pexels.com" in str(search_call)
    assert result == image_bytes


# ---------------------------------------------------------------------------
# Test 2: Pexels uses large2x URL
# ---------------------------------------------------------------------------

async def test_pexels_uses_large2x():
    """Download URL for Pexels comes from photo['src']['large2x']."""
    cache = _make_cache(cached_bytes=None)
    fetcher = ImageFetcher(cache=cache)

    photo_id = 7845335
    large2x_url = f"https://images.pexels.com/photos/{photo_id}/large2x.jpg?fit=crop"

    search_response = MagicMock()
    search_response.raise_for_status = MagicMock()
    search_response.json.return_value = {
        "photos": [{"id": photo_id, "src": {"large2x": large2x_url}}]
    }

    download_response = MagicMock()
    download_response.raise_for_status = MagicMock()
    download_response.content = b"bytes"

    client = AsyncMock(spec=httpx.AsyncClient)
    client.get = AsyncMock(side_effect=[search_response, download_response])

    AppConfig.pexels_api_key = "test-key"
    AppConfig.niches = {"selfhelp": _make_niche_config("pexels")}

    pool = await fetcher.fetch_pexels_pool(query="test", client=client)
    await fetcher.fetch_for_slide(
        slide=_make_slide(), niche="selfhelp", used_ids=set(), client=client, pexels_pool=pool
    )

    # The second GET (download) must use the large2x URL
    download_call = client.get.call_args_list[1]
    assert large2x_url in str(download_call)


# ---------------------------------------------------------------------------
# Test 3: Pollinations prompt starts with style_prefix
# ---------------------------------------------------------------------------

async def test_pollinations_prompt_includes_style_prefix():
    """Prompt sent to Pollinations starts with NicheConfig.style_prefix."""
    cache = _make_cache(cached_bytes=None)
    fetcher = ImageFetcher(cache=cache)

    image_bytes = b"pollinations-image"
    response = MagicMock()
    response.raise_for_status = MagicMock()
    response.content = image_bytes

    client = AsyncMock(spec=httpx.AsyncClient)
    client.get = AsyncMock(return_value=response)

    style_prefix = "xianxia fantasy art,"
    niche_cfg = _make_niche_config("pollinations", style_prefix=style_prefix)
    AppConfig.pollinations_api_key = "test-poll-key"
    AppConfig.niches = {"tien_hiep": niche_cfg}

    slide = _make_slide(text="ancient warrior")
    result = await fetcher.fetch_for_slide(
        slide=slide, niche="tien_hiep", used_ids=set(), client=client
    )

    # The URL sent to gen.pollinations.ai must contain URL-encoded style_prefix
    call_url = str(client.get.call_args_list[0])
    assert "xianxia" in call_url or "xianxia%20fantasy" in call_url or "xianxia+fantasy" in call_url
    assert result == image_bytes


# ---------------------------------------------------------------------------
# Test 4: Pollinations uses new gen.pollinations.ai URL (not image.pollinations.ai)
# ---------------------------------------------------------------------------

async def test_pollinations_uses_new_api():
    """URL sent to Pollinations must contain gen.pollinations.ai."""
    cache = _make_cache(cached_bytes=None)
    fetcher = ImageFetcher(cache=cache)

    response = MagicMock()
    response.raise_for_status = MagicMock()
    response.content = b"img"

    client = AsyncMock(spec=httpx.AsyncClient)
    client.get = AsyncMock(return_value=response)

    AppConfig.pollinations_api_key = "test-key"
    AppConfig.niches = {"tien_hiep": _make_niche_config("pollinations")}

    await fetcher.fetch_for_slide(
        slide=_make_slide(), niche="tien_hiep", used_ids=set(), client=client
    )

    call_url = str(client.get.call_args_list[0])
    assert "gen.pollinations.ai" in call_url
    assert "image.pollinations.ai" not in call_url


# ---------------------------------------------------------------------------
# Test 5: No Pollinations API key → return None, no network call
# ---------------------------------------------------------------------------

async def test_pollinations_fallback_when_no_key():
    """When POLLINATIONS_API_KEY is None, returns None immediately without calling httpx."""
    cache = _make_cache(cached_bytes=None)
    fetcher = ImageFetcher(cache=cache)

    client = AsyncMock(spec=httpx.AsyncClient)
    client.get = AsyncMock()

    AppConfig.pollinations_api_key = None
    AppConfig.niches = {"tien_hiep": _make_niche_config("pollinations")}

    result = await fetcher.fetch_for_slide(
        slide=_make_slide(), niche="tien_hiep", used_ids=set(), client=client
    )

    assert result is None
    client.get.assert_not_called()


# ---------------------------------------------------------------------------
# Test 6: Fallback path is assets/fallbacks/{niche}.png
# ---------------------------------------------------------------------------

def test_fallback_path():
    """get_fallback_path('selfhelp') returns path ending in assets/fallbacks/selfhelp.png."""
    cache = _make_cache()
    fetcher = ImageFetcher(cache=cache)
    AppConfig.assets_dir = Path("/tmp/project/assets")

    path = fetcher.get_fallback_path("selfhelp")

    assert path == Path("/tmp/project/assets/fallbacks/selfhelp.png")


# ---------------------------------------------------------------------------
# Test 7: Retry 3 times on TimeoutException, then return None
# ---------------------------------------------------------------------------

async def test_retry_three_times():
    """When httpx raises TimeoutException 3 times, returns None; GET called exactly 3 times."""
    cache = _make_cache(cached_bytes=None)
    fetcher = ImageFetcher(cache=cache)

    client = AsyncMock(spec=httpx.AsyncClient)
    client.get = AsyncMock(side_effect=httpx.TimeoutException("timeout"))

    AppConfig.pollinations_api_key = "test-key"
    AppConfig.niches = {"tien_hiep": _make_niche_config("pollinations")}

    with patch("pipeline.assets.asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        result = await fetcher.fetch_for_slide(
            slide=_make_slide(), niche="tien_hiep", used_ids=set(), client=client
        )

    assert result is None
    assert client.get.call_count == 3
    # asyncio.sleep called twice (between attempts 1→2 and 2→3)
    assert mock_sleep.call_count == 2


# ---------------------------------------------------------------------------
# Test 8: Cache hit skips network call
# ---------------------------------------------------------------------------

async def test_cache_hit_skips_network():
    """When CacheManager.get returns bytes, httpx client is never called."""
    cached = b"cached-image-data"
    cache = _make_cache(cached_bytes=cached)
    fetcher = ImageFetcher(cache=cache)

    client = AsyncMock(spec=httpx.AsyncClient)
    client.get = AsyncMock()

    AppConfig.pollinations_api_key = "test-key"
    AppConfig.niches = {"tien_hiep": _make_niche_config("pollinations")}

    result = await fetcher.fetch_for_slide(
        slide=_make_slide(), niche="tien_hiep", used_ids=set(), client=client
    )

    assert result == cached
    client.get.assert_not_called()


# ---------------------------------------------------------------------------
# Test 9: Pool deduplication — two slides get different photo IDs
# ---------------------------------------------------------------------------

async def test_pexels_deduplication():
    """Two slides using the pool receive different photo IDs."""
    cache = _make_cache(cached_bytes=None)
    fetcher = ImageFetcher(cache=cache)

    photo_ids = [101, 202, 303]
    search_response = MagicMock()
    search_response.raise_for_status = MagicMock()
    search_response.json.return_value = _pexels_response(photo_ids)

    download_response_1 = MagicMock()
    download_response_1.raise_for_status = MagicMock()
    download_response_1.content = b"img1"

    download_response_2 = MagicMock()
    download_response_2.raise_for_status = MagicMock()
    download_response_2.content = b"img2"

    client = AsyncMock(spec=httpx.AsyncClient)
    # search, download1, download2
    client.get = AsyncMock(side_effect=[search_response, download_response_1, download_response_2])

    AppConfig.pexels_api_key = "test-key"
    AppConfig.niches = {"selfhelp": _make_niche_config("pexels")}

    pool = await fetcher.fetch_pexels_pool(query="motivational", client=client)

    used_ids: set[int] = set()
    slide1 = _make_slide(index=0, text="slide one")
    slide2 = _make_slide(index=1, text="slide two")

    await fetcher.fetch_for_slide(
        slide=slide1, niche="selfhelp", used_ids=used_ids, client=client, pexels_pool=pool
    )
    await fetcher.fetch_for_slide(
        slide=slide2, niche="selfhelp", used_ids=used_ids, client=client, pexels_pool=pool
    )

    # used_ids should have 2 distinct IDs after both calls
    assert len(used_ids) == 2
