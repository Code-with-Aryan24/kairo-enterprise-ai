"""Explicit, read-only backend selection for NovaTech business queries.

SQLite stays available for regression tests and manual rollback.
PostgreSQL failures never trigger a silent SQLite lookup.
"""
import os
from contextlib import contextmanager
from datetime import date
from decimal import Decimal

from dotenv import dotenv_values

from app.database import enterprise_db
from app.database.postgres_db import BACKEND_DIR

TABLES = (
    "departments", "employees", "leave_balances", "expense_claims",
    "support_tickets", "purchase_orders",
)


class EnterpriseDatabaseError(RuntimeError):
    """Sanitized enterprise database or configuration failure."""


def settings():
    return {**dotenv_values(BACKEND_DIR / ".env"), **os.environ}


def selected_backend():
    mode = (settings().get("ENTERPRISE_DB_BACKEND") or "sqlite").strip().lower()
    if mode not in {"sqlite", "postgresql"}:
        raise EnterpriseDatabaseError("Invalid ENTERPRISE_DB_BACKEND.")
    return mode


def reader_options():
    config = settings()
    password = config.get("POSTGRES_APP_PASSWORD")
    user = config.get("POSTGRES_APP_USER", "kairo_enterprise_reader")
    if not password:
        raise EnterpriseDatabaseError("POSTGRES_APP_PASSWORD is not configured.")
    if user != "kairo_enterprise_reader" or user == config.get("POSTGRES_USER", "kairo_admin"):
        raise EnterpriseDatabaseError("A dedicated enterprise reader role is required.")
    try:
        port = int(config.get("POSTGRES_PORT", "5433"))
        if not 1 <= port <= 65535:
            raise ValueError
    except (TypeError, ValueError):
        raise EnterpriseDatabaseError("Invalid PostgreSQL port.") from None
    return dict(
        host=config.get("POSTGRES_HOST", "127.0.0.1"),
        port=port,
        dbname=config.get("POSTGRES_DB", "kairo"),
        user=user,
        password=password,
        connect_timeout=5,
        application_name="kairo_enterprise_reader",
    )


@contextmanager
def postgres_reader():
    import psycopg
    from psycopg.rows import dict_row

    try:
        with psycopg.connect(**reader_options(), row_factory=dict_row) as connection:
            connection.execute("SET TRANSACTION READ ONLY")
            connection.execute("SET LOCAL search_path TO pg_catalog, enterprise, pg_temp")
            connection.execute("SET LOCAL statement_timeout TO '10s'")
            yield connection
    except psycopg.Error:
        # Do not expose provider connection details or SQL values.
        raise EnterpriseDatabaseError("PostgreSQL business lookup failed.") from None


def normalize_record(row):
    """Preserve the SQLite/API contract: dates are ISO strings, paise integers."""
    if row is None:
        return None
    result = dict(row)
    for name, value in result.items():
        if isinstance(value, date):
            result[name] = value.isoformat()
        elif isinstance(value, Decimal):
            # SUM(bigint) returns numeric in PostgreSQL.
            if not value.is_finite() or value != value.to_integral_value():
                raise EnterpriseDatabaseError("Unexpected non-integer business aggregate.")
            result[name] = int(value)
    return result


def fetch(sql, parameters=(), *, one=False):
    """Only called with predefined SELECT statements, never user-generated SQL."""
    mode = selected_backend()
    if mode == "postgresql":
        # The existing business SQL has only parameter-marker question marks.
        # User values are passed independently to the driver.
        manager = postgres_reader
        sql = sql.replace("?", "%s")
    else:
        manager = enterprise_db.get_connection
    with manager() as connection:
        cursor = connection.execute(sql, parameters)
        if one:
            return normalize_record(cursor.fetchone())
        return [normalize_record(row) for row in cursor.fetchall()]


def get_database_summary():
    if selected_backend() == "sqlite":
        return enterprise_db.get_database_summary()
    with postgres_reader() as connection:
        return {
            table: connection.execute(
                f"SELECT COUNT(*) AS count FROM enterprise.{table}"
            ).fetchone()["count"]
            for table in TABLES
        }


def database_provenance():
    if selected_backend() == "sqlite":
        # Preserve the existing SQLite provenance contract.
        return {"database": "enterprise.db"}
    name = settings().get("POSTGRES_DB", "kairo")
    return {"database": f"{name}.enterprise", "database_engine": "postgresql"}
