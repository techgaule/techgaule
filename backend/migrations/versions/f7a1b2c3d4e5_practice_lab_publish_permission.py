"""add practice lab publish permission

Revision ID: f7a1b2c3d4e5
Revises: d4a9b8c2e617
Create Date: 2026-12-15
"""

from datetime import datetime, timezone
from typing import Sequence, Union
import uuid

from alembic import op
import sqlalchemy as sa


revision: str = "f7a1b2c3d4e5"
down_revision: Union[str, None] = "d4a9b8c2e617"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

LAB_PUBLISH_PERMISSION_ID = uuid.UUID("f7a1b2c3-d4e5-4f60-8000-000000000001")
SUPER_ADMIN_LAB_PUBLISH_GRANT_ID = uuid.UUID("f7a1b2c3-d4e5-4f60-8000-000000000002")


def upgrade() -> None:
    bind = op.get_bind()
    permissions = sa.table(
        "permissions",
        sa.column("id", sa.Uuid()),
        sa.column("key", sa.String()),
        sa.column("description", sa.String()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    roles = sa.table(
        "roles",
        sa.column("id", sa.Uuid()),
        sa.column("scope", sa.String()),
        sa.column("name", sa.String()),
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
    permission_id = bind.execute(
        sa.select(sa.column("id"))
        .select_from(permissions)
        .where(permissions.c.key == "labs.publish")
    ).scalar()

    if permission_id is None:
        permission_id = LAB_PUBLISH_PERMISSION_ID
        op.bulk_insert(
            permissions,
            [{
                "id": LAB_PUBLISH_PERMISSION_ID,
                "key": "labs.publish",
                "description": "Publish and retire Practice Lab versions.",
                "created_at": now,
                "updated_at": now,
            }],
        )

    super_admin_id = bind.execute(
        sa.select(roles.c.id).where(
            roles.c.scope == "platform",
            roles.c.name == "super_admin",
        )
    ).scalar()
    if super_admin_id is None:
        return

    existing_assignment = bind.execute(
        sa.select(role_permissions.c.id).where(
            role_permissions.c.role_id == super_admin_id,
            role_permissions.c.permission_id == permission_id,
        )
    ).scalar()
    if existing_assignment is None:
        op.bulk_insert(
            role_permissions,
            [{
                "id": SUPER_ADMIN_LAB_PUBLISH_GRANT_ID,
                "role_id": super_admin_id,
                "permission_id": permission_id,
                "created_at": now,
                "updated_at": now,
            }],
        )


def downgrade() -> None:
    bind = op.get_bind()
    role_permissions = sa.table(
        "role_permissions",
        sa.column("id", sa.Uuid()),
    )
    permissions = sa.table(
        "permissions",
        sa.column("id", sa.Uuid()),
        sa.column("key", sa.String()),
    )

    bind.execute(
        role_permissions.delete().where(
            role_permissions.c.id == SUPER_ADMIN_LAB_PUBLISH_GRANT_ID
        )
    )
    existing_permission = bind.execute(
        sa.select(permissions.c.id).where(
            permissions.c.id == LAB_PUBLISH_PERMISSION_ID,
            permissions.c.key == "labs.publish",
        )
    ).scalar()
    if existing_permission is not None:
        bind.execute(
            permissions.delete().where(permissions.c.id == LAB_PUBLISH_PERMISSION_ID)
        )
