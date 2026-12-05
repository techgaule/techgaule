"""make rejected challenge submissions terminal

Revision ID: e84d0c7a19b2
Revises: e21a6d9c4b73
Create Date: 2026-12-05
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e84d0c7a19b2"
down_revision: Union[str, None] = "e21a6d9c4b73"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("challenge_drafts") as batch_op:
        batch_op.drop_constraint("ck_challenge_drafts_status", type_="check")
        batch_op.create_check_constraint(
            "ck_challenge_drafts_status",
            "status IN ('draft', 'in_review', 'changes_requested', 'approved', "
            "'rejected', 'publishing', 'publishing_failed', "
            "'reconciliation_required', 'published', 'archived')",
        )


def downgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE challenge_drafts SET status = 'changes_requested' "
            "WHERE status = 'rejected'"
        )
    )
    with op.batch_alter_table("challenge_drafts") as batch_op:
        batch_op.drop_constraint("ck_challenge_drafts_status", type_="check")
        batch_op.create_check_constraint(
            "ck_challenge_drafts_status",
            "status IN ('draft', 'in_review', 'changes_requested', 'approved', "
            "'publishing', 'publishing_failed', 'reconciliation_required', "
            "'published', 'archived')",
        )
