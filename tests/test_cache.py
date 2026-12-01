"""Tests for the in-memory TTL/LRU cache."""

from __future__ import annotations

import asyncio

from drecon.cache import TTLCache


async def test_set_and_get():
    cache = TTLCache(ttl=0, maxsize=10)
    await cache.set("a", 1)
    assert await cache.get("a") == 1
    assert await cache.get("missing") is None


async def test_delete():
    cache = TTLCache(ttl=0, maxsize=10)
    await cache.set("a", 1)
    await cache.delete("a")
    assert await cache.get("a") is None


async def test_lru_eviction():
    cache = TTLCache(ttl=0, maxsize=2)
    await cache.set("a", 1)
    await cache.set("b", 2)
    await cache.get("a")  # touch "a" so it becomes most-recent
    await cache.set("c", 3)  # should evict "b"
    assert await cache.get("a") == 1
    assert await cache.get("b") is None
    assert await cache.get("c") == 3


async def test_ttl_expiry():
    cache = TTLCache(ttl=0.02, maxsize=10)
    await cache.set("a", 1)
    assert await cache.get("a") == 1
    await asyncio.sleep(0.06)
    assert await cache.get("a") is None
