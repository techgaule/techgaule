from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text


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
        }.issubset(tables)
        role_count = connection.execute(text("SELECT COUNT(*) FROM roles")).scalar_one()
        assert role_count == 13
        assert connection.execute(
            text("SELECT COUNT(*) FROM roles WHERE scope = 'organization' AND name = 'member'")
        ).scalar_one() == 1

        command.downgrade(config, "2f8c6a1d4e73")
        downgraded_tables = set(inspect(connection).get_table_names())
        assert "organization_join_requests" not in downgraded_tables
        assert "ctfd_team_mappings" not in downgraded_tables
        assert "ctfd_user_mappings" not in downgraded_tables
        assert "ctfd_sso_grants" not in downgraded_tables
        command.upgrade(config, "head")
        assert connection.execute(text("SELECT COUNT(*) FROM roles")).scalar_one() == 13

    engine.dispose()
