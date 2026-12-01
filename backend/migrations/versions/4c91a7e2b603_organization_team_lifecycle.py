"""organization and team lifecycle management

Revision ID: 4c91a7e2b603
Revises: 2f8c6a1d4e73
Create Date: 2026-12-01

"""
from typing import Sequence, Union
import uuid
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa


revision: str = "4c91a7e2b603"
down_revision: Union[str, None] = "2f8c6a1d4e73"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    now = datetime.now(timezone.utc)
    member_role_id = uuid.uuid4()
    bind.execute(
        sa.text(
            "INSERT INTO roles (id, scope, name, description, created_at, updated_at) "
            "VALUES (:id, 'organization', 'member', 'Organization member', :now, :now)"
        ),
        {"id": str(member_role_id), "now": now},
    )
    participant_permission_id = bind.scalar(
        sa.text("SELECT id FROM permissions WHERE key = 'events.participate'")
    )
    if participant_permission_id is not None:
        bind.execute(
            sa.text(
                "INSERT INTO role_permissions (id, role_id, permission_id, created_at, updated_at) "
                "VALUES (:id, :role_id, :permission_id, :now, :now)"
            ),
            {
                "id": str(uuid.uuid4()),
                "role_id": str(member_role_id),
                "permission_id": participant_permission_id,
                "now": now,
            },
        )

    with op.batch_alter_table("organizations") as batch:
        batch.add_column(sa.Column("description", sa.Text(), nullable=False, server_default=""))
        batch.add_column(sa.Column("logo_url", sa.String(length=2048), nullable=True))
        batch.add_column(sa.Column("website", sa.String(length=2048), nullable=True))
        batch.add_column(sa.Column("organization_type", sa.String(length=40), nullable=False, server_default="other"))
        batch.add_column(sa.Column("country", sa.String(length=80), nullable=True))
        batch.add_column(sa.Column("contact_email", sa.String(length=320), nullable=True))
        batch.add_column(sa.Column("visibility", sa.String(length=16), nullable=False, server_default="private"))
        batch.add_column(sa.Column("status", sa.String(length=16), nullable=False, server_default="active"))
        batch.create_check_constraint("ck_organizations_status", "status IN ('active', 'archived')")

    with op.batch_alter_table("organization_members") as batch:
        batch.drop_constraint("uq_organization_members", type_="unique")
        batch.add_column(sa.Column("status", sa.String(length=16), nullable=False, server_default="active"))
        batch.add_column(sa.Column("joined_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True))
        batch.create_check_constraint(
            "ck_organization_members_status",
            "status IN ('pending', 'active', 'suspended', 'removed')",
        )
    op.create_index(
        "uq_organization_members_current",
        "organization_members",
        ["organization_id", "user_id"],
        unique=True,
        sqlite_where=sa.text("status != 'removed'"),
        postgresql_where=sa.text("status != 'removed'"),
    )
    op.execute(
        sa.text("UPDATE organization_members SET joined_at = created_at WHERE status = 'active'")
    )

    with op.batch_alter_table("organization_invitations") as batch:
        batch.drop_constraint("uq_org_invitation_email", type_="unique")
        batch.add_column(sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"))
        batch.add_column(sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True))
        batch.create_check_constraint(
            "ck_organization_invitations_status",
            "status IN ('pending', 'accepted', 'rejected', 'revoked', 'expired')",
        )
    op.execute(
        sa.text(
            "UPDATE organization_invitations SET status = 'accepted' "
            "WHERE accepted_at IS NOT NULL"
        )
    )
    op.create_index(
        "uq_org_invitation_pending_email",
        "organization_invitations",
        ["organization_id", "email"],
        unique=True,
        sqlite_where=sa.text("status = 'pending'"),
        postgresql_where=sa.text("status = 'pending'"),
    )

    with op.batch_alter_table("teams") as batch:
        batch.add_column(sa.Column("description", sa.Text(), nullable=False, server_default=""))
        batch.add_column(sa.Column("logo_url", sa.String(length=2048), nullable=True))
        batch.add_column(sa.Column("visibility", sa.String(length=16), nullable=False, server_default="private"))
        batch.add_column(sa.Column("max_members", sa.Integer(), nullable=False, server_default="50"))
        batch.add_column(sa.Column("status", sa.String(length=16), nullable=False, server_default="active"))
        batch.create_check_constraint("ck_teams_status", "status IN ('active', 'archived')")

    with op.batch_alter_table("team_members") as batch:
        batch.drop_constraint("uq_team_members", type_="unique")
        batch.add_column(sa.Column("status", sa.String(length=16), nullable=False, server_default="active"))
        batch.add_column(sa.Column("joined_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True))
        batch.create_check_constraint(
            "ck_team_members_status",
            "status IN ('pending', 'active', 'suspended', 'removed')",
        )
    op.create_index(
        "uq_team_members_current",
        "team_members",
        ["team_id", "user_id"],
        unique=True,
        sqlite_where=sa.text("status != 'removed'"),
        postgresql_where=sa.text("status != 'removed'"),
    )
    op.execute(sa.text("UPDATE team_members SET joined_at = created_at WHERE status = 'active'"))

    op.create_table(
        "organization_join_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("reviewed_by_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('pending', 'approved', 'rejected', 'withdrawn')", name="ck_org_join_request_status"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_org_join_request_pending",
        "organization_join_requests",
        ["organization_id", "user_id"],
        unique=True,
        sqlite_where=sa.text("status = 'pending'"),
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_table(
        "team_invitations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("invited_by_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('pending', 'accepted', 'rejected', 'revoked', 'expired')", name="ck_team_invitations_status"),
        sa.ForeignKeyConstraint(["team_id"], ["teams.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["invited_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(
        "uq_team_invitation_pending_email",
        "team_invitations",
        ["team_id", "email"],
        unique=True,
        sqlite_where=sa.text("status = 'pending'"),
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_table(
        "organization_activity",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_org_activity_org_created", "organization_activity", ["organization_id", "created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_org_activity_org_created", table_name="organization_activity")
    op.drop_table("organization_activity")
    op.drop_index("uq_team_invitation_pending_email", table_name="team_invitations")
    op.drop_table("team_invitations")
    op.drop_index("uq_org_join_request_pending", table_name="organization_join_requests")
    op.drop_table("organization_join_requests")
    op.drop_index("uq_team_members_current", table_name="team_members")
    with op.batch_alter_table("team_members") as batch:
        batch.drop_constraint("ck_team_members_status", type_="check")
        batch.drop_column("removed_at")
        batch.drop_column("joined_at")
        batch.drop_column("status")
        batch.create_unique_constraint("uq_team_members", ["team_id", "user_id"])
    with op.batch_alter_table("teams") as batch:
        batch.drop_constraint("ck_teams_status", type_="check")
        batch.drop_column("status")
        batch.drop_column("max_members")
        batch.drop_column("visibility")
        batch.drop_column("logo_url")
        batch.drop_column("description")
    op.drop_index("uq_org_invitation_pending_email", table_name="organization_invitations")
    with op.batch_alter_table("organization_invitations") as batch:
        batch.drop_constraint("ck_organization_invitations_status", type_="check")
        batch.drop_column("revoked_at")
        batch.drop_column("rejected_at")
        batch.drop_column("status")
        batch.create_unique_constraint("uq_org_invitation_email", ["organization_id", "email"])
    op.drop_index("uq_organization_members_current", table_name="organization_members")
    with op.batch_alter_table("organization_members") as batch:
        batch.drop_constraint("ck_organization_members_status", type_="check")
        batch.drop_column("removed_at")
        batch.drop_column("joined_at")
        batch.drop_column("status")
        batch.create_unique_constraint("uq_organization_members", ["organization_id", "user_id"])
    with op.batch_alter_table("organizations") as batch:
        batch.drop_constraint("ck_organizations_status", type_="check")
        batch.drop_column("status")
        batch.drop_column("visibility")
        batch.drop_column("contact_email")
        batch.drop_column("country")
        batch.drop_column("organization_type")
        batch.drop_column("website")
        batch.drop_column("logo_url")
        batch.drop_column("description")

    bind = op.get_bind()
    bind.execute(
        sa.text(
            "DELETE FROM roles WHERE scope = 'organization' AND name = 'member' "
            "AND NOT EXISTS (SELECT 1 FROM organization_members WHERE role_id = roles.id)"
        )
    )
