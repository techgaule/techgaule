from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from threading import RLock
from time import monotonic, time
from typing import Callable, Generic, TypeVar

from fastapi import HTTPException, status
from pydantic import ValidationError

from app.modules.ctf.challenges import challenge_difficulty, ctfd_tags
from app.modules.ctf.contracts import AdminStatisticsClient, CtfdIdentity, PersonalStatisticsClient
from app.schemas import (
    CtfdAggregateStatistics,
    CtfdCategoryCount,
    CtfdPersonalStatistics,
)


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

    def invalidate(self, key: str) -> None:
        with self._lock:
            self._entries.pop(key, None)


personal_statistics_cache: StatisticsCache[dict] = StatisticsCache()
admin_statistics_cache: StatisticsCache[dict] = StatisticsCache()


def load_personal_statistics(
    client: PersonalStatisticsClient,
    identity: CtfdIdentity,
) -> dict:
    raw = client.request_json("/plugins/techgaule/statistics/me", identity)
    if not isinstance(raw, dict):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CTFd returned invalid personal statistics.",
        )
    try:
        return CtfdPersonalStatistics.model_validate(raw).model_dump(mode="json")
    except ValidationError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CTFd returned invalid personal statistics.",
        ) from error


def aggregate_statistics(client: AdminStatisticsClient) -> dict:
    challenge_rows = client.get_json("/api/v1/challenges?view=admin")
    solve_rows = client.get_json("/api/v1/statistics/challenges/solves")
    submission_type_counts = client.get_json("/api/v1/statistics/submissions/type")

    if not isinstance(challenge_rows, list):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CTFd returned invalid challenge statistics.",
        )
    visible_challenges: dict[int, dict[str, str | None]] = {}
    categories: dict[str, int] = {}
    difficulties: dict[str, int] = {}
    seen_challenge_ids: set[int] = set()
    try:
        for item in challenge_rows:
            if not isinstance(item, dict):
                raise ValueError("Invalid challenge.")
            challenge_id = item.get("id")
            state = item.get("state")
            name = item.get("name")
            category = item.get("category")
            if (
                isinstance(challenge_id, bool)
                or not isinstance(challenge_id, int)
                or challenge_id <= 0
                or challenge_id in seen_challenge_ids
                or state not in {"visible", "hidden", "locked"}
                or not isinstance(name, str)
                or not name
                or not isinstance(category, str)
            ):
                raise ValueError("Invalid challenge.")
            seen_challenge_ids.add(challenge_id)
            tags = ctfd_tags(item.get("tags", []))
            if state != "visible":
                continue
            visible_challenges[challenge_id] = {
                "name": name,
                "category": category,
                "difficulty": challenge_difficulty(item, tags),
            }
            if category:
                categories[category] = categories.get(category, 0) + 1
            difficulty = visible_challenges[challenge_id]["difficulty"]
            if difficulty:
                difficulties[difficulty] = difficulties.get(difficulty, 0) + 1
    except (TypeError, ValueError) as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CTFd returned invalid challenge statistics.",
        ) from error

    if not isinstance(solve_rows, list):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CTFd returned invalid solve statistics.",
        )
    solve_counts: dict[int, int] = {}
    try:
        for item in solve_rows:
            if not isinstance(item, dict):
                raise ValueError("Invalid solve statistics.")
            challenge_id = item.get("id")
            solves = item.get("solves")
            name = item.get("name")
            if (
                isinstance(challenge_id, bool)
                or not isinstance(challenge_id, int)
                or challenge_id <= 0
                or isinstance(solves, bool)
                or not isinstance(solves, int)
                or solves < 0
                or not isinstance(name, str)
            ):
                raise ValueError("Invalid solve statistics.")
            if challenge_id in solve_counts:
                raise ValueError("Duplicate solve statistics.")
            if challenge_id in visible_challenges:
                solve_counts[challenge_id] = solves
    except (TypeError, ValueError) as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CTFd returned invalid solve statistics.",
        ) from error

    if not isinstance(submission_type_counts, dict) or any(
        not isinstance(kind, str)
        or isinstance(count, bool)
        or not isinstance(count, int)
        or count < 0
        for kind, count in submission_type_counts.items()
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CTFd returned invalid submission statistics.",
        )

    ranked = sorted(
        (
            {
                "challenge_name": challenge["name"],
                "category": challenge["category"],
                "solves": solve_counts.get(challenge_id, 0),
            }
            for challenge_id, challenge in visible_challenges.items()
            if solve_counts.get(challenge_id, 0) > 0
        ),
        key=lambda item: (-item["solves"], item["challenge_name"].casefold()),
    )[:5]
    return CtfdAggregateStatistics(
        published_challenges=len(visible_challenges),
        total_submissions=sum(submission_type_counts.values()),
        total_solves=sum(solve_counts.values()),
        category_distribution=[
            CtfdCategoryCount(category=key, count=value)
            for key, value in sorted(categories.items(), key=lambda item: item[0].casefold())
        ],
        difficulty_distribution=[
            CtfdCategoryCount(category=key, count=value)
            for key, value in sorted(difficulties.items(), key=lambda item: item[0].casefold())
        ],
        difficulty_metadata_available=bool(difficulties),
        most_solved_challenges=ranked,
        recent_solve_activity_available=False,
    ).model_dump(mode="json")