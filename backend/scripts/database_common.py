"""Shared configuration and schema inspection for database utilities."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

from dotenv import dotenv_values
from sqlalchemy import Enum, MetaData, inspect, text
from sqlalchemy.engine import URL, make_url

ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = ROOT / ".env"


@dataclass(frozen=True)
class DatabaseConfig:
    app_url: URL = field(repr=False)
    admin_url: URL = field(repr=False)
    database_name: str
    app_username: str
    app_password: str = field(repr=False)


def _value(values: Mapping[str, str | None], key: str) -> str:
    value = (values.get(key) or "").strip()
    return value


def _is_placeholder(value: str) -> bool:
    normalized = value.casefold()
    return not value or any(token in normalized for token in (
        "your_password", "paste_your", "replace_me", "changeme", "url_encoded_password",
        "your_username", "your_database", "example.com",
    ))


def load_database_config(env_path: Path = ENV_FILE, environ: Mapping[str, str] | None = None) -> DatabaseConfig:
    """Load root .env with process environment taking precedence; never logs values."""
    if not env_path.is_file():
        raise ValueError(f"Configuration file not found: {env_path}. Copy .env.example to .env and fill it in.")
    values = {k: v for k, v in dotenv_values(env_path, interpolate=False).items()}
    values.update(dict(os.environ if environ is None else environ))

    raw_url = _value(values, "DATABASE_URL")
    if not _is_placeholder(raw_url):
        try:
            app_url = make_url(raw_url)
        except Exception as exc:
            raise ValueError("DATABASE_URL is not a valid SQLAlchemy URL.") from exc
    else:
        required = ("POSTGRES_HOST", "POSTGRES_PORT", "POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB")
        missing = [key for key in required if _is_placeholder(_value(values, key))]
        if missing:
            raise ValueError("Fill in DATABASE_URL or these .env settings: " + ", ".join(missing))
        try:
            app_url = URL.create(
                "postgresql+psycopg",
                username=_value(values, "POSTGRES_USER"),
                password=_value(values, "POSTGRES_PASSWORD"),
                host=_value(values, "POSTGRES_HOST"),
                port=int(_value(values, "POSTGRES_PORT")),
                database=_value(values, "POSTGRES_DB"),
            )
        except (TypeError, ValueError) as exc:
            raise ValueError("POSTGRES_PORT must be a valid TCP port.") from exc

    if app_url.get_backend_name() != "postgresql":
        raise ValueError("DATABASE_URL must use PostgreSQL.")
    app_url = app_url.set(drivername="postgresql+psycopg")
    if not app_url.database or not app_url.username or app_url.password is None:
        raise ValueError("The application database URL must include a database, username, and password.")
    if _is_placeholder(app_url.password):
        raise ValueError("Replace the placeholder password in DATABASE_URL or POSTGRES_PASSWORD.")

    admin_raw = _value(values, "POSTGRES_ADMIN_URL")
    if admin_raw and not _is_placeholder(admin_raw):
        try:
            admin_url = make_url(admin_raw)
        except Exception as exc:
            raise ValueError("POSTGRES_ADMIN_URL is not a valid SQLAlchemy URL.") from exc
    else:
        admin_required = ("POSTGRES_ADMIN_USER", "POSTGRES_ADMIN_PASSWORD")
        missing = [key for key in admin_required if _is_placeholder(_value(values, key))]
        if missing:
            raise ValueError("Configure POSTGRES_ADMIN_URL or fill in: " + ", ".join(missing))
        try:
            admin_url = URL.create(
                "postgresql+psycopg",
                username=_value(values, "POSTGRES_ADMIN_USER"),
                password=_value(values, "POSTGRES_ADMIN_PASSWORD"),
                host=_value(values, "POSTGRES_ADMIN_HOST") or app_url.host or "localhost",
                port=int(_value(values, "POSTGRES_ADMIN_PORT") or app_url.port or 5432),
                database="postgres",
            )
        except (TypeError, ValueError) as exc:
            raise ValueError("POSTGRES_ADMIN_PORT must be a valid TCP port.") from exc
    if admin_url.get_backend_name() != "postgresql" or not admin_url.username or admin_url.password is None:
        raise ValueError("The PostgreSQL administrative connection must include a username and password.")
    admin_url = admin_url.set(drivername="postgresql+psycopg", database="postgres")
    return DatabaseConfig(
        app_url=app_url,
        admin_url=admin_url,
        database_name=app_url.database,
        app_username=app_url.username,
        app_password=app_url.password,
    )


def expected_metadata() -> MetaData:
    """Import every model module so metadata includes the complete current schema."""
    from backend.app.models import user, patient, retinal_image, prediction, report  # noqa: F401
    from backend.app.models import knowledge_document, document_embedding, clinical_workflow  # noqa: F401
    from backend.app.database.connection import Base

    return Base.metadata


def inspect_schema(engine, metadata: MetaData | None = None) -> list[str]:
    """Return schema mismatches without modifying the connected database."""
    metadata = metadata or expected_metadata()
    inspector = inspect(engine)
    errors: list[str] = []
    actual_tables = set(inspector.get_table_names(schema="public"))
    expected_tables = set(metadata.tables)

    for table_name in sorted(expected_tables - actual_tables):
        errors.append(f"Missing table: public.{table_name}")

    for table_name in sorted(expected_tables & actual_tables):
        table = metadata.tables[table_name]
        actual_columns = {column["name"]: column for column in inspector.get_columns(table_name, schema="public")}
        for column in table.columns:
            actual = actual_columns.get(column.name)
            if actual is None:
                errors.append(f"Missing column: {table_name}.{column.name}")
                continue
            if bool(actual.get("nullable", True)) != bool(column.nullable):
                errors.append(f"Nullability mismatch: {table_name}.{column.name}")
            expected_type = column.type
            actual_type = actual.get("type")
            if actual_type is not None and expected_type.__class__.__name__.casefold() != "vector":
                if actual_type._type_affinity is not expected_type._type_affinity:
                    errors.append(f"Column type mismatch: {table_name}.{column.name}")

        expected_pk = tuple(column.name for column in table.primary_key.columns)
        actual_pk = tuple(inspector.get_pk_constraint(table_name, schema="public").get("constrained_columns") or ())
        if actual_pk != expected_pk:
            errors.append(f"Primary key mismatch: {table_name}")

        actual_fks = {
            (tuple(fk.get("constrained_columns") or ()), fk.get("referred_table"),
             tuple(fk.get("referred_columns") or ()), (fk.get("options") or {}).get("ondelete", "").upper())
            for fk in inspector.get_foreign_keys(table_name, schema="public")
        }
        for fk in table.foreign_key_constraints:
            referred = list(fk.elements)
            expected = (
                tuple(element.parent.name for element in referred),
                referred[0].column.table.name,
                tuple(element.column.name for element in referred),
                (fk.ondelete or "").upper(),
            )
            if expected not in actual_fks:
                errors.append(f"Missing or mismatched foreign key: {table_name}({', '.join(expected[0])})")

        actual_unique = {
            (tuple(item.get("column_names") or ()), item.get("name"))
            for item in inspector.get_unique_constraints(table_name, schema="public")
        }
        actual_unique |= {
            (tuple(item.get("column_names") or ()), item.get("name"))
            for item in inspector.get_indexes(table_name, schema="public") if item.get("unique")
        }
        for constraint in table.constraints:
            if constraint.__class__.__name__ == "UniqueConstraint":
                cols = tuple(column.name for column in constraint.columns)
                if not any(actual_cols == cols and (constraint.name is None or name == constraint.name)
                           for actual_cols, name in actual_unique):
                    errors.append(f"Missing unique constraint: {table_name}({', '.join(cols)})")

        actual_checks = {item.get("name") for item in inspector.get_check_constraints(table_name, schema="public")}
        for constraint in table.constraints:
            if constraint.__class__.__name__ == "CheckConstraint" and constraint.name not in actual_checks:
                errors.append(f"Missing check constraint: {table_name}.{constraint.name}")

        actual_indexes = {
            item.get("name"): item for item in inspector.get_indexes(table_name, schema="public")
        }
        for index in table.indexes:
            actual_index = actual_indexes.get(index.name)
            if actual_index is None:
                errors.append(f"Missing index: {table_name}.{index.name}")
                continue
            expected_index_columns = tuple(column.name for column in index.columns)
            actual_index_columns = tuple(actual_index.get("column_names") or ())
            if expected_index_columns != actual_index_columns or bool(actual_index.get("unique")) != bool(index.unique):
                errors.append(f"Index definition mismatch: {table_name}.{index.name}")

    expected_enums = {
        column.type.name
        for table in metadata.tables.values()
        for column in table.columns
        if isinstance(column.type, Enum) and column.type.native_enum
    }
    actual_enums = {item["name"] for item in inspector.get_enums(schema="public")}
    for enum_name in sorted(expected_enums - actual_enums):
        errors.append(f"Missing PostgreSQL enum type: {enum_name}")
    for enum_name in sorted(actual_enums - expected_enums):
        errors.append(f"Unexpected PostgreSQL enum type: {enum_name}")

    return errors


def alembic_revision_state(config_path: Path = ROOT / "alembic.ini") -> tuple[set[str], str | None]:
    from alembic.script import ScriptDirectory
    from alembic.config import Config

    script = ScriptDirectory.from_config(Config(str(config_path)))
    return set(script.get_heads()), script.get_current_head()


def check_vector_column(engine, dimension: int = 384) -> list[str]:
    issues: list[str] = []
    with engine.connect() as connection:
        extension = connection.execute(text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")).scalar_one_or_none()
        if extension is None:
            issues.append("Required extension is not installed in the project database: vector")
        vector_type = connection.execute(text(
            "SELECT format_type(a.atttypid, a.atttypmod) "
            "FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND c.relname = 'document_embeddings' "
            "AND a.attname = 'embedding' AND NOT a.attisdropped"
        )).scalar_one_or_none()
        if vector_type is not None and vector_type.casefold() != f"vector({dimension})":
            issues.append(f"document_embeddings.embedding is {vector_type}; expected vector({dimension})")
        elif vector_type is None:
            issues.append("Missing vector column: document_embeddings.embedding")
    return issues
