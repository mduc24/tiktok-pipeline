"""Tests for CacheManager (pipeline/cache.py) — content-addressed disk cache."""
from __future__ import annotations

import pytest
from pipeline.cache import CacheManager


def test_set_and_get_returns_stored_bytes(tmp_path):
    """set(key, bytes) followed by get(key) returns the same bytes."""
    cache = CacheManager(tmp_path / ".cache", max_size_gb=0.01)
    cache.set("key1", b"hello")
    assert cache.get("key1") == b"hello"
    cache.close()


def test_get_nonexistent_returns_none(tmp_path):
    """get() on a key that was never set returns None."""
    cache = CacheManager(tmp_path / ".cache", max_size_gb=0.01)
    assert cache.get("nonexistent") is None
    cache.close()


def test_contains_true_after_set(tmp_path):
    """'in' operator returns True for a key that was set."""
    cache = CacheManager(tmp_path / ".cache", max_size_gb=0.01)
    cache.set("key1", b"hello")
    assert "key1" in cache
    cache.close()


def test_contains_false_for_unset_key(tmp_path):
    """'in' operator returns False for a key that was never set."""
    cache = CacheManager(tmp_path / ".cache", max_size_gb=0.01)
    assert "never_set" not in cache
    cache.close()


def test_content_hash_returns_64_char_hex(tmp_path):
    """content_hash returns a 64-character hex string (SHA-256 digest)."""
    result = CacheManager.content_hash(b"hello")
    assert isinstance(result, str)
    assert len(result) == 64
    assert all(c in "0123456789abcdef" for c in result)


def test_content_hash_is_stable(tmp_path):
    """content_hash produces the same result when called twice with the same input."""
    assert CacheManager.content_hash(b"hello") == CacheManager.content_hash(b"hello")


def test_content_hash_differs_for_different_inputs(tmp_path):
    """content_hash produces different results for different inputs."""
    assert CacheManager.content_hash(b"hello") != CacheManager.content_hash(b"world")


def test_restart_persistence(tmp_path):
    """Data stored in one CacheManager instance is readable after close()/reopen()."""
    cache_dir = tmp_path / ".cache"
    key = "persistent_key"
    value = b"persistent_value"

    # First process: store and close
    cache1 = CacheManager(cache_dir, max_size_gb=0.01)
    cache1.set(key, value)
    cache1.close()

    # Second process: reopen same directory and retrieve
    cache2 = CacheManager(cache_dir, max_size_gb=0.01)
    assert cache2.get(key) == value
    cache2.close()


def test_eviction_policy_is_lru(tmp_path):
    """CacheManager uses LRU eviction policy (not the diskcache default of 'none')."""
    cache = CacheManager(tmp_path / ".cache", max_size_gb=0.01)
    assert cache._cache.eviction_policy == "least-recently-used"
    cache.close()
