"""add challenge operations and publishing history

Revision ID: b72e1fa4c5d6
Revises: a61c0de1f3b2
Create Date: 2026-12-02

"""
from typing import Sequence, Union
import uuid

from alembic import op
import sqlalchemy as sa


revision: str = "b72e1fa4c5d6"
down_revision: Union[str, None] = "a61c0de1f3b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("challenge_drafts") as batch_op:
        batch_op.drop_constraint("ck_challenge_drafts_status", type_="check")
        batch_op.create_check_constraint(
            "ck_challenge_drafts_status",
            "status IN ('draft', 'in_review', 'changes_requested', 'approved', "
            "'publishing', 'publishing_failed', 'reconciliation_required', "
            "'published', 'archived')",
        )

    op.create_table(
        "challenge_publish_attempts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("draft_id", sa.Uuid(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("outcome", sa.String(length=24), nullable=False),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("ctfd_challenge_id", sa.Integer(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "attempt_number > 0",
            name="ck_challenge_publish_attempts_number",
        ),
        sa.CheckConstraint(
            "outcome IN ('in_progress', 'published', 'failed', 'outcome_unknown')",
            name="ck_challenge_publish_attempts_outcome",
        ),
        sa.ForeignKeyConstraint(["draft_id"], ["challenge_drafts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "draft_id",
            "attempt_number",
            name="uq_challenge_publish_attempts_draft_number",
        ),
    )
    op.create_index(
        "ix_challenge_publish_attempts_draft_started",
        "challenge_publish_attempts",
        ["draft_id", "created_at"],
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE challenge_drafts "
            "SET status = 'approved' "
            "WHERE status IN ('publishing', 'publishing_failed', 'reconciliation_required')"
        )
    )
    op.drop_index(
        "ix_challenge_publish_attempts_draft_started",
        table_name="challenge_publish_attempts",
    )
    op.drop_table("challenge_publish_attempts")
    with op.batch_alter_table("challenge_drafts") as batch_op:
        batch_op.drop_constraint("ck_challenge_drafts_status", type_="check")
        batch_op.create_check_constraint(
            "ck_challenge_drafts_status",
            "status IN ('draft', 'in_review', 'changes_requested', 'approved', "
            "'published', 'archived')",
        )
