
"""Initialize a local PostgreSQL database without resetting existing data."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.scripts.database_common import (
    ROOT,
    check_vector_column,
    expected_metadata,
    inspect_schema,
    load_database_config,
)


def _exec_utility(
    connection,
    statement: str,
    parameters: dict[str, str],
) -> None:
    """Execute an identifier/password-safe PostgreSQL utility statement."""
    generated = connection.execute(
        text(statement),
        parameters,
    ).scalar_one()

    connection.exec_driver_sql(generated)


def initialize_database(
    config_path: Path | None = None,
    env_path: Path | None = None,
) -> None:
    database = (
        load_database_config(env_path)
        if env_path
        else load_database_config()
    )

    admin_engine = create_engine(
        database.admin_url,
        pool_pre_ping=True,
    )

    print("Connecting to PostgreSQL administrative database...")

    try:
        with admin_engine.connect() as connection:
            version = connection.execute(
                text("SELECT version()")
            ).scalar_one()

            available = connection.execute(
                text(
                    "SELECT EXISTS ("
                    "SELECT 1 FROM pg_available_extensions "
                    "WHERE name = 'vector'"
                    ")"
                )
            ).scalar_one()

            if not available:
                raise RuntimeError(
                    "pgvector server files are unavailable to this "
                    "PostgreSQL installation. Install the pgvector "
                    "extension matching PostgreSQL 18, then rerun setup."
                )

            role_exists = connection.execute(
                text(
                    "SELECT EXISTS ("
                    "SELECT 1 FROM pg_roles WHERE rolname = :name"
                    ")"
                ),
                {"name": database.app_username},
            ).scalar_one()

        print(
            f"PostgreSQL is reachable ({version.splitlines()[0]}). "
            "Required extension files are available."
        )

        # Create the application role if it does not exist.
        if not role_exists:
            print("Creating the configured application role...")

            with admin_engine.begin() as connection:
                _exec_utility(
                    connection,
                    """
                    SELECT format(
                        'CREATE ROLE %I LOGIN PASSWORD %L',
                        CAST(:role AS text),
                        CAST(:password AS text)
                    )
                    """,
                    {
                        "role": database.app_username,
                        "password": database.app_password,
                    },
                )
        else:
            print(
                "Configured application role already exists; "
                "leaving its settings unchanged."
            )

        # Check whether the project database already exists.
        with admin_engine.connect() as connection:
            db_exists = connection.execute(
                text(
                    "SELECT EXISTS ("
                    "SELECT 1 FROM pg_database WHERE datname = :name"
                    ")"
                ),
                {"name": database.database_name},
            ).scalar_one()

            owner = connection.execute(
                text(
                    "SELECT pg_get_userbyid(datdba) "
                    "FROM pg_database WHERE datname = :name"
                ),
                {"name": database.database_name},
            ).scalar_one_or_none()

        if not db_exists:
            print("Creating the project database...")

            with admin_engine.connect().execution_options(
                isolation_level="AUTOCOMMIT"
            ) as connection:
                _exec_utility(
                    connection,
                    """
                    SELECT format(
                        'CREATE DATABASE %I OWNER %I',
                        CAST(:database AS text),
                        CAST(:role AS text)
                    )
                    """,
                    {
                        "database": database.database_name,
                        "role": database.app_username,
                    },
                )

        elif owner != database.app_username:
            raise RuntimeError(
                "The configured project database already exists but "
                "is owned by a different role. No ownership or data "
                "was changed. Use the correct POSTGRES_DB/role "
                "settings or resolve ownership manually."
            )

        else:
            print(
                "Project database already exists with the configured "
                "owner; preserving all data."
            )

        target_engine = create_engine(
            database.app_url,
            pool_pre_ping=True,
        )

        admin_target_engine = create_engine(
            database.admin_url.set(
                database=database.database_name
            ),
            pool_pre_ping=True,
        )

        try:
            # Verify application database connection.
            with target_engine.connect() as connection:
                connected_db = connection.execute(
                    text("SELECT current_database()")
                ).scalar_one()

                if connected_db != database.database_name:
                    raise RuntimeError(
                        "Connected database name does not match "
                        "the configured project database."
                    )

            # Check pgvector installation in the project database.
            with admin_target_engine.begin() as connection:
                extension = connection.execute(
                    text(
                        "SELECT EXISTS ("
                        "SELECT 1 FROM pg_extension "
                        "WHERE extname = 'vector'"
                        ")"
                    )
                ).scalar_one()

            if not extension:
                print(
                    "Enabling the required pgvector extension "
                    "in the project database..."
                )

                with admin_target_engine.begin() as connection:
                    connection.execute(
                        text(
                            "CREATE EXTENSION IF NOT EXISTS vector"
                        )
                    )

            # Protect existing unmanaged database schemas.
            with target_engine.connect() as connection:
                version_table = connection.execute(
                    text(
                        "SELECT to_regclass('public.alembic_version')"
                    )
                ).scalar_one()

                unmanaged = connection.execute(
                    text(
                        "SELECT tablename FROM pg_tables "
                        "WHERE schemaname = 'public' "
                        "AND tablename <> 'alembic_version' "
                        "ORDER BY tablename"
                    )
                ).scalars().all()

            if version_table is None and unmanaged:
                raise RuntimeError(
                    "The target database contains tables but has "
                    "no Alembic version table. For safety, migrations "
                    "were not run. Back up and review this database "
                    "before adopting it."
                )

            # Apply migrations.
            print(
                "Applying the existing Alembic migration chain to head..."
            )

            os.environ["DATABASE_URL"] = (
                database.app_url.render_as_string(
                    hide_password=False
                )
            )

            alembic_config = Config(
                str(config_path or ROOT / "alembic.ini")
            )

            command.upgrade(alembic_config, "head")

            # Verify the final database schema.
            print(
                "Verifying tables, columns, constraints, indexes, "
                "extensions, and vector dimension..."
            )

            schema_issues = inspect_schema(
                target_engine,
                expected_metadata(),
            )

            schema_issues.extend(
                check_vector_column(target_engine)
            )

            if schema_issues:
                raise RuntimeError(
                    "Schema verification failed:\n- "
                    + "\n- ".join(schema_issues)
                )

            print(
                "Database initialization and schema verification "
                f"completed for '{database.database_name}'."
            )

        finally:
            target_engine.dispose()
            admin_target_engine.dispose()

    finally:
        admin_engine.dispose()


def main() -> int:
    try:
        initialize_database()
        return 0

    except Exception as exc:
        # Do not expose passwords or database connection details.
        if isinstance(exc, (ValueError, RuntimeError)):
            print(
                f"Database setup stopped: {exc}",
                file=sys.stderr,
            )
        else:
            print(
                f"Database setup stopped ({type(exc).__name__}). "
                "Check PostgreSQL service, credentials, and network access.",
                file=sys.stderr,
            )

        return 1


if __name__ == "__main__":
    raise SystemExit(main())
