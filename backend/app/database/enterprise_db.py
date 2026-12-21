
import sqlite3

from contextlib import contextmanager
from pathlib import Path


DATABASE_DIR = Path(__file__).resolve().parent
BACKEND_DIR = DATABASE_DIR.parents[1]

DB_PATH = BACKEND_DIR / "storage" / "enterprise.db"

SCHEMA_PATH = DATABASE_DIR / "schema.sql"
SEED_PATH = DATABASE_DIR / "seed_data.sql"


@contextmanager
def get_connection():
    """Provide a managed enterprise database connection."""

    DB_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    connection = sqlite3.connect(
        str(DB_PATH),
        timeout=10,
    )

    connection.row_factory = sqlite3.Row

    try:
        connection.execute("PRAGMA foreign_keys = ON")

        yield connection

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def initialize_database():
    """Initialize schema and synthetic records atomically."""

    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    seed_data = SEED_PATH.read_text(encoding="utf-8")

    with get_connection() as connection:

        connection.executescript(
            "BEGIN IMMEDIATE;\n"
            + schema
            + "\n"
            + seed_data
            + "\nCOMMIT;"
        )


def get_database_summary():
    """Return record counts for the enterprise tables."""

    tables = (
        "departments",
        "employees",
        "leave_balances",
        "expense_claims",
        "support_tickets",
        "purchase_orders",
    )

    summary = {}

    with get_connection() as connection:

        for table in tables:

            count = connection.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

            summary[table] = count

    return summary


if __name__ == "__main__":

    initialize_database()

    print("=" * 55)
    print("KAIRO - NovaTech Enterprise Database")
    print("=" * 55)

    print(f"Database: {DB_PATH}")

    summary = get_database_summary()

    for table, count in summary.items():
        print(f"{table}: {count}")

    print("-" * 55)
    print(f"Total records: {sum(summary.values())}")
    print("Enterprise database initialized successfully.")
