"""add dashboard learning activity schema

Revision ID: 2f8c6a1d4e73
Revises: 7d2e32badd35
Create Date: 2026-12-01

"""
from typing import Sequence, Union
import uuid
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa


revision: str = "2f8c6a1d4e73"
down_revision: Union[str, None] = "7d2e32badd35"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("user_profiles", sa.Column("website", sa.String(length=2048), nullable=True))
    op.add_column("user_profiles", sa.Column("github_url", sa.String(length=2048), nullable=True))
    op.add_column("user_profiles", sa.Column("linkedin_url", sa.String(length=2048), nullable=True))

    op.create_table(
        "learning_paths",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("difficulty", sa.String(length=24), nullable=False),
        sa.Column("thumbnail", sa.String(length=2048), nullable=True),
        sa.Column("published", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug", name="uq_learning_paths_slug"),
    )
    op.create_index("ix_learning_paths_published", "learning_paths", ["published"], unique=False)

    op.create_table(
        "learning_modules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("learning_path_id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("published", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["learning_path_id"], ["learning_paths.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("learning_path_id", "slug", name="uq_learning_modules_path_slug"),
    )
    op.create_index("ix_learning_modules_path", "learning_modules", ["learning_path_id", "position"], unique=False)

    op.create_table(
        "learning_enrollments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("learning_path_id", sa.Uuid(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_accessed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["learning_path_id"], ["learning_paths.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "learning_path_id", name="uq_learning_enrollments_user_path"),
    )
    op.create_index("ix_learning_enrollments_user", "learning_enrollments", ["user_id", "updated_at"], unique=False)

    op.create_table(
        "learning_progress",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("enrollment_id", sa.Uuid(), nullable=False),
        sa.Column("module_id", sa.Uuid(), nullable=False),
        sa.Column("completed", sa.Boolean(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["enrollment_id"], ["learning_enrollments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["module_id"], ["learning_modules.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("enrollment_id", "module_id", name="uq_learning_progress_enrollment_module"),
    )
    op.create_index("ix_learning_progress_enrollment", "learning_progress", ["enrollment_id"], unique=False)

    op.create_table(
        "user_activity",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("metadata_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_user_activity_user_created", "user_activity", ["user_id", "created_at"], unique=False)
    op.create_index("ix_user_activity_event", "user_activity", ["event_type"], unique=False)

    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("message", sa.String(length=500), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_notifications_user_created", "notifications", ["user_id", "created_at"], unique=False)
    op.create_index("ix_notifications_user_unread", "notifications", ["user_id", "read_at"], unique=False)

    learning_paths = sa.table(
        "learning_paths",
        sa.column("id", sa.Uuid()),
        sa.column("slug", sa.String()),
        sa.column("title", sa.String()),
        sa.column("description", sa.Text()),
        sa.column("category", sa.String()),
        sa.column("difficulty", sa.String()),
        sa.column("published", sa.Boolean()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    now = datetime.now(timezone.utc)
    paths = [
        ("cybersecurity-fundamentals", "Cybersecurity Fundamentals", "Build a strong foundation in security concepts and ethical practice.", "Security Fundamentals", "Beginner"),
        ("network-security", "Network Security", "Understand network communication and defensive traffic analysis.", "Networking", "Beginner"),
        ("web-application-security", "Web Application Security", "Learn to recognize and reason about common web security risks.", "Web Security", "Intermediate"),
        ("digital-forensics", "Digital Forensics", "Follow evidence across files, metadata, and digital artifacts.", "Digital Forensics", "Intermediate"),
        ("ethical-hacking", "Ethical Hacking", "Develop a responsible testing mindset in authorized environments.", "Offensive Security", "Intermediate"),
        ("linux-system-security", "Linux & System Security", "Learn command-line fundamentals, permissions, and system hardening.", "Linux", "Beginner"),
    ]
    path_ids: dict[str, uuid.UUID] = {}
    for slug, title, description, category, difficulty in paths:
        path_id = uuid.uuid4()
        path_ids[slug] = path_id
        op.bulk_insert(
            learning_paths,
            [{
                "id": path_id,
                "slug": slug,
                "title": title,
                "description": description,
                "category": category,
                "difficulty": difficulty,
                "published": True,
                "created_at": now,
                "updated_at": now,
            }],
        )

    learning_modules = sa.table(
        "learning_modules",
        sa.column("id", sa.Uuid()),
        sa.column("learning_path_id", sa.Uuid()),
        sa.column("slug", sa.String()),
        sa.column("title", sa.String()),
        sa.column("position", sa.Integer()),
        sa.column("published", sa.Boolean()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    for slug, path_id in path_ids.items():
        op.bulk_insert(
            learning_modules,
            [
                {"id": uuid.uuid4(), "learning_path_id": path_id, "slug": "orientation", "title": "Orientation", "position": 1, "published": True, "created_at": now, "updated_at": now},
                {"id": uuid.uuid4(), "learning_path_id": path_id, "slug": "core-concepts", "title": "Core Concepts", "position": 2, "published": True, "created_at": now, "updated_at": now},
                {"id": uuid.uuid4(), "learning_path_id": path_id, "slug": "knowledge-check", "title": "Knowledge Check", "position": 3, "published": True, "created_at": now, "updated_at": now},
            ],
        )


def downgrade() -> None:
    op.drop_index("ix_notifications_user_unread", table_name="notifications")
    op.drop_index("ix_notifications_user_created", table_name="notifications")
    op.drop_table("notifications")
    op.drop_index("ix_user_activity_event", table_name="user_activity")
    op.drop_index("ix_user_activity_user_created", table_name="user_activity")
    op.drop_table("user_activity")
    op.drop_index("ix_learning_progress_enrollment", table_name="learning_progress")
    op.drop_table("learning_progress")
    op.drop_index("ix_learning_enrollments_user", table_name="learning_enrollments")
    op.drop_table("learning_enrollments")
    op.drop_index("ix_learning_modules_path", table_name="learning_modules")
    op.drop_table("learning_modules")
    op.drop_index("ix_learning_paths_published", table_name="learning_paths")
    op.drop_table("learning_paths")
    op.drop_column("user_profiles", "linkedin_url")
    op.drop_column("user_profiles", "github_url")
    op.drop_column("user_profiles", "website")
