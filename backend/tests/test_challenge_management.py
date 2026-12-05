from io import BytesIO
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event
import uuid
import zipfile

from fastapi import HTTPException
import httpx
import pytest
from sqlalchemy import select

from app.api.routes.challenge_management import (
    get_ctfd_admin_client,
    publish_draft,
    recover_stale_publish,
    retry_publish_draft,
)
from app.modules.ctf.challenges import challenge_difficulty as _challenge_difficulty
from app.config import Settings, get_settings
from app.models import (
    AuditLog,
    ChallengeDraft,
    ChallengePublishAttempt,
    ChallengeReview,
    User,
    Permission,
    Role,
    RolePermission,
    UserRole,
    utcnow,
)
from app.services.challenge_content import (
    ALLOWED_ATTACHMENT_TYPES,
    decrypt_flag,
    render_safe_markdown,
    validate_attachment,
)
from app.services.ctfd_publisher import CtfdAdminClient

from conftest import csrf, register_and_verify


def _register_with_role(client, sender, Session, role_name: str, username: str) -> dict:
    user_data = register_and_verify(
        client,
        sender,
        email=f"{username}@example.com",
        username=username,
    )
    with Session() as db:
        user_role = db.scalar(
            select(Role).where(Role.scope == "platform", Role.name == role_name)
        )
        db.add(UserRole(user_id=uuid.UUID(user_data["id"]), role_id=user_role.id))
        db.commit()
    return user_data


def _login(client, username: str) -> None:
    response = client.post(
        "/api/v1/auth/login",
        headers=csrf(client),
        json={"login": f"{username}@example.com", "password": "StrongPassword!123"},
    )
    assert response.status_code == 200, response.text


def _payload(flag: str = "TechGaule{secret-value}") -> dict:
    return {
        "title": "Packet Trail",
        "short_description": "Find the hidden request in a capture.",
        "category": "Network Security",
        "difficulty": "intermediate",
        "description_markdown": "## Objective\nInspect the supplied packet capture and identify the request.",
        "walkthrough_markdown": "## Solution\nFollow the HTTP request in the capture and verify its response.",
        "learning_objectives": ["Read a basic packet capture"],
        "prerequisites": ["Basic networking"],
        "challenge_type": "standard",
        "point_value": 250,
        "flag": flag,
    }


def _create_draft(client, flag: str = "TechGaule{secret-value}") -> dict:
    response = client.post(
        "/api/v1/challenge-management/drafts",
        headers=csrf(client),
        json=_payload(flag),
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_draft_flag_is_encrypted_and_never_returned(api):
    client, sender, Session = api
    author = _register_with_role(client, sender, Session, "challenge_author", "challengeauthor")

    response = client.post(
        "/api/v1/challenge-management/drafts",
        headers=csrf(client),
        json=_payload(),
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["author_id"] == author["id"]
    assert body["has_flag"] is True
    assert body["walkthrough_markdown"] == _payload()["walkthrough_markdown"]
    assert "flag" not in body
    assert "TechGaule{secret-value}" not in response.text
    assert "<script" not in body["description_html"].lower()
    with Session() as db:
        draft = db.get(ChallengeDraft, uuid.UUID(body["id"]))
        assert draft is not None
        assert draft.flag_ciphertext != "TechGaule{secret-value}"
        assert decrypt_flag(draft.flag_ciphertext, get_settings()) == "TechGaule{secret-value}"
        assert db.scalar(select(AuditLog).where(AuditLog.target_id == body["id"])) is not None


def test_draft_requires_techgaule_flag_format_and_a_walkthrough(api):
    client, sender, Session = api
    _register_with_role(client, sender, Session, "challenge_author", "challengeauthor")

    invalid_flag = client.post(
        "/api/v1/challenge-management/drafts",
        headers=csrf(client),
        json=_payload("legacy{flag}"),
    )
    missing_walkthrough_payload = _payload()
    missing_walkthrough_payload.pop("walkthrough_markdown")
    missing_walkthrough = client.post(
        "/api/v1/challenge-management/drafts",
        headers=csrf(client),
        json=missing_walkthrough_payload,
    )

    assert invalid_flag.status_code == 422
    assert missing_walkthrough.status_code == 422


def test_only_author_can_edit_and_reviewers_cannot_self_approve(api):
    client, sender, Session = api
    _register_with_role(client, sender, Session, "challenge_author", "authorone")
    self_reviewer = _register_with_role(client, sender, Session, "super_admin", "reviewerone")
    _login(client, "reviewerone")
    draft = _create_draft(client)

    _login(client, "authorone")
    forbidden = client.patch(
        f"/api/v1/challenge-management/drafts/{draft['id']}",
        headers=csrf(client),
        json={"title": "Other person's challenge"},
    )
    assert forbidden.status_code == 404

    _login(client, "reviewerone")
    submitted = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/submit",
        headers=csrf(client),
    )
    assert submitted.status_code == 200, submitted.text
    assert client.get("/api/v1/challenge-management/reviews").json() == []
    _login(client, "reviewerone")

    decision = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/reviews",
        headers=csrf(client),
        json={"decision": "approved"},
    )
    assert decision.status_code == 403
    assert draft["author_id"] == self_reviewer["id"]


def test_rejection_is_terminal_and_is_preserved_in_review_history(api):
    client, sender, Session = api
    _register_with_role(client, sender, Session, "challenge_author", "authorsecond")
    _register_with_role(client, sender, Session, "challenge_reviewer", "reviewsecond")
    _login(client, "authorsecond")
    draft = _create_draft(client)

    submitted = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/submit",
        headers=csrf(client),
    )
    assert submitted.status_code == 200
    _login(client, "reviewsecond")
    rejected = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/reviews",
        headers=csrf(client),
        json={"decision": "rejected", "comment": "Clarify the expected input."},
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "rejected"
    assert rejected.json()["reviews"][0]["decision"] == "rejected"

    _login(client, "authorsecond")
    updated = client.patch(
        f"/api/v1/challenge-management/drafts/{draft['id']}",
        headers=csrf(client),
        json={"short_description": "Find and explain the hidden request."},
    )
    assert updated.status_code == 409
    resubmitted = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/submit",
        headers=csrf(client),
    )
    assert resubmitted.status_code == 409
    with Session() as db:
        assert len(db.scalars(select(ChallengeReview)).all()) == 1


def test_requested_changes_can_be_edited_and_resubmitted_for_review(api):
    client, sender, _ = api
    _register_with_role(client, sender, _, "challenge_author", "requestedchangesauthor")
    _register_with_role(client, sender, _, "challenge_reviewer", "requestedchangesreviewer")
    _login(client, "requestedchangesauthor")
    draft = _create_draft(client)

    submitted = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/submit",
        headers=csrf(client),
    )
    assert submitted.status_code == 200
    _login(client, "requestedchangesreviewer")
    changes = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/reviews",
        headers=csrf(client),
        json={"decision": "requested_changes", "comment": "Add the missing learning objective."},
    )
    assert changes.status_code == 200
    assert changes.json()["status"] == "changes_requested"

    _login(client, "requestedchangesauthor")
    edited = client.patch(
        f"/api/v1/challenge-management/drafts/{draft['id']}",
        headers=csrf(client),
        json={"short_description": "Updated explanation for the exercise."},
    )
    assert edited.status_code == 200
    resubmitted = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/submit",
        headers=csrf(client),
    )
    assert resubmitted.status_code == 200
    assert resubmitted.json()["status"] == "in_review"


class FakePublisher:
    def __init__(
        self,
        fail_at: str | None = None,
        started: Event | None = None,
        release: Event | None = None,
        block_hide: bool = False,
    ):
        self.fail_at = fail_at
        self.started = started
        self.release = release
        self.block_hide = block_hide
        self.created: list[dict] = []
        self.flags: list[tuple[int, str]] = []
        self.tags: list[tuple[int, str]] = []
        self.visible: list[int] = []
        self.hidden: list[int] = []
        self.files: list[tuple[int, str]] = []

    def create_challenge(self, **payload):
        if self.started is not None:
            self.started.set()
            if self.release is not None:
                self.release.wait(timeout=5)
        self.created.append(payload)
        return 700 + len(self.created)

    def add_static_flag(self, challenge_id: int, flag: str):
        if (challenge_id, flag) not in self.flags:
            self.flags.append((challenge_id, flag))
        if self.fail_at == "flag":
            self.fail_at = None
            raise HTTPException(status_code=503, detail="flag response was lost")

    def add_difficulty_tag(self, challenge_id: int, difficulty: str):
        if self.fail_at == "tag":
            raise HTTPException(status_code=503, detail="unavailable")
        if (challenge_id, difficulty) not in self.tags:
            self.tags.append((challenge_id, difficulty))

    def upload_attachment(self, challenge_id: int, *, location: str, **payload):
        if (challenge_id, location) not in self.files:
            self.files.append((challenge_id, location))
        if self.fail_at == "upload":
            self.fail_at = None
            raise HTTPException(status_code=503, detail="upload response was lost")

    def hide_challenge(self, challenge_id: int):
        if self.block_hide and self.started is not None:
            self.started.set()
            if self.release is not None:
                self.release.wait(timeout=5)
        self.hidden.append(challenge_id)
        if challenge_id in self.visible:
            self.visible.remove(challenge_id)

    def set_challenge_visible(self, challenge_id: int):
        self.visible.append(challenge_id)

    def get_challenge(self, challenge_id: int):
        return {
            "id": challenge_id,
            "state": "visible" if challenge_id in self.visible else "hidden",
            "name": "Packet Trail",
            "category": "Network Security",
            "value": 250,
        }


def _approve(client, draft_id: str, author_username: str, reviewer_username: str) -> None:
    _login(client, author_username)
    submitted = client.post(
        f"/api/v1/challenge-management/drafts/{draft_id}/submit",
        headers=csrf(client),
    )
    assert submitted.status_code == 200, submitted.text
    _login(client, reviewer_username)
    approved = client.post(
        f"/api/v1/challenge-management/drafts/{draft_id}/reviews",
        headers=csrf(client),
        json={"decision": "approved"},
    )
    assert approved.status_code == 200, approved.text


def test_publish_is_idempotent_and_removes_flag_ciphertext_after_confirmation(api):
    client, sender, Session = api
    _register_with_role(client, sender, Session, "challenge_author", "publishauthor")
    _register_with_role(client, sender, Session, "super_admin", "publishadmin")
    _login(client, "publishauthor")
    draft = _create_draft(client, "TechGaule{publish-me}")
    _approve(client, draft["id"], "publishauthor", "publishadmin")
    publisher = FakePublisher()
    client.app.dependency_overrides[get_ctfd_admin_client] = lambda: publisher

    published = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/publish",
        headers=csrf(client),
    )
    assert published.status_code == 200, published.text
    assert published.json()["status"] == "published"
    assert published.json()["publish_status"] == "published"
    assert published.json()["has_flag"] is False
    assert len(published.json()["publish_attempts"]) == 1
    assert published.json()["publish_attempts"][0]["outcome"] == "published"
    assert published.json()["publish_attempts"][0]["completed_at"] is not None
    assert "TechGaule{publish-me}" not in published.text
    assert publisher.created[0]["challenge_type"] == "standard"
    assert publisher.flags == [(701, "TechGaule{publish-me}")]
    assert publisher.tags == [(701, "intermediate")]
    assert publisher.visible == [701]
    with Session() as db:
        stored = db.get(ChallengeDraft, uuid.UUID(draft["id"]))
        assert stored.flag_ciphertext is None

    repeated = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/publish",
        headers=csrf(client),
    )
    assert repeated.status_code == 200, repeated.text
    assert len(publisher.created) == 1


def test_known_partial_publish_failure_can_resume_without_duplicate_creation(api):
    client, sender, Session = api
    _register_with_role(client, sender, Session, "challenge_author", "failureauthor")
    _register_with_role(client, sender, Session, "super_admin", "failureadmin")
    _login(client, "failureauthor")
    draft = _create_draft(client, "TechGaule{retain-until-confirmed}")
    _approve(client, draft["id"], "failureauthor", "failureadmin")
    publisher = FakePublisher(fail_at="tag")
    client.app.dependency_overrides[get_ctfd_admin_client] = lambda: publisher

    failed = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/publish",
        headers=csrf(client),
    )
    assert failed.status_code == 503
    with Session() as db:
        stored = db.get(ChallengeDraft, uuid.UUID(draft["id"]))
        assert stored.status == "publishing_failed"
        assert stored.publish_status == "failed"
        assert stored.flag_ciphertext is not None
        assert stored.ctfd_challenge_id == 701
        assert stored.publish_error_code == "ctfd_publish_failed"

    _login(client, "failureauthor")
    unauthorized_retry = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/publish/retry",
        headers=csrf(client),
    )
    assert unauthorized_retry.status_code == 403
    _login(client, "failureadmin")
    publisher.fail_at = None
    retry = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/publish/retry",
        headers=csrf(client),
    )
    assert retry.status_code == 200, retry.text
    assert retry.json()["status"] == "published"
    assert len(publisher.created) == 1
    assert [attempt["outcome"] for attempt in retry.json()["publish_attempts"]] == [
        "failed",
        "published",
    ]
    assert {
        event["event_type"] for event in retry.json()["audit_events"]
    } >= {
        "challenge.publish_retry_started",
        "challenge.publish_retry_succeeded",
    }


def test_flag_reconciliation_failure_retries_against_existing_ctfd_id(api):
    client, sender, Session = api
    _register_with_role(client, sender, Session, "challenge_author", "flagretryauthor")
    _register_with_role(client, sender, Session, "super_admin", "flagretryadmin")
    _login(client, "flagretryauthor")
    draft = _create_draft(client, "TechGaule{flag-reconciliation}")
    _approve(client, draft["id"], "flagretryauthor", "flagretryadmin")
    publisher = FakePublisher(fail_at="flag")
    client.app.dependency_overrides[get_ctfd_admin_client] = lambda: publisher
    _login(client, "flagretryadmin")

    failed = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/publish",
        headers=csrf(client),
    )
    assert failed.status_code == 503
    assert len(publisher.created) == 1
    assert publisher.flags == [(701, "TechGaule{flag-reconciliation}")]
    with Session() as db:
        stored = db.get(ChallengeDraft, uuid.UUID(draft["id"]))
        assert stored.status == "publishing_failed"
        assert stored.ctfd_challenge_id == 701

    retried = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/publish/retry",
        headers=csrf(client),
    )
    assert retried.status_code == 200, retried.text
    assert retried.json()["status"] == "published"
    assert len(publisher.created) == 1
    assert publisher.flags == [(701, "TechGaule{flag-reconciliation}")]


def test_retry_reuses_stable_ctfd_attachment_location_after_uncertain_upload(api):
    client, sender, Session = api
    _register_with_role(client, sender, Session, "challenge_author", "uploadretryauthor")
    _register_with_role(client, sender, Session, "super_admin", "uploadretryadmin")
    _login(client, "uploadretryauthor")
    draft = _create_draft(client)
    attached = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/attachments",
        headers=csrf(client),
        files={"file": ("notes.txt", b"safe text", "text/plain")},
    )
    assert attached.status_code == 201, attached.text
    _approve(client, draft["id"], "uploadretryauthor", "uploadretryadmin")
    publisher = FakePublisher(fail_at="upload")
    client.app.dependency_overrides[get_ctfd_admin_client] = lambda: publisher
    _login(client, "uploadretryadmin")

    failed = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/publish",
        headers=csrf(client),
    )
    assert failed.status_code == 503
    assert len(publisher.files) == 1
    retry = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/publish/retry",
        headers=csrf(client),
    )
    assert retry.status_code == 200, retry.text
    assert retry.json()["status"] == "published"
    assert len(publisher.files) == 1


def test_admin_dashboard_is_permission_scoped_and_filters_with_pagination(api):
    client, sender, Session = api
    _register_with_role(client, sender, Session, "challenge_author", "dashboardauthor")
    _register_with_role(client, sender, Session, "challenge_reviewer", "dashboardreviewer")
    _register_with_role(client, sender, Session, "super_admin", "dashboardadmin")
    _login(client, "dashboardauthor")
    first = _create_draft(client)
    second = _create_draft(client)

    assert client.get("/api/v1/challenge-management/admin/summary").status_code == 403
    assert client.get("/api/v1/challenge-management/admin/challenges").status_code == 403
    _login(client, "dashboardreviewer")
    assert client.get("/api/v1/challenge-management/admin/summary").status_code == 403

    _login(client, "dashboardadmin")
    summary = client.get("/api/v1/challenge-management/admin/summary")
    assert summary.status_code == 200, summary.text
    assert summary.json()["drafts"] == 2
    assert summary.json()["pending_reviews"] == 0
    page = client.get(
        "/api/v1/challenge-management/admin/challenges?search=Packet&status=draft&page=2&page_size=1"
    )
    assert page.status_code == 200, page.text
    assert page.json()["total"] == 2
    assert page.json()["page"] == 2
    assert len(page.json()["items"]) == 1
    assert "flag" not in page.json()["items"][0]
    assert {first["id"], second["id"]} >= {item["id"] for item in page.json()["items"]}


def test_archive_requires_publish_permission_and_invalid_publish_transition_is_rejected(api):
    client, sender, Session = api
    _register_with_role(client, sender, Session, "challenge_author", "archiveauthor")
    _register_with_role(client, sender, Session, "challenge_reviewer", "archivereviewer")
    _register_with_role(client, sender, Session, "super_admin", "archiveadmin")
    _login(client, "archiveauthor")
    draft = _create_draft(client)

    client_status = client.patch(
        f"/api/v1/challenge-management/drafts/{draft['id']}",
        headers=csrf(client),
        json={"title": "Changed status", "status": "published"},
    )
    assert client_status.status_code == 422

    unauthorized = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/archive",
        headers=csrf(client),
    )
    assert unauthorized.status_code == 403
    _login(client, "archivereviewer")
    unauthorized_reviewer = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/archive",
        headers=csrf(client),
    )
    assert unauthorized_reviewer.status_code == 403
    client.app.dependency_overrides[get_ctfd_admin_client] = lambda: FakePublisher()
    _login(client, "archiveadmin")
    invalid_transition = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/publish",
        headers=csrf(client),
    )
    assert invalid_transition.status_code == 409
    archived = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/archive",
        headers=csrf(client),
    )
    assert archived.status_code == 200, archived.text
    assert archived.json()["status"] == "archived"


def test_archiving_published_challenge_hides_but_does_not_delete_ctfd_record(api, monkeypatch):
    client, sender, Session = api
    _register_with_role(client, sender, Session, "challenge_author", "hideauthor")
    _register_with_role(client, sender, Session, "super_admin", "hideadmin")
    _login(client, "hideauthor")
    draft = _create_draft(client)
    _approve(client, draft["id"], "hideauthor", "hideadmin")
    publisher = FakePublisher()
    client.app.dependency_overrides[get_ctfd_admin_client] = lambda: publisher
    _login(client, "hideadmin")
    published = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/publish",
        headers=csrf(client),
    )
    assert published.status_code == 200, published.text

    monkeypatch.setattr(
        "app.api.routes.challenge_management.CtfdAdminClient",
        lambda settings: publisher,
    )
    archived = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/archive",
        headers=csrf(client),
    )
    assert archived.status_code == 200, archived.text
    assert archived.json()["status"] == "archived"
    assert publisher.hidden == [701]
    assert publisher.visible == []


def test_concurrent_publish_requests_only_start_one_ctfd_operation(api):
    client, sender, Session = api
    author = _register_with_role(client, sender, Session, "challenge_author", "raceauthor")
    administrator = _register_with_role(client, sender, Session, "super_admin", "raceadmin")
    _login(client, "raceauthor")
    draft = _create_draft(client)
    _approve(client, draft["id"], "raceauthor", "raceadmin")
    started = Event()
    release = Event()
    publisher = FakePublisher(started=started, release=release)
    draft_id = uuid.UUID(draft["id"])
    admin_id = uuid.UUID(administrator["id"])

    def run_publish():
        with Session() as db:
            user = db.get(User, admin_id)
            return publish_draft(draft_id, None, user, db, get_settings(), publisher)

    with ThreadPoolExecutor(max_workers=1) as executor:
        first = executor.submit(run_publish)
        assert started.wait(timeout=5)
        with Session() as db:
            user = db.get(User, admin_id)
            with pytest.raises(HTTPException) as conflict:
                publish_draft(draft_id, None, user, db, get_settings(), publisher)
        assert conflict.value.status_code == 409
        release.set()
        published = first.result(timeout=5)

    assert published.status == "published"
    assert len(publisher.created) == 1
    assert author["id"] == draft["author_id"]
    with Session() as db:
        attempts = db.scalars(
            select(ChallengePublishAttempt).where(
                ChallengePublishAttempt.draft_id == draft_id
            )
        ).all()
    assert len(attempts) == 1


def test_concurrent_administrator_retries_only_start_one_operation(api):
    client, sender, Session = api
    administrator = _register_with_role(client, sender, Session, "super_admin", "retryraceadmin")
    _register_with_role(client, sender, Session, "challenge_author", "retryraceauthor")
    _login(client, "retryraceauthor")
    draft = _create_draft(client)
    _approve(client, draft["id"], "retryraceauthor", "retryraceadmin")
    publisher = FakePublisher(fail_at="tag")
    client.app.dependency_overrides[get_ctfd_admin_client] = lambda: publisher
    _login(client, "retryraceadmin")
    failed = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/publish",
        headers=csrf(client),
    )
    assert failed.status_code == 503
    publisher.fail_at = None

    started = Event()
    release = Event()
    publisher.started = started
    publisher.release = release
    publisher.block_hide = True
    draft_id = uuid.UUID(draft["id"])
    admin_id = uuid.UUID(administrator["id"])

    def run_retry():
        with Session() as db:
            user = db.get(User, admin_id)
            return retry_publish_draft(
                draft_id,
                None,
                user,
                db,
                get_settings(),
                publisher,
            )

    with ThreadPoolExecutor(max_workers=1) as executor:
        first = executor.submit(run_retry)
        assert started.wait(timeout=5)
        with Session() as db:
            user = db.get(User, admin_id)
            with pytest.raises(HTTPException) as conflict:
                retry_publish_draft(
                    draft_id,
                    None,
                    user,
                    db,
                    get_settings(),
                    publisher,
                )
        assert conflict.value.status_code == 409
        release.set()
        published = first.result(timeout=5)

    assert published.status == "published"
    assert len(publisher.created) == 1
    with Session() as db:
        attempts = db.scalars(
            select(ChallengePublishAttempt).where(
                ChallengePublishAttempt.draft_id == draft_id
            )
        ).all()
    assert [attempt.outcome for attempt in attempts] == ["failed", "published"]


def test_stale_publish_recovery_quarantines_unknown_outcome_and_preserves_known_id(api):
    client, sender, Session = api
    author = _register_with_role(client, sender, Session, "challenge_author", "staleauthor")
    administrator = _register_with_role(client, sender, Session, "super_admin", "staleadmin")
    _login(client, "staleauthor")
    draft = _create_draft(client)
    _approve(client, draft["id"], "staleauthor", "staleadmin")
    stale_started = utcnow() - timedelta(minutes=6)
    draft_id = uuid.UUID(draft["id"])
    admin_id = uuid.UUID(administrator["id"])
    with Session() as db:
        stored = db.get(ChallengeDraft, draft_id)
        stored.status = "publishing"
        stored.publish_status = "pending"
        stored.publish_started_at = stale_started
        db.add(
            ChallengePublishAttempt(
                draft_id=draft_id,
                actor_user_id=admin_id,
                attempt_number=1,
                outcome="in_progress",
                created_at=stale_started,
                updated_at=stale_started,
            )
        )
        db.commit()

    _login(client, "staleauthor")
    active = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/publish/recover-stale",
        headers=csrf(client),
    )
    assert active.status_code == 403
    _login(client, "staleadmin")
    recovered = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/publish/recover-stale",
        headers=csrf(client),
    )
    assert recovered.status_code == 200, recovered.text
    assert recovered.json()["status"] == "reconciliation_required"
    assert recovered.json()["can_retry_publish"] is False
    assert recovered.json()["can_reconcile_publish"] is True
    with Session() as db:
        attempt = db.scalar(
            select(ChallengePublishAttempt).where(
                ChallengePublishAttempt.draft_id == draft_id
            )
        )
        events = db.scalars(
            select(AuditLog).where(AuditLog.target_id == draft["id"])
        ).all()
        assert attempt.outcome == "outcome_unknown"
        assert attempt.completed_at is not None
        assert "challenge.publish_reconciliation_required" in {
            event.event_type for event in events
        }

    repeated = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/publish/recover-stale",
        headers=csrf(client),
    )
    assert repeated.status_code == 409


def test_stale_publish_recovery_keeps_known_ctfd_id_retryable(api):
    client, sender, Session = api
    author = _register_with_role(client, sender, Session, "challenge_author", "staleknownauthor")
    administrator = _register_with_role(client, sender, Session, "super_admin", "staleknownadmin")
    _login(client, "staleknownauthor")
    draft = _create_draft(client)
    _approve(client, draft["id"], "staleknownauthor", "staleknownadmin")
    stale_started = utcnow() - timedelta(minutes=6)
    draft_id = uuid.UUID(draft["id"])
    admin_id = uuid.UUID(administrator["id"])
    with Session() as db:
        stored = db.get(ChallengeDraft, draft_id)
        stored.status = "publishing"
        stored.publish_status = "pending"
        stored.publish_started_at = stale_started
        stored.ctfd_challenge_id = 744
        db.add(
            ChallengePublishAttempt(
                draft_id=draft_id,
                actor_user_id=admin_id,
                attempt_number=1,
                outcome="in_progress",
                ctfd_challenge_id=744,
                created_at=stale_started,
                updated_at=stale_started,
            )
        )
        db.commit()

    _login(client, "staleknownadmin")
    stale_detail = client.get(
        f"/api/v1/challenge-management/admin/challenges/{draft['id']}"
    )
    assert stale_detail.status_code == 200
    assert stale_detail.json()["can_recover_publish"] is True
    recovered = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/publish/recover-stale",
        headers=csrf(client),
    )
    assert recovered.status_code == 200, recovered.text
    assert recovered.json()["status"] == "publishing_failed"
    assert recovered.json()["ctfd_challenge_id"] == 744
    assert recovered.json()["can_retry_publish"] is True
    assert recovered.json()["publish_attempts"][0]["outcome"] == "failed"


def test_late_ctfd_create_response_after_recovery_preserves_id_and_allows_safe_retry(api):
    client, sender, Session = api
    administrator = _register_with_role(client, sender, Session, "super_admin", "lateadmin")
    _register_with_role(client, sender, Session, "challenge_author", "lateauthor")
    _login(client, "lateauthor")
    draft = _create_draft(client)
    _approve(client, draft["id"], "lateauthor", "lateadmin")
    started = Event()
    release = Event()
    publisher = FakePublisher(started=started, release=release)
    draft_id = uuid.UUID(draft["id"])
    admin_id = uuid.UUID(administrator["id"])

    def run_publish():
        with Session() as db:
            user = db.get(User, admin_id)
            return publish_draft(draft_id, None, user, db, get_settings(), publisher)

    with ThreadPoolExecutor(max_workers=1) as executor:
        first = executor.submit(run_publish)
        assert started.wait(timeout=5)
        stale_time = utcnow() - timedelta(minutes=6)
        with Session() as db:
            attempt = db.scalar(
                select(ChallengePublishAttempt).where(
                    ChallengePublishAttempt.draft_id == draft_id
                )
            )
            attempt.updated_at = stale_time
            db.commit()
        with Session() as db:
            user = db.get(User, admin_id)
            recovered = recover_stale_publish(draft_id, None, user, db)
            assert recovered.status == "reconciliation_required"
        release.set()
        with pytest.raises(HTTPException) as late_response:
            first.result(timeout=5)

    assert late_response.value.status_code == 409
    with Session() as db:
        stored = db.get(ChallengeDraft, draft_id)
        attempt = db.scalar(
            select(ChallengePublishAttempt).where(
                ChallengePublishAttempt.draft_id == draft_id
            )
        )
        events = db.scalars(select(AuditLog).where(AuditLog.target_id == draft["id"])).all()
        assert stored.status == "publishing_failed"
        assert stored.ctfd_challenge_id == 701
        assert attempt.outcome == "failed"
        assert attempt.ctfd_challenge_id == 701
        assert "challenge.publish_late_ctfd_id_recorded" in {
            event.event_type for event in events
        }

    with Session() as db:
        user = db.get(User, admin_id)
        published = retry_publish_draft(
            draft_id,
            None,
            user,
            db,
            get_settings(),
            publisher,
        )
    assert published.status == "published"
    assert len(publisher.created) == 1


def test_unknown_ctfd_create_outcome_is_not_retryable_and_history_is_redacted(api):
    client, sender, Session = api
    secret_flag = "TechGaule{never-log-this-value}"
    _register_with_role(client, sender, Session, "challenge_author", "unknownauthor")
    _register_with_role(client, sender, Session, "super_admin", "unknownadmin")
    _login(client, "unknownauthor")
    draft = _create_draft(client, secret_flag)
    edited = client.patch(
        f"/api/v1/challenge-management/drafts/{draft['id']}",
        headers=csrf(client),
        json={"short_description": "Updated before review."},
    )
    assert edited.status_code == 200, edited.text
    _approve(client, draft["id"], "unknownauthor", "unknownadmin")

    class CreateUnavailable(FakePublisher):
        def create_challenge(self, **payload):
            self.created.append(payload)
            raise HTTPException(status_code=503, detail=secret_flag)

    publisher = CreateUnavailable()
    client.app.dependency_overrides[get_ctfd_admin_client] = lambda: publisher
    _login(client, "unknownadmin")
    failed = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/publish",
        headers=csrf(client),
    )
    assert failed.status_code == 503
    assert secret_flag not in failed.text
    current = client.get(f"/api/v1/challenge-management/admin/challenges/{draft['id']}")
    assert current.status_code == 200
    assert current.json()["status"] == "reconciliation_required"
    assert current.json()["can_retry_publish"] is False
    assert current.json()["can_reconcile_publish"] is True
    assert current.json()["publish_attempts"][0]["outcome"] == "outcome_unknown"
    assert {
        event["event_type"] for event in current.json()["audit_events"]
    } >= {
        "challenge.publish_started",
        "challenge.publish_failed",
        "challenge.publish_reconciliation_required",
    }
    assert secret_flag not in current.text
    assert len(publisher.created) == 1

    _login(client, "unknownauthor")
    unauthorized = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/publish/reconcile",
        headers=csrf(client),
        json={"ctfd_challenge_id": 701, "confirm_unique_match": True},
    )
    assert unauthorized.status_code == 403
    _login(client, "unknownadmin")

    class ReconciliationUnavailable(FakePublisher):
        def get_challenge(self, challenge_id: int):
            raise HTTPException(status_code=503, detail=secret_flag)

    client.app.dependency_overrides[get_ctfd_admin_client] = (
        lambda: ReconciliationUnavailable()
    )
    unavailable = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/publish/reconcile",
        headers=csrf(client),
        json={"ctfd_challenge_id": 701, "confirm_unique_match": True},
    )
    assert unavailable.status_code == 503
    assert secret_flag not in unavailable.text
    still_quarantined = client.get(
        f"/api/v1/challenge-management/admin/challenges/{draft['id']}"
    )
    assert still_quarantined.json()["status"] == "reconciliation_required"

    wrong_match = FakePublisher()
    wrong_match.get_challenge = lambda challenge_id: {
        "id": challenge_id,
        "state": "hidden",
        "name": "Unrelated challenge",
        "category": "Network Security",
        "value": 250,
    }
    client.app.dependency_overrides[get_ctfd_admin_client] = lambda: wrong_match
    mismatched = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/publish/reconcile",
        headers=csrf(client),
        json={"ctfd_challenge_id": 702, "confirm_unique_match": True},
    )
    assert mismatched.status_code == 409
    assert "Unrelated challenge" not in mismatched.text

    client.app.dependency_overrides[get_ctfd_admin_client] = lambda: publisher
    reconciled = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/publish/reconcile",
        headers=csrf(client),
        json={"ctfd_challenge_id": 701, "confirm_unique_match": True},
    )
    assert reconciled.status_code == 200, reconciled.text
    assert reconciled.json()["status"] == "publishing_failed"
    assert reconciled.json()["ctfd_challenge_id"] == 701
    assert reconciled.json()["can_retry_publish"] is True
    assert "challenge.publish_reconciled" in {
        event["event_type"] for event in reconciled.json()["audit_events"]
    }
    retry = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/publish/retry",
        headers=csrf(client),
    )
    assert retry.status_code == 200, retry.text
    assert retry.json()["status"] == "published"
    assert len(publisher.created) == 1
    assert secret_flag not in retry.text
    with Session() as db:
        events = db.scalars(select(AuditLog).where(AuditLog.target_id == draft["id"])).all()
        attempts = db.scalars(
            select(ChallengePublishAttempt).where(
                ChallengePublishAttempt.draft_id == uuid.UUID(draft["id"])
            )
        ).all()
    assert {event.event_type for event in events} >= {
        "challenge.draft_created",
        "challenge.draft_updated",
        "challenge.submitted_for_review",
        "challenge.review_approved",
        "challenge.publish_started",
        "challenge.publish_failed",
        "challenge.publish_reconciliation_required",
        "challenge.publish_reconciliation_requested",
        "challenge.publish_reconciliation_failed",
        "challenge.publish_reconciled",
        "challenge.publish_retry_started",
        "challenge.publish_retry_succeeded",
    }
    assert secret_flag not in repr(events)
    assert secret_flag not in repr(attempts)


def test_ctfd_status_verification_and_unavailable_response_are_audited(api):
    client, sender, Session = api
    _register_with_role(client, sender, Session, "challenge_author", "verifyauthor")
    _register_with_role(client, sender, Session, "super_admin", "verifyadmin")
    _login(client, "verifyauthor")
    draft = _create_draft(client)
    _approve(client, draft["id"], "verifyauthor", "verifyadmin")
    publisher = FakePublisher()
    client.app.dependency_overrides[get_ctfd_admin_client] = lambda: publisher
    _login(client, "verifyadmin")
    published = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/publish",
        headers=csrf(client),
    )
    assert published.status_code == 200, published.text

    class CtfDown(FakePublisher):
        def get_challenge(self, challenge_id: int):
            raise HTTPException(status_code=503, detail="unavailable")

    client.app.dependency_overrides[get_ctfd_admin_client] = lambda: CtfDown()
    unavailable = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/verify-ctfd",
        headers=csrf(client),
    )
    assert unavailable.status_code == 503
    assert "unavailable" not in unavailable.text
    with Session() as db:
        events = db.scalars(select(AuditLog).where(AuditLog.target_id == draft["id"])).all()
    assert "challenge.ctfd_verification_requested" in {event.event_type for event in events}
    assert "challenge.ctfd_verification_failed" in {event.event_type for event in events}


def test_attachment_validation_rejects_mismatched_magic_and_unsafe_names():
    try:
        validate_attachment("../../outside.txt", b"safe text")
    except HTTPException as error:
        assert error.status_code == 400
    else:
        raise AssertionError("A path-containing filename was accepted.")

    try:
        validate_attachment("capture.png", b"not a PNG")
    except HTTPException as error:
        assert error.status_code == 415
    else:
        raise AssertionError("Mismatched attachment content was accepted.")

    archive = BytesIO()
    with zipfile.ZipFile(archive, "w") as zipped:
        zipped.writestr("../escape.txt", "unsafe")
    try:
        validate_attachment("capture.zip", archive.getvalue())
    except HTTPException as error:
        assert error.status_code == 415
    else:
        raise AssertionError("A ZIP traversal entry was accepted.")

    validated = validate_attachment("notes.txt", b"safe text\n")
    assert validated.media_type == "text/plain"
    assert len(validated.sha256_hex) == 64

    for filename, content in (
        ("capture.pcap", b"\xd4\xc3\xb2\xa1" + b"\x00" * 20),
        ("capture.pcapng", b"\x0a\x0d\x0d\x0a" + b"\x00" * 24),
        ("payload.elf", b"\x7fELF" + b"\x00" * 12),
        ("payload.exe", b"MZ" + b"\x00" * 58 + b"\x40\x00\x00\x00PE\x00\x00"),
        ("payload.bin", b"\x00\x01\x02"),
    ):
        validated = validate_attachment(filename, content)
        assert validated.filename == filename
        assert validated.media_type == ALLOWED_ATTACHMENT_TYPES[
            filename[filename.rfind("."):].lower()
        ]

    try:
        validate_attachment("capture.pcap", b"not a capture")
    except HTTPException as error:
        assert error.status_code == 415
    else:
        raise AssertionError("A malformed PCAP attachment was accepted.")


def test_published_difficulty_tags_use_product_labels_and_read_legacy_values():
    assert _challenge_difficulty({}, ["difficulty:intermediate"]) == "Intermediate"
    assert _challenge_difficulty({}, ["difficulty:advanced"]) == "Advanced"
    assert _challenge_difficulty({}, ["difficulty:medium"]) == "Intermediate"
    assert _challenge_difficulty({}, ["difficulty:hard"]) == "Advanced"


def test_safe_markdown_removes_html_and_unsafe_links():
    rendered = render_safe_markdown(
        'Read [this](javascript:alert(1)). <img src="https://tracker.example/pixel">'
    )
    assert '<a href="javascript:' not in rendered
    assert "<img" not in rendered
    assert "<script" not in rendered


def test_attachment_endpoint_enforces_count_and_serves_owner_only_files(api):
    client, sender, Session = api
    _register_with_role(client, sender, Session, "challenge_author", "attachmentauthor")
    draft = _create_draft(client)

    for index in range(5):
        response = client.post(
            f"/api/v1/challenge-management/drafts/{draft['id']}/attachments",
            headers=csrf(client),
            files={"file": (f"notes-{index}.txt", b"safe text", "text/plain")},
        )
        assert response.status_code == 201, response.text
        if index == 0:
            attachment_id = response.json()["id"]

    blocked = client.post(
        f"/api/v1/challenge-management/drafts/{draft['id']}/attachments",
        headers=csrf(client),
        files={"file": ("extra.txt", b"safe text", "text/plain")},
    )
    assert blocked.status_code == 409

    download = client.get(
        f"/api/v1/challenge-management/drafts/{draft['id']}/attachments/{attachment_id}/download"
    )
    assert download.status_code == 200
    assert download.content == b"safe text"
    assert download.headers["content-disposition"].startswith("attachment;")


def test_ctfd_admin_publisher_uses_fixed_authenticated_payloads(monkeypatch):
    requests = []

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/api/v1/challenges":
            return httpx.Response(200, json={"success": True, "data": {"id": 88}})
        if request.url.path == "/api/v1/challenges/88":
            return httpx.Response(
                200,
                json={
                    "success": True,
                    "data": {
                        "id": 88,
                        "state": "visible",
                        "name": "Packet Trail",
                        "category": "Network Security",
                        "value": 250,
                    },
                },
            )
        if request.method == "GET" and request.url.path in {"/api/v1/flags", "/api/v1/tags"}:
            return httpx.Response(200, json={"success": True, "data": []})
        return httpx.Response(200, json={"success": True, "data": {}})

    transport = httpx.MockTransport(handle)
    original_client = httpx.Client
    monkeypatch.setattr(
        "app.services.ctfd_publisher.httpx.Client",
        lambda **kwargs: original_client(transport=transport, **kwargs),
    )
    client = CtfdAdminClient(
        Settings(
            _env_file=None,
            ctfd_internal_url="http://ctfd:8000",
            ctfd_admin_token="test-ctfd-admin-token-with-at-least-32-characters",
        )
    )

    challenge_id = client.create_challenge(
        title="Packet Trail",
        description="<p>Inspect the capture.</p>",
        category="Network Security",
        point_value=250,
        challenge_type="standard",
    )
    client.add_static_flag(challenge_id, "TechGaule{secret}")
    client.add_difficulty_tag(challenge_id, "advanced")
    client.upload_attachment(
        challenge_id,
        filename="notes.txt",
        content=b"safe text",
        media_type="text/plain",
        location="tg-draft/notes.txt",
    )
    client.set_challenge_visible(challenge_id)
    assert client.get_challenge(challenge_id)["state"] == "visible"

    assert challenge_id == 88
    assert all(
        request.headers["authorization"] == "Token test-ctfd-admin-token-with-at-least-32-characters"
        for request in requests
    )
    challenge_payload = json.loads(requests[0].content)
    assert challenge_payload == {
        "name": "Packet Trail",
        "description": "<p>Inspect the capture.</p>",
        "category": "Network Security",
        "value": 250,
        "type": "standard",
        "state": "hidden",
    }
    flag_get = next(request for request in requests if request.url.path == "/api/v1/flags" and request.method == "GET")
    assert flag_get.url.params["challenge_id"] == "88"
    flag_post = next(request for request in requests if request.url.path == "/api/v1/flags" and request.method == "POST")
    assert json.loads(flag_post.content)["content"] == "TechGaule{secret}"
    tag_post = next(request for request in requests if request.url.path == "/api/v1/tags" and request.method == "POST")
    assert json.loads(tag_post.content)["value"] == "difficulty:advanced"
    file_post = next(request for request in requests if request.url.path == "/api/v1/files")
    assert file_post.headers["content-type"].startswith("multipart/form-data;")
    assert b"tg-draft/notes.txt" in file_post.content
    visible_post = next(
        request
        for request in requests
        if request.method == "PATCH" and request.url.path == "/api/v1/challenges/88"
    )
    assert json.loads(visible_post.content) == {"state": "visible"}


def test_ctfd_flag_and_tag_reconciliation_prevents_duplicate_records(monkeypatch):
    flags = []
    tags = []
    requests = []

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/api/v1/flags" and request.method == "GET":
            return httpx.Response(200, json={"success": True, "data": flags})
        if request.url.path == "/api/v1/tags" and request.method == "GET":
            return httpx.Response(200, json={"success": True, "data": tags})
        if request.url.path == "/api/v1/flags":
            flags.append(json.loads(request.content))
        if request.url.path == "/api/v1/tags":
            tags.append(json.loads(request.content))
        return httpx.Response(200, json={"success": True, "data": {}})

    transport = httpx.MockTransport(handle)
    original_client = httpx.Client
    monkeypatch.setattr(
        "app.services.ctfd_publisher.httpx.Client",
        lambda **kwargs: original_client(transport=transport, **kwargs),
    )
    client = CtfdAdminClient(
        Settings(
            _env_file=None,
            ctfd_internal_url="http://ctfd:8000",
            ctfd_admin_token="test-ctfd-admin-token-with-at-least-32-characters",
        )
    )

    client.add_static_flag(88, "TechGaule{secret}")
    client.add_static_flag(88, "TechGaule{secret}")
    client.add_difficulty_tag(88, "advanced")
    client.add_difficulty_tag(88, "advanced")

    assert len(flags) == 1
    assert len(tags) == 1
    assert sum(request.url.path == "/api/v1/flags" and request.method == "POST" for request in requests) == 1
    assert sum(request.url.path == "/api/v1/tags" and request.method == "POST" for request in requests) == 1
