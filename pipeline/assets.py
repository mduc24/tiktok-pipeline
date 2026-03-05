"""Image fetching for the pipeline: routes slides to Pexels or Pollinations.ai."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import urllib.parse
from pathlib import Path

import httpx

from pipeline.cache import CacheManager
from pipeline.config import AppConfig, require_key
from pipeline.models import Slide

logger = logging.getLogger(__name__)

# Exponential backoff delays (seconds) between retry attempts.
BACKOFF_DELAYS = [1.0, 2.0, 4.0]


def _image_cache_key(url: str, params: dict) -> str:
    """Return SHA-256 hex of the serialised request URL + params."""
    payload = json.dumps({"url": url, "params": params}, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


class ImageFetcher:
    """
    Routes per-slide image fetching to the appropriate provider.

    - image_source == "pexels"       → fetch from Pexels API (api.pexels.com)
    - image_source == "pollinations"  → generate via Pollinations.ai (gen.pollinations.ai)

    Caches all results by SHA-256 of the request URL + params to avoid
    redundant HTTP calls across pipeline runs.
    """

    def __init__(self, cache: CacheManager) -> None:
        self._cache = cache

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def fetch_pexels_pool(
        self,
        query: str,
        client: httpx.AsyncClient,
        per_page: int = 15,
    ) -> list[dict]:
        """
        Fetch a pool of Pexels photos for `query`.

        Returns list of photo dicts: [{"id": int, "src": {"large2x": url}}, ...].
        Caller stores and passes this pool to each fetch_for_slide() call.
        Requires PEXELS_API_KEY via require_key().
        """
        api_key = require_key("PEXELS_API_KEY", AppConfig.pexels_api_key)
        url = "https://api.pexels.com/v1/search"
        params = {"query": query, "per_page": per_page}
        response = await client.get(
            url,
            params=params,
            headers={"Authorization": api_key},
        )
        response.raise_for_status()
        data = response.json()
        return data.get("photos", [])

    async def fetch_for_slide(
        self,
        slide: Slide,
        niche: str,
        used_ids: set[int],
        client: httpx.AsyncClient,
        pexels_pool: list[dict] | None = None,
    ) -> bytes | None:
        """
        Return image bytes for a single slide, or None on permanent failure.

        Routes by NicheConfig.image_source ("pexels" or "pollinations").
        Updates `used_ids` in-place for Pexels pool deduplication.
        Cache is checked first; a hit bypasses all network activity.
        """
        niche_cfg = AppConfig.niches.get(niche)
        if niche_cfg is None:
            logger.error("Unknown niche: %s", niche)
            return None

        if niche_cfg.image_source == "pexels":
            return await self._fetch_from_pexels(
                slide=slide, niche_cfg=niche_cfg, used_ids=used_ids,
                client=client, pexels_pool=pexels_pool or [],
            )
        elif niche_cfg.image_source == "pollinations":
            return await self._fetch_from_pollinations(
                slide=slide, niche_cfg=niche_cfg, client=client
            )
        else:
            logger.error("Unknown image_source '%s' for niche '%s'", niche_cfg.image_source, niche)
            return None

    def get_fallback_path(self, niche: str) -> Path:
        """Return path to static fallback image for a niche."""
        return AppConfig.assets_dir / "fallbacks" / f"{niche}.png"

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _fetch_from_pexels(
        self,
        slide: Slide,
        niche_cfg,
        used_ids: set[int],
        client: httpx.AsyncClient,
        pexels_pool: list[dict],
    ) -> bytes | None:
        photo = self._pick_unused(pexels_pool, used_ids)
        if photo is None:
            logger.warning("Pexels pool exhausted; reusing from index 0")
            photo = pexels_pool[0] if pexels_pool else None
        if photo is None:
            logger.error("Pexels pool is empty; cannot fetch image")
            return None

        download_url: str = photo["src"]["large2x"]
        params: dict = {}
        cache_key = _image_cache_key(download_url, params)

        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        img_bytes = await self._http_get_with_retry(
            url=download_url, params=params, headers={}, client=client
        )
        if img_bytes is not None:
            self._cache.set(cache_key, img_bytes)
            used_ids.add(photo["id"])
        return img_bytes

    async def _fetch_from_pollinations(
        self,
        slide: Slide,
        niche_cfg,
        client: httpx.AsyncClient,
    ) -> bytes | None:
        """Generate image via Pollinations.ai; returns None if API key absent."""
        api_key = AppConfig.pollinations_api_key
        if not api_key:
            logger.warning("POLLINATIONS_API_KEY absent — skipping Pollinations fetch")
            return None

        prompt = f"{niche_cfg.style_prefix} {slide.text}"
        encoded_prompt = urllib.parse.quote(prompt)
        url = f"https://gen.pollinations.ai/image/{encoded_prompt}"
        params = {"width": 1080, "height": 1920, "model": "flux", "nologo": "true"}
        headers = {"Authorization": f"Bearer {api_key}"}

        cache_key = _image_cache_key(url, params)
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        img_bytes = await self._fetch_pollinations(
            url=url, params=params, headers=headers, client=client
        )
        if img_bytes is not None:
            self._cache.set(cache_key, img_bytes)
        return img_bytes

    async def _fetch_pollinations(
        self,
        url: str,
        params: dict,
        headers: dict,
        client: httpx.AsyncClient,
    ) -> bytes | None:
        """Call Pollinations with exponential backoff. Returns None after 3 failures."""
        for attempt, delay in enumerate(BACKOFF_DELAYS):
            try:
                response = await client.get(url, params=params, headers=headers)
                response.raise_for_status()
                return response.content
            except (httpx.HTTPError, httpx.TimeoutException) as exc:
                is_last = attempt == len(BACKOFF_DELAYS) - 1
                if is_last:
                    logger.error(
                        "Pollinations fetch failed after %d attempts: %s", len(BACKOFF_DELAYS), exc
                    )
                    return None
                logger.warning("Pollinations attempt %d failed: %s — retrying in %ss", attempt + 1, exc, delay)
                await asyncio.sleep(delay)
        return None

    async def _http_get_with_retry(
        self,
        url: str,
        params: dict,
        headers: dict,
        client: httpx.AsyncClient,
    ) -> bytes | None:
        """Simple GET with 3-attempt retry for Pexels downloads."""
        for attempt, delay in enumerate(BACKOFF_DELAYS):
            try:
                response = await client.get(url, params=params, headers=headers)
                response.raise_for_status()
                return response.content
            except (httpx.HTTPError, httpx.TimeoutException) as exc:
                is_last = attempt == len(BACKOFF_DELAYS) - 1
                if is_last:
                    logger.error("HTTP GET failed after %d attempts: %s", len(BACKOFF_DELAYS), exc)
                    return None
                logger.warning("HTTP attempt %d failed: %s — retrying in %ss", attempt + 1, exc, delay)
                await asyncio.sleep(delay)
        return None

    @staticmethod
    def _pick_unused(photos: list[dict], used_ids: set[int]) -> dict | None:
        """Return first photo whose ID is not in used_ids, or None if all used."""
        for photo in photos:
            if photo["id"] not in used_ids:
                return photo
        return None
