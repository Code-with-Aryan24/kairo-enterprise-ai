"""Copy the existing NovaTech SQLite records to a new PostgreSQL schema.

Run from backend with applications stopped. No SQLite writes, no reseeding,
no overwriting a pre-existing PostgreSQL schema. Verification happens in the
same PostgreSQL transaction as the import.
"""
import argparse
import sqlite3
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.database.postgres_db import get_admin_connection

BACKEND_DIR = Path(__file__).resolve().parent
SOURCE = BACKEND_DIR / "storage" / "enterprise.db"
BACKUPS = BACKEND_DIR / "storage" / "migration_backups"
SCHEMA = BACKEND_DIR / "app" / "database" / "postgres_schema.sql"

# Parent tables first; foreign keys are enforced throughout the migration.
TABLES = {
    "departments": ("department_id", "name"),
    "employees": ("employee_id", "department_id", "name", "designation", "employment_status"),
    "leave_balances": ("balance_id", "employee_id", "leave_type", "year", "allocated_days", "used_days"),
    "expense_claims": ("claim_id", "employee_id", "amount_paise", "category", "status", "submitted_at"),
    "support_tickets": ("ticket_id", "employee_id", "subject", "priority", "status", "created_at"),
    "purchase_orders": ("order_id", "department_id", "supplier", "amount_paise", "status", "created_at"),
}
DATE_COLUMNS = {"submitted_at", "created_at"}
INTEGER_COLUMNS = {"year", "allocated_days", "used_days", "amount_paise"}


class MigrationError(RuntimeError):
    pass


def open_source(path):
    # mode=ro also prevents accidentally creating a missing SQLite file.
    return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=10)


def create_backup(source, directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = directory / f"enterprise_pre_postgres_{stamp}_{uuid4().hex[:8]}.db"
    # Exclusive creation even in the very unlikely event of a name collision.
    backup.touch(exist_ok=False)
    try:
        with closing(open_source(source)) as src, closing(sqlite3.connect(backup)) as dst:
            src.backup(dst)
    except BaseException:
        backup.unlink(missing_ok=True)
        raise
    return backup


def normalize_record(columns, row):
    result = []
    for column, value in zip(columns, row, strict=True):
        if column in DATE_COLUMNS:
            if type(value) is date:
                pass
            elif isinstance(value, str):
                parsed = date.fromisoformat(value)
                if parsed.isoformat() != value:
                    raise MigrationError(f"Noncanonical date in {column}.")
                value = parsed
            else:
                raise MigrationError(f"Invalid date type in {column}.")
        elif column in INTEGER_COLUMNS:
            if type(value) is not int:
                raise MigrationError(f"Expected integer in {column}.")
        elif not isinstance(value, str):
            raise MigrationError(f"Expected text in {column}.")
        result.append(value)
    return tuple(result)


def read_snapshot(path):
    rows = {}
    with closing(open_source(path)) as connection:
        connection.execute("BEGIN")
        if connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise MigrationError("SQLite integrity check failed.")
        if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise MigrationError("SQLite foreign key violations detected.")
        actual_tables = {
            row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        }
        if actual_tables != set(TABLES):
            raise MigrationError("Unexpected or missing SQLite tables. Review schema before migration.")
        for table, columns in TABLES.items():
            # All identifiers come exclusively from the fixed schema above.
            actual_columns = tuple(row[1] for row in connection.execute(f"PRAGMA table_info({table})"))
            if actual_columns != columns:
                raise MigrationError(f"SQLite schema mismatch: {table}.")
            records = connection.execute(f"SELECT {', '.join(columns)} FROM {table}").fetchall()
            rows[table] = [normalize_record(columns, row) for row in records]
    return rows


def compare_rows(expected, actual, table):
    expected_map = {row[0]: row for row in expected}
    actual_map = {row[0]: row for row in actual}
    if (len(expected_map) != len(expected) or len(actual_map) != len(actual)
            or expected_map != actual_map):
        raise MigrationError(f"Record mismatch in {table}; migration not accepted.")


def verify_target(connection, snapshot):
    actual_tables = {row[0] for row in connection.execute(
        "SELECT tablename FROM pg_catalog.pg_tables WHERE schemaname = %s",
        ("enterprise",),
    ).fetchall()}
    if actual_tables != set(TABLES):
        raise MigrationError("PostgreSQL enterprise table set does not match.")
    for table, columns in TABLES.items():
        actual_columns = tuple(row[0] for row in connection.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = %s AND table_name = %s ORDER BY ordinal_position",
            ("enterprise", table),
        ).fetchall())
        if actual_columns != columns:
            raise MigrationError(f"PostgreSQL schema mismatch: {table}.")
        records = connection.execute(
            f"SELECT {', '.join(columns)} FROM enterprise.{table}"
        ).fetchall()
        actual = [normalize_record(columns, row) for row in records]
        compare_rows(snapshot[table], actual, table)
        print(f"PASS | {table:<18} | {len(actual)} records | Exact match")


def migrate(snapshot, verify_only=False):
    with get_admin_connection() as connection:
        if verify_only:
            # All comparison queries see one consistent target snapshot.
            connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        else:
            connection.execute("SET LOCAL lock_timeout = '5s'")
        exists = connection.execute(
            "SELECT EXISTS (SELECT 1 FROM pg_catalog.pg_namespace WHERE nspname = %s)",
            ("enterprise",),
        ).fetchone()[0]
        if verify_only:
            if not exists:
                raise MigrationError("PostgreSQL enterprise schema has not been created.")
        else:
            if exists:
                raise MigrationError("Target schema already exists. Use --verify-only; no data overwritten.")
            connection.execute("CREATE SCHEMA enterprise")
            connection.execute(SCHEMA.read_text(encoding="utf-8"))
            with connection.cursor() as cursor:
                for table, columns in TABLES.items():
                    placeholders = ", ".join(["%s"] * len(columns))
                    cursor.executemany(
                        f"INSERT INTO enterprise.{table} ({', '.join(columns)}) VALUES ({placeholders})",
                        snapshot[table],
                    )
        verify_target(connection, snapshot)
    # At this point the managed transaction has committed successfully.


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true", help="Compare SQLite and PostgreSQL without writes.")
    args = parser.parse_args()
    try:
        if args.verify_only:
            snapshot = read_snapshot(SOURCE)
        else:
            backup = create_backup(SOURCE, BACKUPS)
            print(f"SQLite backup: {backup}")
            snapshot = read_snapshot(backup)
        print("SQLite integrity and foreign keys: PASS")
        migrate(snapshot, verify_only=args.verify_only)
    except Exception as exc:
        # Avoid leaking connection credentials or record contents in provider errors.
        print(f"FAILED | {type(exc).__name__}")
        if isinstance(exc, MigrationError):
            print(str(exc))
        print("No cutover performed. Keep SQLite active and inspect the failure.")
        return 1
    print("-" * 62)
    print(f"Total verified records: {sum(map(len, snapshot.values()))}")
    print("VERIFICATION PASSED" if args.verify_only else "MIGRATION COMMITTED SUCCESSFULLY")
    print("Existing KAIRO backend still uses SQLite.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
