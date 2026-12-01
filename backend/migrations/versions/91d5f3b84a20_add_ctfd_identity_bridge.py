"""add CTFd identity bridge

Revision ID: 91d5f3b84a20
Revises: 4c91a7e2b603
Create Date: 2026-12-10

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "91d5f3b84a20"
down_revision: Union[str, None] = "4c91a7e2b603"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ctfd_team_mappings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=True),
        sa.Column("solo_user_id", sa.Uuid(), nullable=True),
        sa.Column("ctfd_team_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(team_id IS NOT NULL AND solo_user_id IS NULL) OR "
            "(team_id IS NULL AND solo_user_id IS NOT NULL)",
            name="ck_ctfd_team_mapping_source",
        ),
        sa.ForeignKeyConstraint(["team_id"], ["teams.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["solo_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("team_id"),
        sa.UniqueConstraint("solo_user_id"),
        sa.UniqueConstraint("ctfd_team_id"),
    )
    op.create_table(
        "ctfd_user_mappings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("ctfd_user_id", sa.Integer(), nullable=True),
        sa.Column("team_mapping_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["team_mapping_id"], ["ctfd_team_mappings.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ctfd_user_id"),
    )
    op.create_index(
        "ix_ctfd_user_mappings_user",
        "ctfd_user_mappings",
        ["user_id"],
        unique=True,
    )
    op.create_table(
        "ctfd_sso_grants",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_mapping_id", sa.Integer(), nullable=False),
        sa.Column("team_mapping_id", sa.Integer(), nullable=False),
        sa.Column("token_digest", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_mapping_id"], ["ctfd_user_mappings.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["team_mapping_id"], ["ctfd_team_mappings.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_digest"),
    )
    op.create_index("ix_ctfd_sso_grants_expires", "ctfd_sso_grants", ["expires_at"])
    op.create_index(
        "ix_ctfd_sso_grants_user_created",
        "ctfd_sso_grants",
        ["user_mapping_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_ctfd_sso_grants_user_created", table_name="ctfd_sso_grants")
    op.drop_index("ix_ctfd_sso_grants_expires", table_name="ctfd_sso_grants")
    op.drop_table("ctfd_sso_grants")
    op.drop_index("ix_ctfd_user_mappings_user", table_name="ctfd_user_mappings")
    op.drop_table("ctfd_user_mappings")
    op.drop_table("ctfd_team_mappings")
