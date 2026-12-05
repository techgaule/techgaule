import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.api.routes.organizations import _transition_invitation
from app.models import (
    Organization,
    OrganizationInvitation,
    OrganizationMember,
    Role,
    Team,
    TeamInvitation,
    TeamMember,
    User,
)

from conftest import csrf, register_and_verify


def test_organization_membership_is_scoped_and_roles_cannot_be_profile_edited(api):
    client, sender, Session = api
    register_and_verify(client, sender)

    created = client.post(
        "/api/v1/organizations",
        headers=csrf(client),
        json={"name": "Learner Group", "slug": "learner-group"},
    )
    assert created.status_code == 201
    organization_id = created.json()["id"]
    assert created.json()["role"] == "owner"
    assert client.get(f"/api/v1/organizations/{organization_id}").status_code == 200
    dashboard = client.get("/api/v1/users/me/dashboard")
    assert dashboard.status_code == 200
    assert dashboard.json()["organization_count"] == 1
    assert dashboard.json()["organization_roles"] == ["owner"]

    changed = client.patch(
        "/api/v1/auth/me",
        headers=csrf(client),
        json={"biography": "Learning safely."},
    )
    assert changed.status_code == 200
    escalation = client.patch(
        "/api/v1/auth/me",
        headers=csrf(client),
        json={"role": "super_admin"},
    )
    assert escalation.status_code == 422

    with Session() as db:
        user = db.scalar(select(User).where(User.username == "learner"))
        membership = db.scalar(
            select(OrganizationMember).where(OrganizationMember.user_id == user.id)
        )
        role = db.get(Role, membership.role_id)
        assert role.scope == "organization"
        assert role.name == "owner"


def test_community_summary_is_authenticated_and_self_scoped(api):
    client, sender, Session = api
    assert client.get("/api/v1/users/me/community-summary").status_code == 401

    register_and_verify(client, sender)
    organization = client.post(
        "/api/v1/organizations",
        headers=csrf(client),
        json={"name": "Summary Group", "slug": "summary-group", "visibility": "public"},
    )
    assert organization.status_code == 201

    team = client.post(
        f"/api/v1/organizations/{organization.json()['id']}/teams",
        headers=csrf(client),
        json={"name": "Summary Team", "slug": "summary-team", "visibility": "public"},
    )
    assert team.status_code == 201

    summary = client.get("/api/v1/users/me/community-summary")
    assert summary.status_code == 200
    assert summary.json()["organizations"][0]["id"] == organization.json()["id"]
    assert summary.json()["teams"][0]["id"] == team.json()["id"]


def test_user_cannot_create_org_without_auth_or_access_another_org(api):
    client, sender, _ = api
    public = client.post(
        "/api/v1/organizations",
        headers=csrf(client),
        json={"name": "Private Group", "slug": "private-group"},
    )
    assert public.status_code == 401

    register_and_verify(client, sender)
    created = client.post(
        "/api/v1/organizations",
        headers=csrf(client),
        json={"name": "Private Group", "slug": "private-group"},
    )
    assert created.status_code == 201
    org_id = created.json()["id"]
    client.post("/api/v1/auth/logout", headers=csrf(client))
    register_and_verify(
        client,
        sender,
        email="second@example.com",
        username="seconduser",
    )
    assert client.get(f"/api/v1/organizations/{org_id}").status_code == 404
    assert client.get("/api/v1/organizations").json() == []


def test_public_organization_discovery_does_not_expose_private_teams(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    created = client.post(
        "/api/v1/organizations",
        headers=csrf(client),
        json={"name": "Open Group", "slug": "open-group", "visibility": "public"},
    )
    organization_id = created.json()["id"]
    private_team = client.post(
        f"/api/v1/organizations/{organization_id}/teams",
        headers=csrf(client),
        json={"name": "Private Team", "slug": "private-team"},
    )
    public_team = client.post(
        f"/api/v1/organizations/{organization_id}/teams",
        headers=csrf(client),
        json={"name": "Public Team", "slug": "public-team", "visibility": "public"},
    )
    assert private_team.status_code == public_team.status_code == 201

    client.post("/api/v1/auth/logout", headers=csrf(client))
    register_and_verify(client, sender, email="visitor@example.com", username="visitor")
    assert client.get("/api/v1/organizations").json()[0]["id"] == organization_id
    assert client.get(f"/api/v1/organizations/{organization_id}").status_code == 200
    assert client.get(f"/api/v1/organizations/{organization_id}/members").status_code == 404
    assert client.get(f"/api/v1/organizations/{organization_id}/dashboard").status_code == 404
    assert client.get(f"/api/v1/teams/{private_team.json()['id']}").status_code == 404
    assert client.get(f"/api/v1/teams/{public_team.json()['id']}").status_code == 200
    with Session() as db:
        visitor = db.scalar(select(User).where(User.username == "visitor"))
        member_role = db.scalar(
            select(Role).where(Role.scope == "organization", Role.name == "member")
        )
        db.add(OrganizationMember(
            organization_id=uuid.UUID(organization_id),
            user_id=visitor.id,
            role_id=member_role.id,
            status="active",
        ))
        db.commit()
    assert client.get(f"/api/v1/teams/{private_team.json()['id']}").status_code == 404
    listed_teams = client.get(f"/api/v1/organizations/{organization_id}/teams").json()["items"]
    assert [item["id"] for item in listed_teams] == [public_team.json()["id"]]
    joined = client.post(
        f"/api/v1/teams/{public_team.json()['id']}/join",
        headers=csrf(client),
    )
    assert joined.status_code == 200
    left = client.post(
        f"/api/v1/organizations/{organization_id}/leave",
        headers=csrf(client),
    )
    assert left.status_code == 200
    with Session() as db:
        team_membership = db.scalar(
            select(TeamMember).where(
                TeamMember.team_id == uuid.UUID(public_team.json()["id"]),
                TeamMember.user_id == visitor.id,
            )
        )
        assert team_membership.status == "removed"


def test_team_captain_can_manage_team_without_organization_manager_role(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    organization = client.post(
        "/api/v1/organizations",
        headers=csrf(client),
        json={"name": "Captain Group", "slug": "captain-group"},
    ).json()
    team = client.post(
        f"/api/v1/organizations/{organization['id']}/teams",
        headers=csrf(client),
        json={"name": "Captain Team", "slug": "captain-team"},
    ).json()
    client.post("/api/v1/auth/logout", headers=csrf(client))
    register_and_verify(client, sender, email="captain@example.com", username="captain")

    with Session() as db:
        owner = db.scalar(select(User).where(User.username == "learner"))
        captain = db.scalar(select(User).where(User.username == "captain"))
        organization_row = db.get(Organization, uuid.UUID(organization["id"]))
        team_row = db.get(Team, uuid.UUID(team["id"]))
        member_role = db.scalar(
            select(Role).where(Role.scope == "organization", Role.name == "member")
        )
        org_member = OrganizationMember(
            organization_id=organization_row.id,
            user_id=captain.id,
            role_id=member_role.id,
            status="active",
        )
        db.add(org_member)
        team_member_role = db.scalar(
            select(Role).where(Role.scope == "team", Role.name == "member")
        )
        captain_role = db.scalar(
            select(Role).where(Role.scope == "team", Role.name == "captain")
        )
        owner_team_member = db.scalar(
            select(TeamMember).where(
                TeamMember.team_id == team_row.id, TeamMember.user_id == owner.id
            )
        )
        owner_team_member.role_id = team_member_role.id
        db.add(TeamMember(
            team_id=team_row.id,
            user_id=captain.id,
            role_id=captain_role.id,
            status="active",
        ))
        db.commit()

    response = client.patch(
        f"/api/v1/teams/{team['id']}",
        headers=csrf(client),
        json={"description": "Managed by the team captain."},
    )
    assert response.status_code == 200, response.text


def test_organization_invitation_is_hashed_email_bound_and_single_use(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    organization = client.post(
        "/api/v1/organizations",
        headers=csrf(client),
        json={"name": "Invite Group", "slug": "invite-group"},
    ).json()
    invitation = client.post(
        f"/api/v1/organizations/{organization['id']}/invitations",
        headers=csrf(client),
        json={"email_or_username": "invited@example.com", "role": "member"},
    )
    assert invitation.status_code == 201, invitation.text
    token = invitation.json()["development_token"]
    with Session() as db:
        stored = db.get(OrganizationInvitation, uuid.UUID(invitation.json()["id"]))
        assert stored.token_hash != token

    client.post("/api/v1/auth/logout", headers=csrf(client))
    register_and_verify(client, sender, email="invited@example.com", username="invitee")
    accepted = client.post(
        "/api/v1/invitations/accept",
        headers=csrf(client),
        json={"token": token},
    )
    assert accepted.status_code == 200, accepted.text
    replay = client.post(
        "/api/v1/invitations/accept",
        headers=csrf(client),
        json={"token": token},
    )
    assert replay.status_code == 400


def test_team_invitation_requires_organization_membership_and_is_single_use(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    organization = client.post(
        "/api/v1/organizations",
        headers=csrf(client),
        json={"name": "Team Invite Group", "slug": "team-invite-group"},
    ).json()
    team = client.post(
        f"/api/v1/organizations/{organization['id']}/teams",
        headers=csrf(client),
        json={"name": "Invited Team", "slug": "invited-team"},
    ).json()
    invitation = client.post(
        f"/api/v1/teams/{team['id']}/invitations",
        headers=csrf(client),
        json={"email_or_username": "team-invitee@example.com"},
    )
    assert invitation.status_code == 201, invitation.text
    token = invitation.json()["development_token"]
    with Session() as db:
        stored = db.get(TeamInvitation, uuid.UUID(invitation.json()["id"]))
        assert stored.token_hash != token

    client.post("/api/v1/auth/logout", headers=csrf(client))
    register_and_verify(
        client,
        sender,
        email="team-invitee@example.com",
        username="teaminvitee",
    )
    without_organization = client.post(
        "/api/v1/team-invitations/accept",
        headers=csrf(client),
        json={"token": token},
    )
    assert without_organization.status_code == 403
    with Session() as db:
        member = db.scalar(select(User).where(User.username == "teaminvitee"))
        member_role = db.scalar(
            select(Role).where(Role.scope == "organization", Role.name == "member")
        )
        db.add(OrganizationMember(
            organization_id=uuid.UUID(organization["id"]),
            user_id=member.id,
            role_id=member_role.id,
            status="active",
        ))
        db.commit()
    accepted = client.post(
        "/api/v1/team-invitations/accept",
        headers=csrf(client),
        json={"token": token},
    )
    assert accepted.status_code == 200, accepted.text
    replay = client.post(
        "/api/v1/team-invitations/accept",
        headers=csrf(client),
        json={"token": token},
    )
    assert replay.status_code == 400


def test_invitation_transition_rejects_stale_acceptance_after_revocation(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    organization = client.post(
        "/api/v1/organizations",
        headers=csrf(client),
        json={"name": "Atomic Invite Group", "slug": "atomic-invite-group"},
    ).json()
    team = client.post(
        f"/api/v1/organizations/{organization['id']}/teams",
        headers=csrf(client),
        json={"name": "Atomic Invite Team", "slug": "atomic-invite-team"},
    ).json()
    org_invitation = client.post(
        f"/api/v1/organizations/{organization['id']}/invitations",
        headers=csrf(client),
        json={"email_or_username": "atomic@example.com", "role": "member"},
    ).json()
    team_invitation = client.post(
        f"/api/v1/teams/{team['id']}/invitations",
        headers=csrf(client),
        json={"email_or_username": "atomic@example.com"},
    ).json()

    with Session() as stale_session:
        stale_org_invitation = stale_session.get(
            OrganizationInvitation, uuid.UUID(org_invitation["id"])
        )
        stale_team_invitation = stale_session.get(
            TeamInvitation, uuid.UUID(team_invitation["id"])
        )
        org_revoked = client.delete(
            f"/api/v1/organizations/{organization['id']}/invitations/{org_invitation['id']}",
            headers=csrf(client),
        )
        team_revoked = client.delete(
            f"/api/v1/teams/{team['id']}/invitations/{team_invitation['id']}",
            headers=csrf(client),
        )
        assert org_revoked.status_code == team_revoked.status_code == 200

        with pytest.raises(HTTPException) as org_error:
            _transition_invitation(
                stale_session, stale_org_invitation, "accepted", "accepted_at"
            )
        with pytest.raises(HTTPException) as team_error:
            _transition_invitation(
                stale_session, stale_team_invitation, "accepted", "accepted_at"
            )
        assert org_error.value.status_code == team_error.value.status_code == 400

    with Session() as db:
        assert db.get(
            OrganizationInvitation, uuid.UUID(org_invitation["id"])
        ).status == "revoked"
        assert db.get(
            TeamInvitation, uuid.UUID(team_invitation["id"])
        ).status == "revoked"


def test_organization_and_team_patch_reject_null_non_nullable_fields(api):
    client, sender, _ = api
    register_and_verify(client, sender)
    organization = client.post(
        "/api/v1/organizations",
        headers=csrf(client),
        json={"name": "Patch Group", "slug": "patch-group"},
    ).json()
    team = client.post(
        f"/api/v1/organizations/{organization['id']}/teams",
        headers=csrf(client),
        json={"name": "Patch Team", "slug": "patch-team"},
    ).json()

    org_patch = client.patch(
        f"/api/v1/organizations/{organization['id']}",
        headers=csrf(client),
        json={"description": None},
    )
    team_patch = client.patch(
        f"/api/v1/teams/{team['id']}",
        headers=csrf(client),
        json={"name": None},
    )
    assert org_patch.status_code == 422
    assert team_patch.status_code == 422


def test_leaving_organization_revokes_pending_org_and_team_invitations(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    organization = client.post(
        "/api/v1/organizations",
        headers=csrf(client),
        json={"name": "Removal Group", "slug": "removal-group"},
    ).json()
    team = client.post(
        f"/api/v1/organizations/{organization['id']}/teams",
        headers=csrf(client),
        json={"name": "Removal Team", "slug": "removal-team"},
    ).json()
    org_invitation = client.post(
        f"/api/v1/organizations/{organization['id']}/invitations",
        headers=csrf(client),
        json={"email_or_username": "removed@example.com", "role": "member"},
    ).json()
    team_invitation = client.post(
        f"/api/v1/teams/{team['id']}/invitations",
        headers=csrf(client),
        json={"email_or_username": "removed@example.com"},
    ).json()

    client.post("/api/v1/auth/logout", headers=csrf(client))
    register_and_verify(
        client,
        sender,
        email="removed@example.com",
        username="removeduser",
    )
    with Session() as db:
        removed_user = db.scalar(select(User).where(User.username == "removeduser"))
        member_role = db.scalar(
            select(Role).where(Role.scope == "organization", Role.name == "member")
        )
        team_member_role = db.scalar(
            select(Role).where(Role.scope == "team", Role.name == "member")
        )
        db.add(OrganizationMember(
            organization_id=uuid.UUID(organization["id"]),
            user_id=removed_user.id,
            role_id=member_role.id,
            status="active",
        ))
        db.add(TeamMember(
            team_id=uuid.UUID(team["id"]),
            user_id=removed_user.id,
            role_id=team_member_role.id,
            status="active",
        ))
        db.commit()

    left = client.post(
        f"/api/v1/organizations/{organization['id']}/leave",
        headers=csrf(client),
    )
    assert left.status_code == 200
    with Session() as db:
        stored_org_invitation = db.get(
            OrganizationInvitation, uuid.UUID(org_invitation["id"])
        )
        stored_team_invitation = db.get(TeamInvitation, uuid.UUID(team_invitation["id"]))
        assert stored_org_invitation.status == "revoked"
        assert stored_team_invitation.status == "revoked"

    assert client.post(
        "/api/v1/invitations/accept",
        headers=csrf(client),
        json={"token": org_invitation["development_token"]},
    ).status_code == 400
    assert client.post(
        "/api/v1/team-invitations/accept",
        headers=csrf(client),
        json={"token": team_invitation["development_token"]},
    ).status_code == 400


def test_leaving_team_revokes_pending_team_invitation(api):
    client, sender, Session = api
    register_and_verify(client, sender)
    organization = client.post(
        "/api/v1/organizations",
        headers=csrf(client),
        json={"name": "Team Leave Group", "slug": "team-leave-group"},
    ).json()
    team = client.post(
        f"/api/v1/organizations/{organization['id']}/teams",
        headers=csrf(client),
        json={"name": "Team Leave Team", "slug": "team-leave-team"},
    ).json()
    invitation = client.post(
        f"/api/v1/teams/{team['id']}/invitations",
        headers=csrf(client),
        json={"email_or_username": "team-leave@example.com"},
    ).json()

    client.post("/api/v1/auth/logout", headers=csrf(client))
    register_and_verify(
        client,
        sender,
        email="team-leave@example.com",
        username="teamleave",
    )
    with Session() as db:
        member = db.scalar(select(User).where(User.username == "teamleave"))
        organization_member_role = db.scalar(
            select(Role).where(Role.scope == "organization", Role.name == "member")
        )
        team_member_role = db.scalar(
            select(Role).where(Role.scope == "team", Role.name == "member")
        )
        db.add(OrganizationMember(
            organization_id=uuid.UUID(organization["id"]),
            user_id=member.id,
            role_id=organization_member_role.id,
            status="active",
        ))
        db.add(TeamMember(
            team_id=uuid.UUID(team["id"]),
            user_id=member.id,
            role_id=team_member_role.id,
            status="active",
        ))
        db.commit()

    left = client.post(
        f"/api/v1/teams/{team['id']}/leave",
        headers=csrf(client),
    )
    assert left.status_code == 200
    with Session() as db:
        stored = db.get(TeamInvitation, uuid.UUID(invitation["id"]))
        assert stored.status == "revoked"
    assert client.post(
        "/api/v1/team-invitations/accept",
        headers=csrf(client),
        json={"token": invitation["development_token"]},
    ).status_code == 400
