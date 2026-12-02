from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from threading import RLock
from time import monotonic, time
from typing import Callable, Generic, TypeVar

from fastapi import HTTPException, status


T = TypeVar("T")
FRESH_TTL_SECONDS = 30
STALE_TTL_SECONDS = 300
MAX_CACHE_ENTRIES = 1024


@dataclass(frozen=True)
class CachedStatistics(Generic[T]):
    value: T
    fetched_at: float
    stale: bool


@dataclass(frozen=True)
class _CacheEntry(Generic[T]):
    value: T
    fetched_at: float
    cached_at: float


class StatisticsCache(Generic[T]):
    def __init__(
        self,
        *,
        fresh_ttl: int = FRESH_TTL_SECONDS,
        stale_ttl: int = STALE_TTL_SECONDS,
    ) -> None:
        self._fresh_ttl = fresh_ttl
        self._stale_ttl = stale_ttl
        self._entries: OrderedDict[str, _CacheEntry[T]] = OrderedDict()
        self._lock = RLock()

    def get_or_load(
        self,
        key: str,
        loader: Callable[[], T],
    ) -> CachedStatistics[T]:
        with self._lock:
            now = monotonic()
            cached = self._entries.get(key)
            if cached is not None and now - cached.cached_at < self._fresh_ttl:
                self._entries.move_to_end(key)
                return CachedStatistics(cached.value, cached.fetched_at, stale=False)

            try:
                value = loader()
            except HTTPException as error:
                now = monotonic()
                if (
                    error.status_code in {
                        status.HTTP_502_BAD_GATEWAY,
                        status.HTTP_503_SERVICE_UNAVAILABLE,
                        status.HTTP_504_GATEWAY_TIMEOUT,
                    }
                    and cached is not None
                    and now - cached.cached_at < self._stale_ttl
                ):
                    self._entries.move_to_end(key)
                    return CachedStatistics(cached.value, cached.fetched_at, stale=True)
                raise

            entry = _CacheEntry(value=value, fetched_at=time(), cached_at=monotonic())
            self._entries[key] = entry
            self._entries.move_to_end(key)
            while len(self._entries) > MAX_CACHE_ENTRIES:
                self._entries.popitem(last=False)
            return CachedStatistics(entry.value, entry.fetched_at, stale=False)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()


personal_statistics_cache: StatisticsCache[dict] = StatisticsCache()
admin_statistics_cache: StatisticsCache[dict] = StatisticsCache()
