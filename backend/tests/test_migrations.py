from datetime import datetime, timezone
from pathlib import Path
import uuid

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session as OrmSession

from app.models import ChallengeDraft, ChallengePublishAttempt


def test_initial_migration_creates_auth_rbac_and_organization_schema():
    backend_dir = Path(__file__).resolve().parents[1]
    config = Config(str(backend_dir / "alembic.ini"))
    engine = create_engine("sqlite://")

    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
        command.check(config)
        tables = set(inspect(connection).get_table_names())
        assert {
            "users",
            "user_profiles",
            "sessions",
            "email_verification_tokens",
            "password_reset_tokens",
            "roles",
            "permissions",
            "user_roles",
            "role_permissions",
            "organizations",
            "organization_members",
            "organization_join_requests",
            "organization_activity",
            "teams",
            "team_members",
            "team_invitations",
            "learning_paths",
            "learning_modules",
            "learning_enrollments",
            "learning_progress",
            "user_activity",
            "notifications",
            "ctfd_team_mappings",
            "ctfd_user_mappings",
            "ctfd_sso_grants",
            "challenge_drafts",
            "challenge_reviews",
            "challenge_draft_attachments",
            "challenge_publish_attempts",
            "lab_categories",
            "labs",
            "lab_versions",
            "lab_checkpoints",
            "lab_prerequisites",
            "lab_attempts",
            "lab_submissions",
            "lab_completions",
        }.issubset(tables)
        user_columns = {column["name"] for column in inspect(connection).get_columns("users")}
        assert "google_subject" in user_columns
        assert any(
            index["name"] == "ix_users_google_subject" and index["unique"]
            for index in inspect(connection).get_indexes("users")
        )
        role_count = connection.execute(text("SELECT COUNT(*) FROM roles")).scalar_one()
        assert role_count == 16
        assert connection.execute(
            text("SELECT COUNT(*) FROM permissions WHERE key LIKE 'challenges.%'")
        ).scalar_one() == 3
        assert connection.execute(
            text("SELECT COUNT(*) FROM roles WHERE scope = 'organization' AND name = 'member'")
        ).scalar_one() == 1
        assert connection.execute(
            text("SELECT COUNT(*) FROM lab_categories WHERE is_active = 1")
        ).scalar_one() == 6
        assert connection.execute(
            text("SELECT COUNT(*) FROM permissions WHERE key = 'labs.publish'")
        ).scalar_one() == 1
        assert connection.execute(text(
            "SELECT COUNT(*) FROM role_permissions rp "
            "JOIN roles r ON r.id = rp.role_id "
            "JOIN permissions p ON p.id = rp.permission_id "
            "WHERE r.scope = 'platform' AND r.name = 'super_admin' "
            "AND p.key = 'labs.publish'"
        )).scalar_one() == 1

        command.downgrade(config, "d4a9b8c2e617")
        assert connection.execute(
            text("SELECT COUNT(*) FROM permissions WHERE key = 'labs.publish'")
        ).scalar_one() == 0
        command.upgrade(config, "head")

        command.downgrade(config, "2f8c6a1d4e73")
        downgraded_tables = set(inspect(connection).get_table_names())
        assert "organization_join_requests" not in downgraded_tables
        assert "ctfd_team_mappings" not in downgraded_tables
        assert "ctfd_user_mappings" not in downgraded_tables
        assert "ctfd_sso_grants" not in downgraded_tables
        command.upgrade(config, "head")
        assert connection.execute(text("SELECT COUNT(*) FROM roles")).scalar_one() == 16

        command.downgrade(config, "e84d0c7a19b2")
        rolled_back_tables = set(inspect(connection).get_table_names())
        assert "lab_categories" not in rolled_back_tables
        assert connection.execute(
            text("SELECT COUNT(*) FROM roles WHERE scope = 'platform' AND name = 'lab_author'")
        ).scalar_one() == 0
        command.upgrade(config, "head")
        assert "lab_categories" in inspect(connection).get_table_names()

    engine.dispose()


def test_challenge_operations_migration_upgrade_and_downgrade_are_safe():
    backend_dir = Path(__file__).resolve().parents[1]
    config = Config(str(backend_dir / "alembic.ini"))
    engine = create_engine("sqlite://")

    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "a61c0de1f3b2")
        assert "challenge_publish_attempts" not in inspect(connection).get_table_names()

        command.upgrade(config, "e84d0c7a19b2")
        inspector = inspect(connection)
        assert "walkthrough_markdown" in {
            column["name"] for column in inspector.get_columns("challenge_drafts")
        }
        assert "ctfd_challenge_attempts" in inspector.get_table_names()
        attempt_indexes = {
            index["name"] for index in inspector.get_indexes("ctfd_challenge_attempts")
        }
        assert "ix_ctfd_challenge_attempts_created" in attempt_indexes
        assert "challenge_publish_attempts" in inspector.get_table_names()
        indexes = {
            index["name"]
            for index in inspector.get_indexes("challenge_publish_attempts")
        }
        assert "ix_challenge_publish_attempts_draft_started" in indexes
        unique_constraints = {
            constraint["name"]
            for constraint in inspector.get_unique_constraints("challenge_publish_attempts")
        }
        assert "uq_challenge_publish_attempts_draft_number" in unique_constraints
        status_check = next(
            check["sqltext"]
            for check in inspector.get_check_constraints("challenge_drafts")
            if check["name"] == "ck_challenge_drafts_status"
        )
        assert "reconciliation_required" in status_check
        assert "'rejected'" in status_check

        draft_ids = {
            status: uuid.uuid4()
            for status in (
                "draft",
                "in_review",
                "changes_requested",
                "approved",
                "rejected",
                "publishing",
                "publishing_failed",
                "reconciliation_required",
                "published",
                "archived",
            )
        }
        # Insert the owner with plain SQL: the ORM User model describes the latest
        # schema, which has columns (such as google_subject) that this older
        # revision does not have yet.
        owner_id = uuid.uuid4()
        created_at = datetime.now(timezone.utc).isoformat(sep=" ")
        connection.execute(
            text(
                "INSERT INTO users "
                "(id, username, email, password_hash, status, created_at, updated_at) "
                "VALUES (:id, :username, :email, :password_hash, 'active', "
                ":created_at, :created_at)"
            ),
            {
                "id": owner_id.hex,
                "username": "migration-owner",
                "email": "migration-owner@example.com",
                "password_hash": "not-a-real-password-hash",
                "created_at": created_at,
            },
        )
        with OrmSession(bind=connection) as session:
            drafts = [
                ChallengeDraft(
                    id=draft_id,
                    title=f"Migration {draft_status}",
                    short_description="Migration fixture",
                    category="Network Security",
                    difficulty="easy",
                    description_markdown="A migration fixture challenge.",
                    learning_objectives=["Migration safety"],
                    prerequisites=[],
                    challenge_type="standard",
                    point_value=100,
                    author_id=owner_id,
                    status=draft_status,
                    publish_status=(
                        "pending"
                        if draft_status == "publishing"
                        else "failed"
                        if draft_status in {"publishing_failed", "reconciliation_required"}
                        else "published"
                        if draft_status == "published"
                        else "not_started"
                    ),
                    ctfd_challenge_id=701 if draft_status == "publishing_failed" else None,
                )
                for draft_status, draft_id in draft_ids.items()
            ]
            session.add_all(drafts)
            session.flush()
            session.add(
                ChallengePublishAttempt(
                    draft_id=draft_ids["reconciliation_required"],
                    actor_user_id=owner_id,
                    attempt_number=1,
                    outcome="outcome_unknown",
                    error_code="ctfd_outcome_unknown",
                )
            )
            session.commit()

        command.downgrade(config, "a61c0de1f3b2")
        downgraded_tables = set(inspect(connection).get_table_names())
        assert "challenge_publish_attempts" not in downgraded_tables
        downgraded_rows = {
            draft_id: (status, publish_status, ctfd_challenge_id)
            for draft_id, status, publish_status, ctfd_challenge_id in connection.execute(
                text(
                    "SELECT id, status, publish_status, ctfd_challenge_id "
                    "FROM challenge_drafts"
                )
            ).all()
        }
        for draft_status in (
            "draft",
            "in_review",
            "changes_requested",
            "approved",
            "published",
            "archived",
        ):
            assert downgraded_rows[draft_ids[draft_status].hex][0] == draft_status
        assert downgraded_rows[draft_ids["rejected"].hex][0] == "changes_requested"
        for draft_status in (
            "publishing",
            "publishing_failed",
            "reconciliation_required",
        ):
            assert downgraded_rows[draft_ids[draft_status].hex][0] == "approved"
        assert downgraded_rows[draft_ids["publishing"].hex][1] == "pending"
        assert downgraded_rows[draft_ids["publishing_failed"].hex] == (
            "approved",
            "failed",
            701,
        )
        assert downgraded_rows[draft_ids["reconciliation_required"].hex][1] == "failed"
        legacy_status_check = next(
            check["sqltext"]
            for check in inspect(connection).get_check_constraints("challenge_drafts")
            if check["name"] == "ck_challenge_drafts_status"
        )
        assert "reconciliation_required" not in legacy_status_check

    engine.dispose()
