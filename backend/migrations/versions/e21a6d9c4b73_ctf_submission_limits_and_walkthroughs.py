"""add CTF attempt limits and challenge walkthroughs

Revision ID: e21a6d9c4b73
Revises: f4b8c2d91a60
Create Date: 2026-12-09
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e21a6d9c4b73"
down_revision: Union[str, None] = "f4b8c2d91a60"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "challenge_drafts",
        sa.Column("walkthrough_markdown", sa.Text(), server_default="", nullable=False),
    )
    op.create_table(
        "ctfd_challenge_attempts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("challenge_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "challenge_id > 0",
            name="ck_ctfd_challenge_attempts_challenge_id",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_ctfd_challenge_attempts_created",
        "ctfd_challenge_attempts",
        ["created_at"],
    )
    op.create_index(
        "ix_ctfd_challenge_attempts_user_challenge_created",
        "ctfd_challenge_attempts",
        ["user_id", "challenge_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_ctfd_challenge_attempts_created",
        table_name="ctfd_challenge_attempts",
    )
    op.drop_index(
        "ix_ctfd_challenge_attempts_user_challenge_created",
        table_name="ctfd_challenge_attempts",
    )
    op.drop_table("ctfd_challenge_attempts")
    op.drop_column("challenge_drafts", "walkthrough_markdown")
