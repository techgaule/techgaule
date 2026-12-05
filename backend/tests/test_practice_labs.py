from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models import LabCategory, Role, User, UserRole
from conftest import csrf, register_and_verify


def _grant_role(Session, username: str, role_name: str) -> str:
    with Session() as db:
        user = db.scalar(select(User).where(User.username == username))
        role = db.scalar(
            select(Role).where(Role.scope == "platform", Role.name == role_name)
        )
        db.add(UserRole(user_id=user.id, role_id=role.id))
        db.commit()
        return str(user.id)


def _add_category(Session) -> None:
    with Session() as db:
        if db.scalar(select(LabCategory.id).where(LabCategory.slug == "networking")) is None:
            db.add(
                LabCategory(
                    slug="networking",
                    name="Networking",
                    description="Network fundamentals and analysis.",
                )
            )
        db.commit()


def _lab_payload(slug: str = "packet-basics", *, prerequisites=None) -> dict:
    return {
        "slug": slug,
        "category_slug": "networking",
        "title": "Packet Basics",
        "summary": "Read a small packet capture.",
        "description_markdown": "Practice identifying packet metadata.",
        "learning_objectives": ["Identify source and destination addresses."],
        "required_knowledge": ["Basic networking terminology."],
        "instructions_markdown": "Inspect the example and answer the checkpoints.",
        "difficulty": "beginner",
        "estimated_minutes": 15,
        "prerequisites": prerequisites or [],
        "checkpoints": [
            {
                "title": "Protocol",
                "prompt": "Which protocol is shown?",
                "is_required": True,
                "answer": "TCP",
            },
            {
                "title": "Optional reflection",
                "prompt": "Name one other useful packet field.",
                "is_required": False,
                "answer": "ttl",
            },
        ],
    }


def _create_lab(client: TestClient, slug: str = "packet-basics", *, prerequisites=None) -> dict:
    response = client.post(
        "/api/v1/labs/admin/labs",
        headers=csrf(client),
        json=_lab_payload(slug, prerequisites=prerequisites),
    )
    assert response.status_code == 201, response.text
    return response.json()


def _publish(client: TestClient, version_id: str):
    return client.post(
        f"/api/v1/labs/admin/versions/{version_id}/publish",
        headers=csrf(client),
    )


def _unpublish(client: TestClient, version_id: str):
    return client.post(
        f"/api/v1/labs/admin/versions/{version_id}/unpublish",
        headers=csrf(client),
    )


def test_labs_are_hidden_until_admin_publishes_and_required_checkpoints_complete(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    _grant_role(Session, "learner", "lab_author")
    _add_category(Session)

    draft = _create_lab(client)
    version_id = draft["version"]["id"]
    assert "TCP" not in str(draft)
    assert draft["version"]["checkpoints"][0]["has_answer"] is True
    assert client.get("/api/v1/labs").json()["items"] == []
    assert client.get("/api/v1/labs/packet-basics").status_code == 404
    assert _publish(client, version_id).status_code == 403

    _grant_role(Session, "learner", "super_admin")
    published = _publish(client, version_id)
    assert published.status_code == 200, published.text
    catalogue = client.get("/api/v1/labs?difficulty=beginner")
    assert catalogue.status_code == 200
    assert catalogue.json()["items"][0]["slug"] == "packet-basics"
    assert catalogue.json()["items"][0]["is_completed"] is False

    detail = client.get("/api/v1/labs/packet-basics").json()
    required, optional = detail["checkpoints"]
    started = client.post(
        "/api/v1/labs/packet-basics/attempts",
        headers=csrf(client),
    )
    assert started.status_code == 200
    attempt_id = started.json()["attempt_id"]

    wrong = client.post(
        f"/api/v1/labs/attempts/{attempt_id}/submissions",
        headers=csrf(client),
        json={"checkpoint_id": required["id"], "answer": "UDP"},
    )
    assert wrong.status_code == 200
    assert wrong.json()["correct"] is False
    solved = client.post(
        f"/api/v1/labs/attempts/{attempt_id}/submissions",
        headers=csrf(client),
        json={"checkpoint_id": required["id"], "answer": "TCP"},
    )
    assert solved.status_code == 200
    assert solved.json()["correct"] is True
    assert solved.json()["completed"] is True
    assert solved.json()["completed_required_checkpoints"] == 1
    assert solved.json()["required_checkpoints"] == 1

    workspace = client.get(f"/api/v1/labs/attempts/{attempt_id}").json()
    assert workspace["lab"]["checkpoints"][0]["solved"] is True
    assert workspace["lab"]["checkpoints"][1]["solved"] is False
    assert client.get("/api/v1/labs?solved=solved").json()["items"][0]["slug"] == "packet-basics"
    progress = client.get("/api/v1/labs/my-progress").json()
    assert progress["summary"]["completed"] == 1
    assert progress["completed"][0]["version_number"] == 1
    replay = client.post(
        "/api/v1/labs/packet-basics/attempts",
        headers=csrf(client),
    )
    replay_id = replay.json()["attempt_id"]
    replay_completion = client.post(
        f"/api/v1/labs/attempts/{replay_id}/submissions",
        headers=csrf(client),
        json={"checkpoint_id": required["id"], "answer": "TCP"},
    )
    assert replay_completion.status_code == 200
    assert replay_completion.json()["completed"] is True
    assert client.get("/api/v1/labs/my-progress").json()["summary"]["completed"] == 1
    assert _unpublish(client, version_id).status_code == 200
    assert client.get("/api/v1/labs").json()["items"] == []
    assert client.get("/api/v1/labs/packet-basics").status_code == 404
    assert client.get(f"/api/v1/labs/attempts/{attempt_id}").status_code == 200


def test_lab_attempts_are_private_and_bound_to_their_published_version(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    _grant_role(Session, "learner", "lab_author")
    _grant_role(Session, "learner", "super_admin")
    _add_category(Session)
    draft = _create_lab(client)
    version_id = draft["version"]["id"]
    assert _publish(client, version_id).status_code == 200
    detail = client.get("/api/v1/labs/packet-basics").json()
    attempt = client.post(
        "/api/v1/labs/packet-basics/attempts",
        headers=csrf(client),
    ).json()

    with TestClient(client.app) as other_client:
        register_and_verify(
            other_client,
            sender,
            email="other@example.com",
            username="other",
        )
        attempt_url = f"/api/v1/labs/attempts/{attempt['attempt_id']}"
        assert other_client.get(attempt_url).status_code == 404
        response = other_client.post(
            f"{attempt_url}/submissions",
            headers=csrf(other_client),
            json={"checkpoint_id": detail["checkpoints"][0]["id"], "answer": "TCP"},
        )
        assert response.status_code == 404

    assert client.get(f"/api/v1/labs/attempts/{attempt['attempt_id']}").json()["lab"]["id"] == detail["id"]


def test_historical_completion_remains_valid_for_new_version_prerequisites(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    _grant_role(Session, "learner", "lab_author")
    _grant_role(Session, "learner", "super_admin")
    _add_category(Session)

    first = _create_lab(client, "intro-packets")
    first_id = first["id"]
    first_version = first["version"]["id"]
    assert _publish(client, first_version).status_code == 200
    first_detail = client.get("/api/v1/labs/intro-packets").json()
    attempt = client.post(
        "/api/v1/labs/intro-packets/attempts",
        headers=csrf(client),
    ).json()
    required_checkpoint = first_detail["checkpoints"][0]["id"]
    completed = client.post(
        f"/api/v1/labs/attempts/{attempt['attempt_id']}/submissions",
        headers=csrf(client),
        json={"checkpoint_id": required_checkpoint, "answer": "TCP"},
    )
    assert completed.status_code == 200
    assert completed.json()["completed"] is True

    revised_payload = _lab_payload("intro-packets")
    revised_payload.pop("slug")
    revised_payload["title"] = "Packet Basics Updated"
    new_version = client.post(
        f"/api/v1/labs/admin/labs/{first_id}/versions",
        headers=csrf(client),
        json=revised_payload,
    )
    assert new_version.status_code == 201, new_version.text
    assert _publish(client, new_version.json()["version"]["id"]).status_code == 200
    assert client.get("/api/v1/labs?solved=solved").json()["items"][0]["version_number"] == 2
    pinned_attempt = client.get(f"/api/v1/labs/attempts/{attempt['attempt_id']}").json()
    assert pinned_attempt["lab"]["title"] == "Packet Basics"
    assert pinned_attempt["lab"]["version_number"] == 1

    dependent = _create_lab(client, "follow-up-packets", prerequisites=[first_id])
    assert _publish(client, dependent["version"]["id"]).status_code == 200
    dependent_detail = client.get("/api/v1/labs/follow-up-packets")
    assert dependent_detail.status_code == 200
    assert dependent_detail.json()["can_start"] is True
    assert dependent_detail.json()["prerequisites"][0]["is_completed"] is True


def test_author_without_publish_permission_cannot_publish_or_retire(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    _grant_role(Session, "learner", "lab_author")
    _add_category(Session)
    draft = _create_lab(client)

    assert _publish(client, draft["version"]["id"]).status_code == 403

    _grant_role(Session, "learner", "super_admin")
    assert _publish(client, draft["version"]["id"]).status_code == 200
    assert _unpublish(client, draft["version"]["id"]).status_code == 200


def test_publisher_without_author_permission_can_only_publish(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    _grant_role(Session, "learner", "lab_author")
    _add_category(Session)
    draft = _create_lab(client)

    with TestClient(client.app) as publisher:
        register_and_verify(publisher, sender, email="publisher@example.com", username="publisher")
        _grant_role(Session, "publisher", "lab_publisher")
        publish = _publish(publisher, draft["version"]["id"])
        assert publish.status_code == 200

        create = publisher.post(
            "/api/v1/labs/admin/labs",
            headers=csrf(publisher),
            json=_lab_payload("publisher-draft"),
        )
        assert create.status_code == 403


def test_published_version_is_immutable(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    _grant_role(Session, "learner", "lab_author")
    _grant_role(Session, "learner", "super_admin")
    _add_category(Session)
    draft = _create_lab(client)
    assert _publish(client, draft["version"]["id"]).status_code == 200

    payload = _lab_payload()
    payload.pop("slug")
    payload["title"] = "Changed title"
    update = client.put(
        f"/api/v1/labs/admin/versions/{draft['version']['id']}",
        headers=csrf(client),
        json=payload,
    )
    assert update.status_code == 409


def test_author_cannot_edit_another_authors_draft_or_manage_categories(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    _grant_role(Session, "learner", "lab_author")
    _add_category(Session)
    draft = _create_lab(client)

    with TestClient(client.app) as other_client:
        register_and_verify(
            other_client,
            sender,
            email="second@example.com",
            username="second",
        )
        update_payload = _lab_payload()
        update_payload.pop("slug")
        _grant_role(Session, "second", "lab_author")
        response = other_client.put(
            f"/api/v1/labs/admin/versions/{draft['version']['id']}",
            headers=csrf(other_client),
            json=update_payload,
        )
        assert response.status_code == 404
        assert other_client.get("/api/v1/labs/admin/categories").status_code == 403


def test_platform_admin_can_grant_and_revoke_lab_author_role(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    _grant_role(Session, "learner", "super_admin")

    with TestClient(client.app) as author_client:
        register_and_verify(
            author_client,
            sender,
            email="new-author@example.com",
            username="newauthor",
        )
        grant = client.post(
            "/api/v1/labs/admin/authors",
            headers=csrf(client),
            json={"username": "newauthor"},
        )
        assert grant.status_code == 200
        assert author_client.get("/api/v1/labs/admin/capabilities").json()["can_author"] is True
        assert client.get("/api/v1/labs/admin/authors").json()["items"][0]["username"] == "newauthor"

        revoked = client.delete(
            f"/api/v1/labs/admin/authors/{grant.json()['id']}",
            headers=csrf(client),
        )
        assert revoked.status_code == 200
        assert author_client.get("/api/v1/labs/admin/capabilities").json()["can_author"] is False


def test_published_prerequisites_cannot_create_cycles(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    _grant_role(Session, "learner", "lab_author")
    _grant_role(Session, "learner", "super_admin")
    _add_category(Session)

    first = _create_lab(client, "first-lab")
    assert _publish(client, first["version"]["id"]).status_code == 200
    second = _create_lab(client, "second-lab", prerequisites=[first["id"]])
    assert _publish(client, second["version"]["id"]).status_code == 200

    revised_first = _lab_payload("first-lab", prerequisites=[second["id"]])
    revised_first.pop("slug")
    new_version = client.post(
        f"/api/v1/labs/admin/labs/{first['id']}/versions",
        headers=csrf(client),
        json=revised_first,
    )
    assert new_version.status_code == 201
    published = _publish(client, new_version.json()["version"]["id"])
    assert published.status_code == 422
    assert client.get("/api/v1/labs/first-lab").json()["version_number"] == 1
