import uuid

import pytest
from fastapi import HTTPException, status
from sqlalchemy import select

from app.api.routes.ctfd import get_ctfd_admin_client, get_ctfd_client
from app.models import Role, UserRole
from app.modules.ctf.statistics import (
    StatisticsCache,
    admin_statistics_cache,
    personal_statistics_cache,
)

from conftest import csrf, register_and_verify


@pytest.fixture(autouse=True)
def clear_statistics_caches():
    admin_statistics_cache.clear()
    personal_statistics_cache.clear()
    yield
    admin_statistics_cache.clear()
    personal_statistics_cache.clear()


class FakePersonalStatisticsClient:
    def __init__(self, value=None, error=None):
        self.value = value or {
            "score": 425,
            "rank": 3,
            "solved_challenges": 2,
            "submission_count": 5,
            "successful_submissions": 2,
            "available_challenges": 4,
            "category_progress": [{"category": "Web", "solved": 2, "available": 3}],
            "recent_solves": [
                {
                    "challenge_name": "Header Hunt",
                    "category": "Web",
                    "solved_at": "2026-12-01T10:00:00Z",
                }
            ],
        }
        self.error = error
        self.calls = []
        self.attempt_status = "correct"

    def request_json(self, endpoint, payload):
        self.calls.append((endpoint, payload))
        if self.error is not None:
            raise self.error
        if endpoint.endswith("/challenges/attempt"):
            return {"status": self.attempt_status}
        return self.value


class FakeAdminStatisticsClient:
    def __init__(self, values=None, error=None):
        self.values = values or {
            "/api/v1/challenges?view=admin": [
                {
                    "id": 11,
                    "name": "Header Hunt",
                    "category": "Web",
                    "state": "visible",
                    "tags": [{"value": "difficulty: easy"}],
                },
                {
                    "id": 12,
                    "name": "Unpublished Secret",
                    "category": "Crypto",
                    "state": "hidden",
                    "tags": [],
                },
            ],
            "/api/v1/statistics/challenges/solves": [
                {"id": 11, "name": "Header Hunt", "solves": 4},
                {"id": 12, "name": "Unpublished Secret", "solves": 100},
            ],
            "/api/v1/statistics/submissions/type": {"correct": 4, "incorrect": 8},
        }
        self.error = error
        self.calls = []

    def get_json(self, endpoint):
        self.calls.append(endpoint)
        if self.error is not None:
            raise self.error
        return self.values[endpoint]


def _register_admin(client, sender, Session):
    user_data = register_and_verify(client, sender)
    with Session() as db:
        role = db.scalar(
            select(Role).where(
                Role.scope == "platform",
                Role.name == "super_admin",
            )
        )
        db.add(UserRole(user_id=uuid.UUID(user_data["id"]), role_id=role.id))
        db.commit()
    return user_data


def _link_current_personal_user(client, sender):
    register_and_verify(client, sender)
    handoff = client.post(
        "/api/v1/ctfd/handoff",
        headers=csrf(client),
        json={},
    ).json()
    consumed = client.post(
        "/api/v1/ctfd/sso/consume",
        headers={"X-TechGaule-Integration-Key": "test-ctfd-integration-secret-with-at-least-32-characters"},
        json={"token": handoff["token"]},
    ).json()
    linked = client.post(
        "/api/v1/ctfd/sso/link",
        headers={"X-TechGaule-Integration-Key": "test-ctfd-integration-secret-with-at-least-32-characters"},
        json={
            "ctfd_subject": consumed["subject"],
            "ctfd_user_id": 101,
            "ctfd_team_subject": consumed["team_subject"],
            "ctfd_team_id": 202,
        },
    )
    assert linked.status_code == 204, linked.text
    return consumed, 101, 202


def test_personal_statistics_use_only_the_mapped_identity_and_are_cached(api):
    client, sender, _ = api
    identity, mapped_user_id, mapped_team_id = _link_current_personal_user(client, sender)
    fake = FakePersonalStatisticsClient()
    client.app.dependency_overrides[get_ctfd_client] = lambda: fake

    first = client.get("/api/v1/ctfd/statistics/me?ctfd_user_id=999")
    second = client.get("/api/v1/ctfd/statistics/me")

    assert first.status_code == 200, first.text
    assert first.json()["statistics"]["score"] == 425
    assert first.json()["statistics"]["rank"] == 3
    assert first.json()["statistics"]["solved_challenges"] == 2
    assert second.json() == first.json()
    assert len(fake.calls) == 1
    endpoint, payload = fake.calls[0]
    assert endpoint == "/plugins/techgaule/statistics/me"
    assert payload == {
        "ctfd_subject": identity["subject"],
        "ctfd_user_id": mapped_user_id,
        "ctfd_team_id": mapped_team_id,
    }


def test_correct_ctfd_attempt_invalidates_cached_personal_score(api):
    client, sender, _ = api
    _link_current_personal_user(client, sender)
    fake = FakePersonalStatisticsClient()
    client.app.dependency_overrides[get_ctfd_client] = lambda: fake

    initial = client.get("/api/v1/ctfd/statistics/me")
    attempt = client.post(
        "/api/v1/ctfd/challenges/attempt",
        headers=csrf(client),
        json={"challenge_id": 11, "submission": "TechGaule{new-solve}"},
    )
    refreshed = client.get("/api/v1/ctfd/statistics/me")

    assert initial.status_code == 200
    assert attempt.status_code == 200
    assert refreshed.status_code == 200
    assert [endpoint for endpoint, _ in fake.calls] == [
        "/plugins/techgaule/statistics/me",
        "/plugins/techgaule/challenges/attempt",
        "/plugins/techgaule/statistics/me",
    ]


def test_personal_statistics_without_identity_are_explicitly_unavailable(api):
    client, sender, _ = api
    register_and_verify(client, sender)
    fake = FakePersonalStatisticsClient()
    client.app.dependency_overrides[get_ctfd_client] = lambda: fake

    response = client.get("/api/v1/ctfd/statistics/me")

    assert response.status_code == 200
    assert response.json()["status"] == "unavailable"
    assert response.json()["statistics"] is None
    assert fake.calls == []


def test_statistics_endpoints_reject_unauthenticated_requests(api):
    client, _, _ = api
    fake_personal = FakePersonalStatisticsClient()
    fake_admin = FakeAdminStatisticsClient()
    client.app.dependency_overrides[get_ctfd_client] = lambda: fake_personal
    client.app.dependency_overrides[get_ctfd_admin_client] = lambda: fake_admin

    personal = client.get("/api/v1/ctfd/statistics/me")
    aggregate = client.get("/api/v1/ctfd/statistics/admin")

    assert personal.status_code == 401
    assert aggregate.status_code == 401
    assert fake_personal.calls == []
    assert fake_admin.calls == []


def test_personal_statistics_upstream_failure_is_not_reported_as_zero(api):
    client, sender, _ = api
    _link_current_personal_user(client, sender)
    fake = FakePersonalStatisticsClient(
        error=HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CTFd is temporarily unavailable.",
        )
    )
    client.app.dependency_overrides[get_ctfd_client] = lambda: fake

    response = client.get("/api/v1/ctfd/statistics/me")

    assert response.status_code == 503
    assert "statistics" not in response.json()


def test_admin_statistics_require_platform_permission_before_ctfd_calls(api):
    client, sender, _ = api
    register_and_verify(client, sender)
    fake = FakeAdminStatisticsClient()
    client.app.dependency_overrides[get_ctfd_admin_client] = lambda: fake

    response = client.get("/api/v1/ctfd/statistics/admin")

    assert response.status_code == 403
    assert fake.calls == []


def test_admin_statistics_include_visible_metrics_without_hidden_challenge_data(api):
    client, sender, Session = api
    _register_admin(client, sender, Session)
    fake = FakeAdminStatisticsClient()
    client.app.dependency_overrides[get_ctfd_admin_client] = lambda: fake

    response = client.get("/api/v1/ctfd/statistics/admin")

    assert response.status_code == 200, response.text
    body = response.json()["statistics"]
    assert body["published_challenges"] == 1
    assert body["total_submissions"] == 12
    assert body["total_solves"] == 4
    assert body["category_distribution"] == [{"category": "Web", "count": 1}]
    assert body["difficulty_distribution"] == [{"category": "Easy", "count": 1}]
    assert body["most_solved_challenges"] == [
        {"challenge_name": "Header Hunt", "category": "Web", "solves": 4}
    ]
    assert body["recent_solve_activity_available"] is False
    assert "Unpublished Secret" not in response.text
    assert fake.calls == [
        "/api/v1/challenges?view=admin",
        "/api/v1/statistics/challenges/solves",
        "/api/v1/statistics/submissions/type",
    ]


def test_admin_statistics_reject_malformed_upstream_data(api):
    client, sender, Session = api
    _register_admin(client, sender, Session)
    fake = FakeAdminStatisticsClient(
        values={
            "/api/v1/challenges?view=admin": [{"id": "not-an-id"}],
            "/api/v1/statistics/challenges/solves": [],
            "/api/v1/statistics/submissions/type": {},
        }
    )
    client.app.dependency_overrides[get_ctfd_admin_client] = lambda: fake

    response = client.get("/api/v1/ctfd/statistics/admin")

    assert response.status_code == 503
    assert response.json()["detail"] == "CTFd returned invalid challenge statistics."


def test_admin_statistics_preserve_real_empty_results_as_zero(api):
    client, sender, Session = api
    _register_admin(client, sender, Session)
    fake = FakeAdminStatisticsClient(
        values={
            "/api/v1/challenges?view=admin": [],
            "/api/v1/statistics/challenges/solves": [],
            "/api/v1/statistics/submissions/type": {},
        }
    )
    client.app.dependency_overrides[get_ctfd_admin_client] = lambda: fake

    response = client.get("/api/v1/ctfd/statistics/admin")

    assert response.status_code == 200, response.text
    assert response.json()["statistics"] == {
        "published_challenges": 0,
        "total_submissions": 0,
        "total_solves": 0,
        "category_distribution": [],
        "difficulty_distribution": [],
        "difficulty_metadata_available": False,
        "most_solved_challenges": [],
        "recent_solve_activity_available": False,
    }


def test_statistics_cache_returns_stale_only_for_upstream_unavailability(monkeypatch):
    import app.modules.ctf.statistics as statistics

    clock = [100.0]
    monkeypatch.setattr(statistics, "monotonic", lambda: clock[0])
    monkeypatch.setattr(statistics, "time", lambda: 1_800_000_000.0)
    cache = StatisticsCache[str](fresh_ttl=10, stale_ttl=30)
    assert cache.get_or_load("user", lambda: "fresh").value == "fresh"

    clock[0] += 11
    stale = cache.get_or_load(
        "user",
        lambda: (_ for _ in ()).throw(
            HTTPException(status_code=503, detail="unavailable")
        ),
    )
    assert stale.value == "fresh"
    assert stale.stale is True
    assert stale.fetched_at == 1_800_000_000.0

    with pytest.raises(HTTPException) as raised:
        cache.get_or_load(
            "user",
            lambda: (_ for _ in ()).throw(
                HTTPException(status_code=403, detail="denied")
            ),
        )
    assert raised.value.status_code == 403

    clock[0] += 20
    with pytest.raises(HTTPException) as expired:
        cache.get_or_load(
            "user",
            lambda: (_ for _ in ()).throw(
                HTTPException(status_code=503, detail="unavailable")
            ),
        )
    assert expired.value.status_code == 503
