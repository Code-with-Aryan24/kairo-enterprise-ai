"""PostgreSQL administrative connection for the staged migration.

No connection is opened on import. The production application still uses SQLite.
"""
import os
from contextlib import contextmanager
from pathlib import Path

from dotenv import dotenv_values

BACKEND_DIR = Path(__file__).resolve().parents[2]


def connection_options():
    config = {**dotenv_values(BACKEND_DIR / ".env"), **os.environ}
    password = config.get("POSTGRES_PASSWORD")
    if not password:
        raise ValueError("POSTGRES_PASSWORD is not configured.")
    port = int(config.get("POSTGRES_PORT", "5433"))
    if not 1 <= port <= 65535:
        raise ValueError("POSTGRES_PORT is out of range.")
    return {
        "host": config.get("POSTGRES_HOST", "127.0.0.1"),
        "port": port,
        "dbname": config.get("POSTGRES_DB", "kairo"),
        "user": config.get("POSTGRES_USER", "kairo_admin"),
        "password": password,
        "connect_timeout": 5,
        "application_name": "kairo_enterprise_migration",
    }


@contextmanager
def get_admin_connection():
    """Commit on success; roll back on error; always close the connection."""
    import psycopg

    with psycopg.connect(**connection_options()) as connection:
        yield connection
