"""Content-addressed disk cache for pipeline assets (images and audio)."""
from __future__ import annotations
import hashlib
from pathlib import Path

import diskcache


class CacheManager:
    """
    Persistent, thread-safe disk cache keyed by SHA-256 content hash.
    Wraps diskcache.Cache with LRU eviction and configurable size limit.

    Usage:
        cache = CacheManager(AppConfig.cache_dir, AppConfig.cache_max_size_gb)
        key = CacheManager.content_hash(raw_bytes)
        if key not in cache:
            cache.set(key, raw_bytes)
        data = cache.get(key)  # returns bytes or None
        cache.close()          # flush and release SQLite lock
    """

    def __init__(self, cache_dir: Path, max_size_gb: float = 10.0) -> None:
        # Always use resolved absolute path — avoids cwd-relative surprises
        # if the process working directory changes (e.g., inside Gradio/uvicorn).
        size_limit = int(max_size_gb * 1024 ** 3)  # bytes
        self._cache = diskcache.Cache(
            str(cache_dir.resolve()),
            size_limit=size_limit,
            eviction_policy="least-recently-used",
        )

    @staticmethod
    def content_hash(data: bytes) -> str:
        """Return SHA-256 hex digest of data. Stable across processes."""
        return hashlib.sha256(data).hexdigest()

    def get(self, key: str) -> bytes | None:
        """Return cached bytes for key, or None if not present."""
        return self._cache.get(key)

    def set(self, key: str, value: bytes) -> None:
        """Store bytes under key. Evicts LRU entries if size_limit is exceeded."""
        self._cache.set(key, value)

    def __contains__(self, key: str) -> bool:
        return key in self._cache

    def close(self) -> None:
        """Flush pending writes and release the SQLite file handle."""
        self._cache.close()
