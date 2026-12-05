import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.config import get_settings
from app.models import (
    ChallengeDraft,
    CtfdSsoGrant,
    CtfdTeamMapping,
    CtfdUserMapping,
    TeamMember,
    User,
    utcnow,
)
from app.api.routes.ctfd import get_ctfd_client
from app.services.ctfd import (
    CTFD_FILE_MAX_BYTES,
    CtfdIntegrationClient,
)

from conftest import csrf, register_and_verify

INTEGRATION_HEADERS = {
    "X-TechGaule-Integration-Key": "test-ctfd-integration-secret-with-at-least-32-characters"
}


def _consume_and_link(client, handoff):
    consumed = client.post(
        "/api/v1/ctfd/sso/consume",
        headers=INTEGRATION_HEADERS,
        json={"token": handoff["token"]},
    )
    assert consumed.status_code == 200, consumed.text
    identity = consumed.json()
    assert isinstance(identity["is_captain"], bool)
    ctfd_user_id = 101
    ctfd_team_id = 202
    linked = client.post(
        "/api/v1/ctfd/sso/link",
        headers=INTEGRATION_HEADERS,
        json={
            "ctfd_subject": identity["subject"],
            "ctfd_user_id": ctfd_user_id,
            "ctfd_team_subject": identity["team_subject"],
            "ctfd_team_id": ctfd_team_id,
        },
    )
    assert linked.status_code == 204, linked.text
    return identity, ctfd_user_id, ctfd_team_id


def test_ctfd_personal_handoff_is_hashed_single_use_and_linked(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    options = client.get("/api/v1/ctfd/teams")
    assert options.status_code == 200
    assert options.json() == {
        "teams": [],
        "selected_team_id": None,
        "personal_selected": True,
    }

    handoff_response = client.post(
        "/api/v1/ctfd/handoff",
        headers=csrf(client),
        json={"team_id": None},
    )
    assert handoff_response.status_code == 201, handoff_response.text
    handoff = handoff_response.json()
    assert handoff["post_url"] == "http://localhost:8001/plugins/techgaule/sso"
    with Session() as db:
        grant = db.scalar(select(CtfdSsoGrant))
        mapping = db.scalar(select(CtfdUserMapping))
        team_mapping = db.scalar(select(CtfdTeamMapping))
        assert grant is not None
        assert grant.token_digest != handoff["token"]
        assert mapping is not None and mapping.ctfd_user_id is None
        assert team_mapping is not None and team_mapping.solo_user_id == mapping.user_id

    identity, ctfd_user_id, ctfd_team_id = _consume_and_link(client, handoff)
    assert identity["is_captain"] is True
    status_response = client.post(
        "/api/v1/ctfd/sso/status",
        headers=INTEGRATION_HEADERS,
        json={
            "ctfd_subject": identity["subject"],
            "ctfd_user_id": ctfd_user_id,
            "ctfd_team_id": ctfd_team_id,
        },
    )
    assert status_response.status_code == 200
    assert status_response.json() == {"active": True, "captain_id": ctfd_user_id}

    replay = client.post(
        "/api/v1/ctfd/sso/consume",
        headers=INTEGRATION_HEADERS,
        json={"token": handoff["token"]},
    )
    assert replay.status_code == 401


def test_ctfd_handoff_rejects_expired_grant_and_missing_integration_key(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    handoff = client.post(
        "/api/v1/ctfd/handoff",
        headers=csrf(client),
        json={},
    ).json()
    with Session() as db:
        grant = db.scalar(select(CtfdSsoGrant))
        grant.expires_at = utcnow()
        db.commit()

    expired = client.post(
        "/api/v1/ctfd/sso/consume",
        headers=INTEGRATION_HEADERS,
        json={"token": handoff["token"]},
    )
    unauthenticated = client.post(
        "/api/v1/ctfd/sso/consume",
        json={"token": handoff["token"]},
    )
    invalid_credentials = client.post(
        "/api/v1/ctfd/sso/consume",
        headers={"X-TechGaule-Integration-Key": "incorrect-integration-secret"},
        json={"token": handoff["token"]},
    )
    assert expired.status_code == 401
    assert unauthenticated.status_code == 401
    assert invalid_credentials.status_code == 401


def test_ctfd_link_rejects_ctfd_ids_already_owned_by_another_mapping(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    first_handoff = client.post(
        "/api/v1/ctfd/handoff",
        headers=csrf(client),
        json={},
    ).json()
    _, first_ctfd_user_id, first_ctfd_team_id = _consume_and_link(client, first_handoff)

    client.post("/api/v1/auth/logout", headers=csrf(client))
    register_and_verify(
        client,
        sender,
        email="second@example.com",
        username="second",
    )
    second_handoff = client.post(
        "/api/v1/ctfd/handoff",
        headers=csrf(client),
        json={},
    ).json()
    consumed = client.post(
        "/api/v1/ctfd/sso/consume",
        headers=INTEGRATION_HEADERS,
        json={"token": second_handoff["token"]},
    )
    assert consumed.status_code == 200, consumed.text
    second_identity = consumed.json()

    reused_user = client.post(
        "/api/v1/ctfd/sso/link",
        headers=INTEGRATION_HEADERS,
        json={
            "ctfd_subject": second_identity["subject"],
            "ctfd_user_id": first_ctfd_user_id,
            "ctfd_team_subject": second_identity["team_subject"],
            "ctfd_team_id": 303,
        },
    )
    reused_team = client.post(
        "/api/v1/ctfd/sso/link",
        headers=INTEGRATION_HEADERS,
        json={
            "ctfd_subject": second_identity["subject"],
            "ctfd_user_id": 303,
            "ctfd_team_subject": second_identity["team_subject"],
            "ctfd_team_id": first_ctfd_team_id,
        },
    )
    assert reused_user.status_code == 409
    assert reused_team.status_code == 409

    with Session() as db:
        second_mapping = db.scalar(
            select(CtfdUserMapping).where(CtfdUserMapping.id == second_identity["subject"])
        )
        second_team_mapping = db.scalar(
            select(CtfdTeamMapping).where(
                CtfdTeamMapping.id == second_identity["team_subject"]
            )
        )
        assert second_mapping.ctfd_user_id is None
        assert second_team_mapping.ctfd_team_id is None


def test_ctfd_team_mapping_requires_membership_and_revokes_removed_member(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    organization = client.post(
        "/api/v1/organizations",
        headers=csrf(client),
        json={"name": "CTF Group", "slug": "ctf-group"},
    ).json()
    team = client.post(
        f"/api/v1/organizations/{organization['id']}/teams",
        headers=csrf(client),
        json={"name": "CTF Team", "slug": "ctf-team"},
    ).json()

    client.post("/api/v1/auth/logout", headers=csrf(client))
    register_and_verify(
        client,
        sender,
        email="visitor@example.com",
        username="visitor",
    )
    denied = client.post(
        "/api/v1/ctfd/handoff",
        headers=csrf(client),
        json={"team_id": team["id"]},
    )
    assert denied.status_code == 404
    with Session() as db:
        assert db.scalar(
            select(CtfdTeamMapping).where(CtfdTeamMapping.team_id == uuid.UUID(team["id"]))
        ) is None

    client.post("/api/v1/auth/logout", headers=csrf(client))
    client.post(
        "/api/v1/auth/login",
        headers=csrf(client),
        json={"login": "learner", "password": "StrongPassword!123"},
    )
    handoff_response = client.post(
        "/api/v1/ctfd/handoff",
        headers=csrf(client),
        json={"team_id": team["id"]},
    )
    assert handoff_response.status_code == 201, handoff_response.text
    identity, ctfd_user_id, ctfd_team_id = _consume_and_link(client, handoff_response.json())
    assert identity["is_captain"] is True

    with Session() as db:
        user = db.scalar(select(User).where(User.username == "learner"))
        member = db.scalar(
            select(TeamMember).where(
                TeamMember.team_id == uuid.UUID(team["id"]),
                TeamMember.user_id == user.id,
            )
        )
        member.status = "removed"
        db.commit()

    status_response = client.post(
        "/api/v1/ctfd/sso/status",
        headers=INTEGRATION_HEADERS,
        json={
            "ctfd_subject": identity["subject"],
            "ctfd_user_id": ctfd_user_id,
            "ctfd_team_id": ctfd_team_id,
        },
    )
    assert status_response.status_code == 200
    assert status_response.json() == {"active": False, "captain_id": None}

    with Session() as db:
        user = db.scalar(select(User).where(User.username == "learner"))
        member = db.scalar(
            select(TeamMember).where(
                TeamMember.team_id == uuid.UUID(team["id"]),
                TeamMember.user_id == user.id,
            )
        )
        member.status = "active"
        user.status = "suspended"
        db.commit()

    suspended = client.post(
        "/api/v1/ctfd/sso/status",
        headers=INTEGRATION_HEADERS,
        json={
            "ctfd_subject": identity["subject"],
            "ctfd_user_id": ctfd_user_id,
            "ctfd_team_id": ctfd_team_id,
        },
    )
    assert suspended.status_code == 200
    assert suspended.json() == {"active": False, "captain_id": None}


class FakeCtfdClient:
    def __init__(self):
        self.calls = []
        self.challenge_list = [
            {
                "id": 11,
                "name": "Web Entry",
                "category": "Web",
                "value": 100,
                "type": "standard",
                "solves": 3,
                "solved_by_me": False,
                "tags": [{"value": "difficulty: easy"}],
            },
            {
                "id": 12,
                "name": "Crypto Entry",
                "category": "Crypto",
                "value": 50,
                "type": "standard",
                "solves": None,
                "solved_by_me": True,
                "tags": [],
            },
        ]
        self.challenge_detail = {
            **self.challenge_list[0],
            "description": "<script>not executable</script>",
            "attempts": 2,
            "files": ["/files/capture.zip?token=signed-file-capability"],
            "hints": [{"id": 7, "title": "Look closely", "cost": 5}],
        }
        self.attempt_status = "correct"
        self.challenge_solved = False
        self.attachment = b"sample attachment"

    def request_json(self, endpoint, payload):
        self.calls.append((endpoint, payload))
        if endpoint.endswith("/list"):
            return self.challenge_list
        if endpoint.endswith("/detail"):
            return self.challenge_detail
        if endpoint.endswith("/attempt"):
            return {"status": self.attempt_status}
        if endpoint.endswith("/solved"):
            return {"solved": self.challenge_solved}
        if endpoint.endswith("/hints/unlock"):
            return {
                "id": payload["hint_id"],
                "title": "Look closely",
                "cost": 5,
                "content": "Inspect the response headers.",
            }
        raise AssertionError(f"Unexpected CTFd endpoint: {endpoint}")

    def open_attachment(self, file_location):
        self.calls.append(("attachment", file_location))
        return iter((self.attachment,)), "capture.zip", "application/zip"


def _link_current_personal_user(client, sender):
    register_and_verify(client, sender)
    handoff = client.post(
        "/api/v1/ctfd/handoff",
        headers=csrf(client),
        json={},
    ).json()
    return _consume_and_link(client, handoff)


def test_ctfd_challenge_catalogue_uses_linked_identity_and_real_metadata(api):
    client, sender, _ = api
    identity, ctfd_user_id, ctfd_team_id = _link_current_personal_user(client, sender)
    fake = FakeCtfdClient()
    client.app.dependency_overrides[get_ctfd_client] = lambda: fake

    response = client.get("/api/v1/ctfd/challenges?page=1&per_page=1")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 2
    assert body["pages"] == 2
    assert body["categories"] == ["Crypto", "Web"]
    assert body["difficulties"] == ["Easy", "Unrated"]
    assert body["items"][0]["id"] == 11
    assert body["items"][0]["difficulty"] == "Easy"
    endpoint, payload = fake.calls[0]
    assert endpoint == "/plugins/techgaule/challenges/list"
    assert payload["ctfd_subject"] == identity["subject"]
    assert payload["ctfd_user_id"] == ctfd_user_id
    assert payload["ctfd_team_id"] == ctfd_team_id
    assert "submission" not in payload

    filtered = client.get(
        "/api/v1/ctfd/challenges?category=Web&difficulty=easy"
    )
    assert filtered.status_code == 200
    assert [item["id"] for item in filtered.json()["items"]] == [11]

    solved = client.get("/api/v1/ctfd/challenges?status=solved")
    unsolved = client.get("/api/v1/ctfd/challenges?status=unsolved")
    assert solved.status_code == unsolved.status_code == 200
    assert [item["id"] for item in solved.json()["items"]] == [12]
    assert [item["id"] for item in unsolved.json()["items"]] == [11]
    assert solved.json()["total"] == unsolved.json()["total"] == 1

    invalid_status = client.get("/api/v1/ctfd/challenges?status=pending")
    assert invalid_status.status_code == 422


def test_ctfd_challenge_requires_an_active_link_before_contacting_ctfd(api):
    client, sender, _ = api
    register_and_verify(client, sender)
    fake = FakeCtfdClient()
    client.app.dependency_overrides[get_ctfd_client] = lambda: fake

    response = client.get("/api/v1/ctfd/challenges")

    assert response.status_code == 409
    assert fake.calls == []


def test_ctfd_challenge_endpoints_reject_unauthenticated_users(api):
    client, _, _ = api
    fake = FakeCtfdClient()
    client.app.dependency_overrides[get_ctfd_client] = lambda: fake
    csrf_token = "unauthenticated-csrf-token"
    csrf_headers = {
        "Cookie": f"tg_csrf={csrf_token}",
        "X-CSRF-Token": csrf_token,
    }

    for path in (
        "/api/v1/ctfd/challenges",
        "/api/v1/ctfd/challenges/11",
        "/api/v1/ctfd/challenges/11/files/0",
    ):
        response = client.get(path)
        assert response.status_code == 401

    attempt = client.post(
        "/api/v1/ctfd/challenges/attempt",
        headers=csrf_headers,
        json={"challenge_id": 11, "submission": "TechGaule{unauthenticated}"},
    )
    hint = client.post(
        "/api/v1/ctfd/challenges/11/hints/7/unlock",
        headers=csrf_headers,
        json={},
    )
    assert attempt.status_code == 401
    assert hint.status_code == 401
    assert fake.calls == []


def test_ctfd_challenge_details_hide_signed_file_capabilities_and_proxy_files(api):
    client, sender, _ = api
    _link_current_personal_user(client, sender)
    fake = FakeCtfdClient()
    client.app.dependency_overrides[get_ctfd_client] = lambda: fake

    detail = client.get("/api/v1/ctfd/challenges/11")
    assert detail.status_code == 200, detail.text
    assert detail.json()["description"] == "<script>not executable</script>"
    assert detail.json()["files"] == [{"index": 0, "name": "capture.zip"}]
    assert "signed-file-capability" not in detail.text

    download = client.get("/api/v1/ctfd/challenges/11/files/0")
    assert download.status_code == 200
    assert download.content == fake.attachment
    assert download.headers["content-disposition"] == 'attachment; filename="capture.zip"'
    assert fake.calls[-1] == (
        "attachment",
        "/files/capture.zip?token=signed-file-capability",
    )


def test_ctfd_flag_attempt_uses_ctfd_result_and_rejects_client_identity(api):
    client, sender, _ = api
    identity, ctfd_user_id, ctfd_team_id = _link_current_personal_user(client, sender)
    fake = FakeCtfdClient()
    client.app.dependency_overrides[get_ctfd_client] = lambda: fake

    response = client.post(
        "/api/v1/ctfd/challenges/attempt",
        headers=csrf(client),
        json={"challenge_id": 11, "submission": "TechGaule{example}"},
    )
    assert response.status_code == 200, response.text
    assert response.json() == {"status": "correct"}
    endpoint, payload = fake.calls[-1]
    assert endpoint == "/plugins/techgaule/challenges/attempt"
    assert payload["ctfd_subject"] == identity["subject"]
    assert payload["ctfd_user_id"] == ctfd_user_id
    assert payload["ctfd_team_id"] == ctfd_team_id
    assert payload["submission"] == "TechGaule{example}"
    assert "TechGaule{example}" not in response.text

    forged = client.post(
        "/api/v1/ctfd/challenges/attempt",
        headers=csrf(client),
        json={
            "challenge_id": 11,
            "submission": "TechGaule{example}",
            "ctfd_user_id": 999,
        },
    )
    assert forged.status_code == 422


def test_ctfd_flag_attempt_rejects_nonconforming_format_without_forwarding(api):
    client, sender, _ = api
    _link_current_personal_user(client, sender)
    fake = FakeCtfdClient()
    client.app.dependency_overrides[get_ctfd_client] = lambda: fake

    response = client.post(
        "/api/v1/ctfd/challenges/attempt",
        headers=csrf(client),
        json={"challenge_id": 11, "submission": "flag{invalid-format}"},
    )

    assert response.status_code == 422
    assert "flag{invalid-format}" not in response.text
    assert fake.calls == []


def test_ctfd_flag_attempt_rate_limit_is_five_per_user_and_challenge_per_minute(api):
    client, sender, _ = api
    _link_current_personal_user(client, sender)
    fake = FakeCtfdClient()
    fake.attempt_status = "incorrect"
    client.app.dependency_overrides[get_ctfd_client] = lambda: fake

    for _ in range(5):
        response = client.post(
            "/api/v1/ctfd/challenges/attempt",
            headers=csrf(client),
            json={"challenge_id": 11, "submission": "TechGaule{guess}"},
        )
        assert response.status_code == 200
        assert response.json() == {"status": "incorrect"}

    limited = client.post(
        "/api/v1/ctfd/challenges/attempt",
        headers=csrf(client),
        json={"challenge_id": 11, "submission": "TechGaule{sixth}"},
    )
    assert limited.status_code == 429
    assert limited.headers["retry-after"] == "60"
    assert len(fake.calls) == 5

    other_challenge = client.post(
        "/api/v1/ctfd/challenges/attempt",
        headers=csrf(client),
        json={"challenge_id": 12, "submission": "TechGaule{other-challenge}"},
    )
    assert other_challenge.status_code == 200
    assert len(fake.calls) == 6


def test_ctfd_walkthrough_requires_a_verified_solve_and_published_authoring_record(api):
    client, sender, Session = api
    _link_current_personal_user(client, sender)
    fake = FakeCtfdClient()
    client.app.dependency_overrides[get_ctfd_client] = lambda: fake

    locked = client.get("/api/v1/ctfd/challenges/11/walkthrough")
    assert locked.status_code == 403
    assert "Inspect the response headers for the token." not in locked.text

    with Session() as db:
        owner_id = db.scalar(
            select(CtfdUserMapping.user_id).where(CtfdUserMapping.ctfd_user_id == 101)
        )
        db.add(
            ChallengeDraft(
                title="Header Hunt",
                short_description="Find the request.",
                category="Web Security",
                difficulty="easy",
                description_markdown="Inspect the request and response.",
                walkthrough_markdown="## Solution\nInspect the response headers for the token.",
                learning_objectives=["Inspect HTTP headers"],
                prerequisites=[],
                challenge_type="standard",
                point_value=100,
                flag_ciphertext=None,
                author_id=owner_id,
                status="published",
                publish_status="published",
                ctfd_challenge_id=11,
            )
        )
        db.commit()

    fake.challenge_solved = True
    unlocked = client.get("/api/v1/ctfd/challenges/11/walkthrough")
    assert unlocked.status_code == 200, unlocked.text
    assert unlocked.json() == {
        "challenge_id": 11,
        "markdown": "## Solution\nInspect the response headers for the token.",
    }


def test_ctfd_attempt_preserves_incorrect_and_already_solved_results(api):
    client, sender, _ = api
    _link_current_personal_user(client, sender)
    fake = FakeCtfdClient()
    client.app.dependency_overrides[get_ctfd_client] = lambda: fake

    for result, expected in (
        ("incorrect", "incorrect"),
        ("already_solved", "already_solved"),
        ("ratelimited", "ratelimited"),
        (["unexpected"], "unknown"),
    ):
        fake.attempt_status = result
        response = client.post(
            "/api/v1/ctfd/challenges/attempt",
            headers=csrf(client),
            json={"challenge_id": 11, "submission": "TechGaule{attempt}"},
        )
        assert response.status_code == 200
        assert response.json() == {"status": expected}


def test_ctfd_hint_unlock_requires_csrf_and_returns_ctfd_content(api):
    client, sender, _ = api
    _link_current_personal_user(client, sender)
    fake = FakeCtfdClient()
    client.app.dependency_overrides[get_ctfd_client] = lambda: fake

    missing_csrf = client.post(
        "/api/v1/ctfd/challenges/11/hints/7/unlock",
        json={},
    )
    assert missing_csrf.status_code == 403

    unlocked = client.post(
        "/api/v1/ctfd/challenges/11/hints/7/unlock",
        headers=csrf(client),
        json={},
    )
    assert unlocked.status_code == 200, unlocked.text
    assert unlocked.json()["content"] == "Inspect the response headers."


def test_removed_team_member_cannot_access_ctfd_challenges(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    organization = client.post(
        "/api/v1/organizations",
        headers=csrf(client),
        json={"name": "Challenge Group", "slug": "challenge-group"},
    ).json()
    team = client.post(
        f"/api/v1/organizations/{organization['id']}/teams",
        headers=csrf(client),
        json={"name": "Challenge Team", "slug": "challenge-team"},
    ).json()
    handoff = client.post(
        "/api/v1/ctfd/handoff",
        headers=csrf(client),
        json={"team_id": team["id"]},
    ).json()
    _consume_and_link(client, handoff)
    with Session() as db:
        member = db.scalar(
            select(TeamMember).where(
                TeamMember.team_id == uuid.UUID(team["id"])
            )
        )
        member.status = "removed"
        db.commit()
    fake = FakeCtfdClient()
    client.app.dependency_overrides[get_ctfd_client] = lambda: fake

    responses = [
        client.get("/api/v1/ctfd/challenges"),
        client.get("/api/v1/ctfd/challenges/11"),
        client.get("/api/v1/ctfd/challenges/11/files/0"),
    ]

    assert [response.status_code for response in responses] == [409, 409, 409]
    assert fake.calls == []


def test_ctfd_integration_client_rejects_untrusted_internal_urls_and_file_urls():
    settings = get_settings()
    with pytest.raises(HTTPException) as invalid_base:
        CtfdIntegrationClient(
            settings.model_copy(update={"ctfd_internal_url": "http://127.0.0.1:8000"})
        )
    assert invalid_base.value.status_code == 503

    ctfd = CtfdIntegrationClient(settings)
    with pytest.raises(HTTPException) as invalid_file:
        ctfd.open_attachment("http://169.254.169.254/latest/meta-data")
    assert invalid_file.value.status_code == 503

    with pytest.raises(HTTPException) as empty_file_token:
        ctfd.open_attachment("/files/capture.zip?token=")
    assert empty_file_token.value.status_code == 503

    with pytest.raises(HTTPException) as disallowed_extension:
        ctfd.open_attachment("/files/launch.html?token=signed-token")
    assert disallowed_extension.value.status_code == 415


def test_ctfd_service_outage_returns_a_safe_unavailable_error(monkeypatch):
    class BrokenClient:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def post(self, *_args, **_kwargs):
            import httpx

            raise httpx.ConnectError("private connection detail")

    monkeypatch.setattr(
        "app.services.ctfd.httpx.Client",
        lambda **_kwargs: BrokenClient(),
    )
    ctfd = CtfdIntegrationClient(get_settings())

    with pytest.raises(HTTPException) as unavailable:
        ctfd.request_json("/plugins/techgaule/challenges/list", {})

    assert unavailable.value.status_code == 503
    assert "private connection detail" not in unavailable.value.detail


def test_ctfd_service_rejects_malformed_success_response(monkeypatch):
    class FakeResponse:
        status_code = 200
        is_success = True

        @staticmethod
        def json():
            return {"success": True}

    class FakeClient:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def post(self, *_args, **_kwargs):
            return FakeResponse()

    monkeypatch.setattr(
        "app.services.ctfd.httpx.Client",
        lambda **_kwargs: FakeClient(),
    )
    ctfd = CtfdIntegrationClient(get_settings())

    with pytest.raises(HTTPException) as malformed:
        ctfd.request_json("/plugins/techgaule/challenges/list", {})

    assert malformed.value.status_code == 503


class FakeAttachmentResponse:
    status_code = 200

    def __init__(self, chunks=(), headers=None):
        self.chunks = chunks
        self.headers = headers or {}
        self.closed = False

    @property
    def is_success(self):
        return 200 <= self.status_code < 300

    def iter_bytes(self, chunk_size):
        assert chunk_size > 0
        yield from self.chunks

    def close(self):
        self.closed = True


class FakeAttachmentClient:
    def __init__(self, response):
        self.response = response
        self.closed = False
        self.request_options = None
        self.client_options = None

    def build_request(self, method, url):
        return method, url

    def send(self, request, stream=False):
        self.request_options = (request, stream)
        return self.response

    def close(self):
        self.closed = True


def _mock_attachment_client(monkeypatch, response):
    client = FakeAttachmentClient(response)

    def create_client(**kwargs):
        client.client_options = kwargs
        return client

    monkeypatch.setattr(
        "app.services.ctfd.httpx.Client",
        create_client,
    )
    return client


def test_ctfd_attachment_rejects_oversized_content_length(monkeypatch):
    response = FakeAttachmentResponse(
        headers={"content-length": str(CTFD_FILE_MAX_BYTES + 1)}
    )
    client = _mock_attachment_client(monkeypatch, response)
    ctfd = CtfdIntegrationClient(get_settings())

    with pytest.raises(HTTPException) as oversized:
        ctfd.open_attachment("/files/capture.zip?token=signed-token")

    assert oversized.value.status_code == 413
    assert response.closed
    assert client.closed


def test_ctfd_attachment_caps_streamed_bytes_without_content_length(monkeypatch):
    monkeypatch.setattr(
        "app.services.ctfd.CTFD_FILE_MAX_BYTES",
        4,
    )
    response = FakeAttachmentResponse(chunks=(b"1234", b"5"))
    client = _mock_attachment_client(monkeypatch, response)
    ctfd = CtfdIntegrationClient(get_settings())
    content, _, _ = ctfd.open_attachment(
        "/files/capture.zip?token=signed-token"
    )
    received = []

    with pytest.raises(HTTPException) as oversized:
        for chunk in content:
            received.append(chunk)

    assert b"".join(received) == b"1234"
    assert oversized.value.status_code == 413
    assert response.closed
    assert client.closed


def test_ctfd_attachment_caps_total_transfer_duration(monkeypatch):
    monkeypatch.setattr(
        "app.services.ctfd.CTFD_FILE_MAX_DURATION_SECONDS",
        1,
    )
    times = iter((0.0, 1.1))
    monkeypatch.setattr("app.services.ctfd.monotonic", lambda: next(times))
    response = FakeAttachmentResponse(chunks=(b"chunk",))
    client = _mock_attachment_client(monkeypatch, response)
    ctfd = CtfdIntegrationClient(get_settings())
    content, _, _ = ctfd.open_attachment(
        "/files/capture.zip?token=signed-token"
    )

    with pytest.raises(HTTPException) as timed_out:
        next(content)

    assert timed_out.value.status_code == 504
    assert response.closed
    assert client.closed


def test_ctfd_attachment_rejects_redirect_without_following(monkeypatch):
    response = FakeAttachmentResponse()
    response.status_code = 302
    client = _mock_attachment_client(monkeypatch, response)
    ctfd = CtfdIntegrationClient(get_settings())

    with pytest.raises(HTTPException) as redirected:
        ctfd.open_attachment("/files/capture.zip?token=signed-token")

    assert redirected.value.status_code == 503
    assert client.client_options["follow_redirects"] is False
    assert response.closed
    assert client.closed
