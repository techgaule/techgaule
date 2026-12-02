"""add challenge authoring and review workflow

Revision ID: a61c0de1f3b2
Revises: 91d5f3b84a20
Create Date: 2026-12-11

"""
from datetime import datetime, timezone
from typing import Sequence, Union
import uuid

from alembic import op
import sqlalchemy as sa


revision: str = "a61c0de1f3b2"
down_revision: Union[str, None] = "91d5f3b84a20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


AUTHOR_ROLE_ID = uuid.UUID("a61c0de1-f3b2-4c00-8000-000000000001")
REVIEWER_ROLE_ID = uuid.UUID("a61c0de1-f3b2-4c00-8000-000000000002")
REVIEW_PERMISSION_ID = uuid.UUID("a61c0de1-f3b2-4c00-8000-000000000003")
PUBLISH_PERMISSION_ID = uuid.UUID("a61c0de1-f3b2-4c00-8000-000000000004")


def upgrade() -> None:
    op.create_table(
        "challenge_drafts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("short_description", sa.String(length=500), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("difficulty", sa.String(length=24), nullable=False),
        sa.Column("description_markdown", sa.Text(), nullable=False),
        sa.Column("learning_objectives", sa.JSON(), nullable=False),
        sa.Column("prerequisites", sa.JSON(), nullable=False),
        sa.Column("challenge_type", sa.String(length=32), nullable=False),
        sa.Column("point_value", sa.Integer(), nullable=False),
        sa.Column("flag_ciphertext", sa.Text(), nullable=True),
        sa.Column("author_id", sa.Uuid(), nullable=False),
        sa.Column("reviewer_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("publish_status", sa.String(length=24), nullable=False),
        sa.Column("publish_error_code", sa.String(length=80), nullable=True),
        sa.Column("publish_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ctfd_challenge_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('draft', 'in_review', 'changes_requested', 'approved', 'published', 'archived')",
            name="ck_challenge_drafts_status",
        ),
        sa.CheckConstraint(
            "challenge_type IN ('standard')",
            name="ck_challenge_drafts_type",
        ),
        sa.CheckConstraint(
            "difficulty IN ('beginner', 'easy', 'intermediate', 'advanced', 'expert')",
            name="ck_challenge_drafts_difficulty",
        ),
        sa.CheckConstraint(
            "point_value BETWEEN 1 AND 100000",
            name="ck_challenge_drafts_points",
        ),
        sa.CheckConstraint(
            "publish_status IN ('not_started', 'pending', 'failed', 'published')",
            name="ck_challenge_drafts_publish_status",
        ),
        sa.ForeignKeyConstraint(["author_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reviewer_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ctfd_challenge_id", name="uq_challenge_drafts_ctfd_id"),
    )
    op.create_index(
        "ix_challenge_drafts_status_updated",
        "challenge_drafts",
        ["status", "updated_at"],
    )
    op.create_index(
        "ix_challenge_drafts_author_updated",
        "challenge_drafts",
        ["author_id", "updated_at"],
    )

    op.create_table(
        "challenge_reviews",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("draft_id", sa.Uuid(), nullable=False),
        sa.Column("reviewer_id", sa.Uuid(), nullable=False),
        sa.Column("decision", sa.String(length=24), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "decision IN ('requested_changes', 'approved', 'rejected')",
            name="ck_challenge_reviews_decision",
        ),
        sa.ForeignKeyConstraint(["draft_id"], ["challenge_drafts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewer_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_challenge_reviews_draft_created",
        "challenge_reviews",
        ["draft_id", "created_at"],
    )

    op.create_table(
        "challenge_draft_attachments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("draft_id", sa.Uuid(), nullable=False),
        sa.Column("storage_key", sa.String(length=80), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("media_type", sa.String(length=100), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["draft_id"], ["challenge_drafts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "storage_key",
            name="uq_challenge_draft_attachments_storage_key",
        ),
    )
    op.create_index(
        "ix_challenge_draft_attachments_draft",
        "challenge_draft_attachments",
        ["draft_id"],
    )

    roles = sa.table(
        "roles",
        sa.column("id", sa.Uuid()),
        sa.column("scope", sa.String()),
        sa.column("name", sa.String()),
        sa.column("description", sa.String()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    permissions = sa.table(
        "permissions",
        sa.column("id", sa.Uuid()),
        sa.column("key", sa.String()),
        sa.column("description", sa.String()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    role_permissions = sa.table(
        "role_permissions",
        sa.column("id", sa.Uuid()),
        sa.column("role_id", sa.Uuid()),
        sa.column("permission_id", sa.Uuid()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    now = datetime.now(timezone.utc)
    op.bulk_insert(
        roles,
        [
            {
                "id": AUTHOR_ROLE_ID,
                "scope": "platform",
                "name": "challenge_author",
                "description": "Author platform challenge drafts.",
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": REVIEWER_ROLE_ID,
                "scope": "platform",
                "name": "challenge_reviewer",
                "description": "Review and approve platform challenge drafts.",
                "created_at": now,
                "updated_at": now,
            },
        ],
    )
    op.bulk_insert(
        permissions,
        [
            {
                "id": REVIEW_PERMISSION_ID,
                "key": "challenges.review",
                "description": "Review and approve platform challenge drafts.",
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": PUBLISH_PERMISSION_ID,
                "key": "challenges.publish",
                "description": "Publish approved platform challenges to CTFd.",
                "created_at": now,
                "updated_at": now,
            },
        ],
    )

    bind = op.get_bind()
    author_permission_id = uuid.UUID(str(bind.execute(
        sa.select(sa.column("id")).select_from(sa.table("permissions")).where(
            sa.column("key") == "challenges.author"
        )
    ).scalar_one()))
    super_admin_id = uuid.UUID(str(bind.execute(
        sa.select(sa.column("id")).select_from(sa.table("roles")).where(
            sa.and_(
                sa.column("scope") == "platform",
                sa.column("name") == "super_admin",
            )
        )
    ).scalar_one()))
    moderator_id = uuid.UUID(str(bind.execute(
        sa.select(sa.column("id")).select_from(sa.table("roles")).where(
            sa.and_(
                sa.column("scope") == "platform",
                sa.column("name") == "moderator",
            )
        )
    ).scalar_one()))
    op.bulk_insert(
        role_permissions,
        [
            {
                "id": uuid.UUID("a61c0de1-f3b2-4c00-8000-000000000011"),
                "role_id": AUTHOR_ROLE_ID,
                "permission_id": author_permission_id,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": uuid.UUID("a61c0de1-f3b2-4c00-8000-000000000012"),
                "role_id": REVIEWER_ROLE_ID,
                "permission_id": REVIEW_PERMISSION_ID,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": uuid.UUID("a61c0de1-f3b2-4c00-8000-000000000013"),
                "role_id": moderator_id,
                "permission_id": REVIEW_PERMISSION_ID,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": uuid.UUID("a61c0de1-f3b2-4c00-8000-000000000015"),
                "role_id": super_admin_id,
                "permission_id": REVIEW_PERMISSION_ID,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": uuid.UUID("a61c0de1-f3b2-4c00-8000-000000000016"),
                "role_id": super_admin_id,
                "permission_id": PUBLISH_PERMISSION_ID,
                "created_at": now,
                "updated_at": now,
            },
        ],
    )


def downgrade() -> None:
    bind = op.get_bind()
    role_permissions = sa.table(
        "role_permissions",
        sa.column("role_id", sa.Uuid()),
        sa.column("permission_id", sa.Uuid()),
    )
    bind.execute(
        role_permissions.delete().where(
            sa.or_(
                role_permissions.c.permission_id.in_(
                    [REVIEW_PERMISSION_ID, PUBLISH_PERMISSION_ID]
                ),
                role_permissions.c.role_id.in_([AUTHOR_ROLE_ID, REVIEWER_ROLE_ID]),
            )
        )
    )
    roles = sa.table("roles", sa.column("id", sa.Uuid()))
    permissions = sa.table("permissions", sa.column("id", sa.Uuid()))
    bind.execute(
        roles.delete().where(roles.c.id.in_([AUTHOR_ROLE_ID, REVIEWER_ROLE_ID]))
    )
    bind.execute(
        permissions.delete().where(
            permissions.c.id.in_([REVIEW_PERMISSION_ID, PUBLISH_PERMISSION_ID])
        )
    )
    op.drop_index("ix_challenge_draft_attachments_draft", table_name="challenge_draft_attachments")
    op.drop_table("challenge_draft_attachments")
    op.drop_index("ix_challenge_reviews_draft_created", table_name="challenge_reviews")
    op.drop_table("challenge_reviews")
    op.drop_index("ix_challenge_drafts_author_updated", table_name="challenge_drafts")
    op.drop_index("ix_challenge_drafts_status_updated", table_name="challenge_drafts")
    op.drop_table("challenge_drafts")
