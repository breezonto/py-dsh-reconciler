"""A small thread-unsafe-but-async-aware TTL + LRU cache.

Used to cache reconciliation results and lookups so that repeated queries do
not re-hit external APIs.  The cache is process-local and in-memory; it is
deliberately dependency-free so the service stays lightweight.
"""

from __future__ import annotations

import asyncio
import time
from collections import OrderedDict
from typing import Any, Generic, TypeVar

V = TypeVar("V")


class TTLCache(Generic[V]):
    """An in-memory TTL cache with LRU eviction.

    ``maxsize`` bounds the number of entries; ``ttl`` bounds entry lifetime in
    seconds.  A ``ttl`` of ``0`` disables expiry.
    """

    def __init__(self, ttl: float = 300.0, maxsize: int = 1000) -> None:
        self.ttl = ttl
        self.maxsize = maxsize
        self._data: OrderedDict[str, tuple[float, V]] = OrderedDict()
        self._lock = asyncio.Lock()

    async def get(self, key: str) -> V | None:
        async with self._lock:
            entry = self._data.get(key)
            if entry is None:
                return None
            created, value = entry
            if self.ttl > 0 and (time.monotonic() - created) > self.ttl:
                del self._data[key]
                return None
            # Refresh recency (LRU).
            self._data.move_to_end(key)
            return value

    async def set(self, key: str, value: V) -> None:
        async with self._lock:
            self._data[key] = (time.monotonic(), value)
            self._data.move_to_end(key)
            while len(self._data) > self.maxsize:
                self._data.popitem(last=False)

    async def delete(self, key: str) -> None:
        async with self._lock:
            self._data.pop(key, None)

    def clear_sync(self) -> None:
        self._data.clear()

    def __len__(self) -> int:
        return len(self._data)
