"""Read-only verification of the PostgreSQL schema and Alembic state."""

from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import create_engine, text

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.scripts.database_common import (
    ROOT,
    alembic_revision_state,
    check_vector_column,
    expected_metadata,
    inspect_schema,
    load_database_config,
)


def verify_database(env_path: Path | None = None) -> bool:
    database = load_database_config(env_path) if env_path else load_database_config()
    engine = create_engine(database.app_url, pool_pre_ping=True)
    try:
        with engine.connect() as connection:
            name = connection.execute(text("SELECT current_database()" )).scalar_one()
            version = connection.execute(text("SELECT version()" )).scalar_one()
            revision_table = connection.execute(text("SELECT to_regclass('public.alembic_version')")).scalar_one()
            current_revision = None
            if revision_table is not None:
                current_revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one_or_none()

        heads, source_head = alembic_revision_state(ROOT / "alembic.ini")
        issues: list[str] = []
        if name != database.database_name:
            issues.append(f"Connected database '{name}' does not match configured database '{database.database_name}'.")
        if len(heads) != 1:
            issues.append(f"Alembic source has {len(heads)} heads; expected one migration head.")
        elif current_revision != source_head:
            issues.append(f"Alembic is at {current_revision or 'no revision'}; source head is {source_head}.")

        metadata = expected_metadata()
        issues.extend(inspect_schema(engine, metadata))
        issues.extend(check_vector_column(engine))
        with engine.connect() as connection:
            extension = connection.execute(text("SELECT extversion FROM pg_extension WHERE extname='vector'")).scalar_one_or_none()

        print(f"PostgreSQL: reachable ({version.splitlines()[0]})")
        print(f"Database: {name}")
        print(f"Alembic revision: {current_revision or 'not initialized'} (expected {source_head})")
        print(f"pgvector: {('installed ' + extension) if extension else 'missing'}; expected embedding dimension: 384")
        print(f"Expected model tables: {len(metadata.tables)}")
        if issues:
            print("Database is NOT ready:")
            for issue in issues:
                print(f"- {issue}")
            return False
        print("Database is ready for the current backend schema.")
        return True
    finally:
        engine.dispose()


def main() -> int:
    try:
        return 0 if verify_database() else 1
    except Exception as exc:
        if isinstance(exc, ValueError):
            print(f"Database verification stopped: {exc}", file=sys.stderr)
            return 1
        print(f"Database verification failed ({type(exc).__name__}). Check PostgreSQL service, credentials, and network access.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
