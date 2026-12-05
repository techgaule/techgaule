"""add content-only practice labs

Revision ID: d4a9b8c2e617
Revises: e84d0c7a19b2
Create Date: 2026-12-15
"""

from datetime import datetime, timezone
from typing import Sequence, Union
import uuid

from alembic import op
import sqlalchemy as sa


revision: str = "d4a9b8c2e617"
down_revision: Union[str, None] = "e84d0c7a19b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

LAB_AUTHOR_ROLE_ID = uuid.UUID("d4a9b8c2-e617-4b00-8000-000000000001")
LAB_AUTHOR_PERMISSION_ID = uuid.UUID("d4a9b8c2-e617-4b00-8000-000000000002")
SUPER_ADMIN_GRANT_ID = uuid.UUID("d4a9b8c2-e617-4b00-8000-000000000003")
LAB_AUTHOR_GRANT_ID = uuid.UUID("d4a9b8c2-e617-4b00-8000-000000000004")


def upgrade() -> None:
    op.create_table(
        "lab_categories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug", name="uq_lab_categories_slug"),
    )
    categories = sa.table(
        "lab_categories",
        sa.column("id", sa.Uuid()),
        sa.column("slug", sa.String()),
        sa.column("name", sa.String()),
        sa.column("description", sa.String()),
        sa.column("is_active", sa.Boolean()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    category_seeds = [
        ("d4a9b8c2-e617-4b00-8000-000000000101", "networking", "Networking", "Network protocols and traffic analysis."),
        ("d4a9b8c2-e617-4b00-8000-000000000102", "linux", "Linux", "Linux administration and command-line concepts."),
        ("d4a9b8c2-e617-4b00-8000-000000000103", "web-security", "Web Security", "Web application security concepts."),
        ("d4a9b8c2-e617-4b00-8000-000000000104", "digital-forensics", "Digital Forensics", "Evidence handling and forensic analysis."),
        ("d4a9b8c2-e617-4b00-8000-000000000105", "cryptography", "Cryptography", "Cryptographic foundations and analysis."),
        ("d4a9b8c2-e617-4b00-8000-000000000106", "malware-analysis", "Malware Analysis", "Safe, non-executing malware analysis concepts."),
    ]
    now = datetime.now(timezone.utc)
    op.bulk_insert(
        categories,
        [
            {
                "id": uuid.UUID(category_id),
                "slug": slug,
                "name": name,
                "description": description,
                "is_active": True,
                "created_at": now,
                "updated_at": now,
            }
            for category_id, slug, name, description in category_seeds
        ],
    )
    op.create_table(
        "labs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("author_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["author_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug", name="uq_labs_slug"),
    )
    op.create_index("ix_labs_author_updated", "labs", ["author_id", "updated_at"])
    op.create_table(
        "lab_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("lab_id", sa.Uuid(), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("summary", sa.String(length=500), nullable=False),
        sa.Column("description_markdown", sa.Text(), nullable=False),
        sa.Column("learning_objectives", sa.JSON(), nullable=False),
        sa.Column("required_knowledge", sa.JSON(), nullable=False),
        sa.Column("instructions_markdown", sa.Text(), nullable=False),
        sa.Column("difficulty", sa.String(length=16), nullable=False),
        sa.Column("estimated_minutes", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=False),
        sa.Column("published_by_id", sa.Uuid(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "difficulty IN ('beginner', 'easy', 'medium', 'hard')",
            name="ck_lab_versions_difficulty",
        ),
        sa.CheckConstraint("version_number > 0", name="ck_lab_versions_number"),
        sa.CheckConstraint("estimated_minutes BETWEEN 1 AND 10080", name="ck_lab_versions_duration"),
        sa.CheckConstraint(
            "status IN ('draft', 'published', 'retired')",
            name="ck_lab_versions_status",
        ),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["category_id"], ["lab_categories.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["lab_id"], ["labs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["published_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("lab_id", "version_number", name="uq_lab_versions_lab_number"),
    )
    op.create_index("ix_lab_versions_status", "lab_versions", ["status"])
    op.create_index(
        "uq_lab_versions_single_draft",
        "lab_versions",
        ["lab_id"],
        unique=True,
        sqlite_where=sa.text("status = 'draft'"),
        postgresql_where=sa.text("status = 'draft'"),
    )
    op.create_index(
        "uq_lab_versions_single_published",
        "lab_versions",
        ["lab_id"],
        unique=True,
        sqlite_where=sa.text("status = 'published'"),
        postgresql_where=sa.text("status = 'published'"),
    )
    op.create_table(
        "lab_checkpoints",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("is_required", sa.Boolean(), nullable=False),
        sa.Column("answer_salt", sa.String(length=64), nullable=False),
        sa.Column("answer_digest", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("position > 0", name="ck_lab_checkpoints_position"),
        sa.ForeignKeyConstraint(["version_id"], ["lab_versions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("version_id", "position", name="uq_lab_checkpoints_version_position"),
    )
    op.create_table(
        "lab_prerequisites",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("prerequisite_lab_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["prerequisite_lab_id"], ["labs.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["version_id"], ["lab_versions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("version_id", "prerequisite_lab_id", name="uq_lab_prerequisites_pair"),
    )
    op.create_index("ix_lab_prerequisites_lab", "lab_prerequisites", ["prerequisite_lab_id"])
    op.create_table(
        "lab_attempts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('in_progress', 'completed', 'abandoned')",
            name="ck_lab_attempts_status",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["version_id"], ["lab_versions.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_lab_attempts_user_started", "lab_attempts", ["user_id", "started_at"])
    op.create_index(
        "uq_lab_attempts_one_open_per_version",
        "lab_attempts",
        ["user_id", "version_id"],
        unique=True,
        sqlite_where=sa.text("status = 'in_progress'"),
        postgresql_where=sa.text("status = 'in_progress'"),
    )
    op.create_table(
        "lab_submissions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("attempt_id", sa.Uuid(), nullable=False),
        sa.Column("checkpoint_id", sa.Uuid(), nullable=False),
        sa.Column("answer_digest", sa.String(length=64), nullable=False),
        sa.Column("is_correct", sa.Boolean(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["attempt_id"], ["lab_attempts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["checkpoint_id"], ["lab_checkpoints.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_lab_submissions_attempt_created",
        "lab_submissions",
        ["attempt_id", "submitted_at"],
    )
    op.create_table(
        "lab_completions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("attempt_id", sa.Uuid(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["attempt_id"], ["lab_attempts.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["version_id"], ["lab_versions.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("attempt_id", name="uq_lab_completions_attempt"),
    )
    op.create_index(
        "ix_lab_completions_user_completed",
        "lab_completions",
        ["user_id", "completed_at"],
    )
    op.create_index(
        "ix_lab_completions_user_version",
        "lab_completions",
        ["user_id", "version_id"],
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
                "id": LAB_AUTHOR_ROLE_ID,
                "scope": "platform",
                "name": "lab_author",
                "description": "Create and edit owned Practice Lab drafts.",
                "created_at": now,
                "updated_at": now,
            }
        ],
    )
    op.bulk_insert(
        permissions,
        [
            {
                "id": LAB_AUTHOR_PERMISSION_ID,
                "key": "labs.author",
                "description": "Create and edit owned Practice Lab drafts.",
                "created_at": now,
                "updated_at": now,
            }
        ],
    )
    super_admin_id = uuid.UUID(
        str(
            op.get_bind()
            .execute(
                sa.select(sa.column("id"))
                .select_from(sa.table("roles"))
                .where(
                    sa.and_(
                        sa.column("scope") == "platform",
                        sa.column("name") == "super_admin",
                    )
                )
            )
            .scalar_one()
        )
    )
    op.bulk_insert(
        role_permissions,
        [
            {
                "id": SUPER_ADMIN_GRANT_ID,
                "role_id": super_admin_id,
                "permission_id": LAB_AUTHOR_PERMISSION_ID,
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": LAB_AUTHOR_GRANT_ID,
                "role_id": LAB_AUTHOR_ROLE_ID,
                "permission_id": LAB_AUTHOR_PERMISSION_ID,
                "created_at": now,
                "updated_at": now,
            },
        ],
    )


def downgrade() -> None:
    bind = op.get_bind()
    user_roles = sa.table("user_roles", sa.column("role_id", sa.Uuid()))
    bind.execute(user_roles.delete().where(user_roles.c.role_id == LAB_AUTHOR_ROLE_ID))
    role_permissions = sa.table(
        "role_permissions",
        sa.column("role_id", sa.Uuid()),
        sa.column("permission_id", sa.Uuid()),
    )
    bind.execute(
        role_permissions.delete().where(
            sa.or_(
                role_permissions.c.role_id == LAB_AUTHOR_ROLE_ID,
                role_permissions.c.permission_id == LAB_AUTHOR_PERMISSION_ID,
            )
        )
    )
    roles = sa.table("roles", sa.column("id", sa.Uuid()))
    permissions = sa.table("permissions", sa.column("id", sa.Uuid()))
    bind.execute(roles.delete().where(roles.c.id == LAB_AUTHOR_ROLE_ID))
    bind.execute(permissions.delete().where(permissions.c.id == LAB_AUTHOR_PERMISSION_ID))

    op.drop_index("ix_lab_completions_user_version", table_name="lab_completions")
    op.drop_index("ix_lab_completions_user_completed", table_name="lab_completions")
    op.drop_table("lab_completions")
    op.drop_index("ix_lab_submissions_attempt_created", table_name="lab_submissions")
    op.drop_table("lab_submissions")
    op.drop_index("uq_lab_attempts_one_open_per_version", table_name="lab_attempts")
    op.drop_index("ix_lab_attempts_user_started", table_name="lab_attempts")
    op.drop_table("lab_attempts")
    op.drop_index("ix_lab_prerequisites_lab", table_name="lab_prerequisites")
    op.drop_table("lab_prerequisites")
    op.drop_table("lab_checkpoints")
    op.drop_index("uq_lab_versions_single_published", table_name="lab_versions")
    op.drop_index("uq_lab_versions_single_draft", table_name="lab_versions")
    op.drop_index("ix_lab_versions_status", table_name="lab_versions")
    op.drop_table("lab_versions")
    op.drop_index("ix_labs_author_updated", table_name="labs")
    op.drop_table("labs")
    op.drop_table("lab_categories")
