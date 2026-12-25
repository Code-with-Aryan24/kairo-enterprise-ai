"""Explicit PostgreSQL/SQLite selection for chat and telemetry.

Application roles are separate, and PostgreSQL errors never trigger a fallback
to the old SQLite snapshots. Connections are opened only when needed.
"""
import os
from contextlib import contextmanager

from dotenv import dotenv_values

from app.database.postgres_db import BACKEND_DIR


class PersistenceDatabaseError(RuntimeError):
    """Sanitized persistence configuration or PostgreSQL failure."""


_ROLES = {
    "chat": "kairo_chat_writer",
    "telemetry": "kairo_telemetry_writer",
}


def settings():
    return {**dotenv_values(BACKEND_DIR / ".env"), **os.environ}


def selected_backend(kind):
    if kind not in _ROLES:
        raise ValueError("Unknown persistence kind.")
    key = f"{kind.upper()}_DB_BACKEND"
    mode = (settings().get(key) or "sqlite").strip().lower()
    if mode not in {"sqlite", "postgresql"}:
        raise PersistenceDatabaseError(f"Invalid {key}.")
    return mode


def connection_options(kind):
    if kind not in _ROLES:
        raise ValueError("Unknown persistence kind.")
    config = settings()
    prefix = f"POSTGRES_{kind.upper()}"
    user = config.get(f"{prefix}_USER", _ROLES[kind])
    if user != _ROLES[kind] or user == config.get("POSTGRES_USER", "kairo_admin"):
        raise PersistenceDatabaseError(f"A dedicated {kind} writer role is required.")
    password = config.get(f"{prefix}_PASSWORD")
    if not password:
        raise PersistenceDatabaseError(f"{prefix}_PASSWORD is not configured.")
    try:
        port = int(config.get("POSTGRES_PORT", "5433"))
        if not 1 <= port <= 65535:
            raise ValueError
    except (ValueError, TypeError):
        raise PersistenceDatabaseError("Invalid PostgreSQL port.") from None

    return dict(
        host=config.get("POSTGRES_HOST", "127.0.0.1"),
        port=port,
        dbname=config.get("POSTGRES_DB", "kairo"),
        user=user,
        password=password,
        connect_timeout=5,
        application_name=user,
    )


@contextmanager
def postgres_connection(kind, *, read_only=False):
    """Commit on success, rollback on failure, close in either case."""
    import psycopg
    from psycopg.rows import dict_row

    try:
        with psycopg.connect(**connection_options(kind), row_factory=dict_row) as connection:
            if read_only:
                connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            connection.execute("SET LOCAL search_path TO pg_catalog, pg_temp")
            connection.execute("SET LOCAL statement_timeout TO '10s'")
            connection.execute("SET LOCAL lock_timeout TO '5s'")
            yield connection
    except psycopg.Error:
        raise PersistenceDatabaseError(f"PostgreSQL {kind} operation failed.") from None


def jsonb(value):
    """Adapt Python JSON data to a PostgreSQL JSONB parameter."""
    from psycopg.types.json import Jsonb
    return Jsonb(value)
