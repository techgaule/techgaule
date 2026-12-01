import uuid

from sqlalchemy import select

from app.models import (
    CtfdSsoGrant,
    CtfdTeamMapping,
    CtfdUserMapping,
    TeamMember,
    User,
    utcnow,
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
    assert expired.status_code == 401
    assert unauthenticated.status_code == 401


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
