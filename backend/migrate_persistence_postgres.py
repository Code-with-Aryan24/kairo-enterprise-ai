
import argparse
import json
import sqlite3

from contextlib import closing
from datetime import datetime, timezone
from getpass import getpass
from pathlib import Path

import psycopg

from psycopg import sql
from psycopg.types.json import Jsonb


BACKEND_DIR = Path(__file__).resolve().parent
STORAGE_DIR = BACKEND_DIR / "storage"
BACKUP_DIR = STORAGE_DIR / "migration_backups"

TABLES = (
    (
        "chat_history.db",
        "chat",
        "chat_sessions",
        "id",
        (
            "id",
            "title",
            "document_id",
            "created_at",
            "updated_at",
        ),
        (),
    ),
    (
        "chat_history.db",
        "chat",
        "chat_messages",
        "id",
        (
            "id",
            "session_id",
            "role",
            "content",
            "document_id",
            "scope_label",
            "sources_json",
            "created_at",
            "execution_mode",
            "orchestration_json",
        ),
        ("sources_json", "orchestration_json"),
    ),
    (
        "telemetry.db",
        "telemetry",
        "execution_traces",
        "trace_id",
        (
            "trace_id",
            "created_at",
            "scope",
            "top_k",
            "outcome",
            "total_latency_ms",
            "timings_json",
            "counters_json",
            "error_type",
        ),
        ("timings_json", "counters_json"),
    ),
)


class MigrationError(RuntimeError):
    pass


def open_sqlite_readonly(path):

    if not path.is_file():
        raise MigrationError(
            f"Source database missing: {path.name}"
        )

    return sqlite3.connect(
        path.resolve().as_uri() + "?mode=ro",
        uri=True,
    )


def validate_sqlite(connection, filename):

    integrity = connection.execute(
        "PRAGMA integrity_check"
    ).fetchall()

    if integrity != [("ok",)]:
        raise MigrationError(
            f"Integrity check failed: {filename}"
        )

    violations = connection.execute(
        "PRAGMA foreign_key_check"
    ).fetchall()

    if violations:
        raise MigrationError(
            f"Foreign key violations: {filename}"
        )


def create_backups():

    timestamp = datetime.now(
        timezone.utc
    ).strftime("%Y%m%dT%H%M%S%fZ")

    destination = (
        BACKUP_DIR / f"persistence_{timestamp}"
    )

    destination.mkdir(
        parents=True,
        exist_ok=False,
    )

    for filename in (
        "chat_history.db",
        "telemetry.db",
    ):

        source_path = STORAGE_DIR / filename
        backup_path = destination / filename

        with closing(
            open_sqlite_readonly(source_path)
        ) as source:

            validate_sqlite(source, filename)

            with closing(
                sqlite3.connect(backup_path)
            ) as target:

                source.backup(target)

                validate_sqlite(target, filename)

        print(f"PASS | Backup created: {filename}")

    print(f"Backup directory: {destination}")

    return destination


def load_snapshot(directory):

    snapshot = {}

    for spec in TABLES:

        filename, schema, table, pk, columns, json_fields = spec

        with closing(
            open_sqlite_readonly(directory / filename)
        ) as connection:

            validate_sqlite(connection, filename)

            column_names = ", ".join(columns)

            rows = connection.execute(
                f"SELECT {column_names} "
                f"FROM {table} ORDER BY {pk}"
            ).fetchall()

        normalized = []

        for row in rows:

            record = dict(zip(columns, row))

            for field in json_fields:

                if record[field] is not None:
                    record[field] = json.loads(
                        record[field]
                    )

            normalized.append(record)

        snapshot[(schema, table)] = normalized

        print(
            f"Source | {schema}.{table}: "
            f"{len(normalized)} records"
        )

    return snapshot


def read_target(connection, spec):

    _, schema, table, pk, columns, _ = spec

    statement = sql.SQL(
        "SELECT {} FROM {}.{} ORDER BY {}"
    ).format(
        sql.SQL(", ").join(
            map(sql.Identifier, columns)
        ),
        sql.Identifier(schema),
        sql.Identifier(table),
        sql.Identifier(pk),
    )

    rows = connection.execute(
        statement
    ).fetchall()

    return [
        dict(zip(columns, row))
        for row in rows
    ]


def insert_records(connection, spec, records):

    _, schema, table, _, columns, json_fields = spec

    statement = sql.SQL(
        "INSERT INTO {}.{} ({}) VALUES ({})"
    ).format(
        sql.Identifier(schema),
        sql.Identifier(table),
        sql.SQL(", ").join(
            map(sql.Identifier, columns)
        ),
        sql.SQL(", ").join(
            sql.Placeholder()
            for _ in columns
        ),
    )

    values = []

    for record in records:

        row = []

        for column in columns:

            value = record[column]

            if (
                column in json_fields
                and value is not None
            ):
                value = Jsonb(value)

            row.append(value)

        values.append(tuple(row))

    if values:

        with connection.cursor() as cursor:
            cursor.executemany(statement, values)


def verify_target(connection, snapshot):

    total = 0

    for spec in TABLES:

        _, schema, table, pk, _, _ = spec

        expected = snapshot[(schema, table)]
        actual = read_target(connection, spec)

        expected_by_id = {
            record[pk]: record
            for record in expected
        }

        actual_by_id = {
            record[pk]: record
            for record in actual
        }

        if expected_by_id != actual_by_id:

            raise MigrationError(
                f"Record mismatch: {schema}.{table}"
            )

        total += len(actual)

        print(
            f"PASS | {schema}.{table} | "
            f"{len(actual)} records | Exact match"
        )

    orphan_count = connection.execute(
        """
        SELECT COUNT(*)
        FROM chat.chat_messages m
        LEFT JOIN chat.chat_sessions s
            ON s.id = m.session_id
        WHERE s.id IS NULL
        """
    ).fetchone()[0]

    if orphan_count:
        raise MigrationError(
            "Orphan chat messages detected."
        )

    print("PASS | Chat foreign key integrity")
    print(f"Total verified records: {total}")


def synchronize_message_sequence(connection):

    next_id = connection.execute(
        """
        SELECT COALESCE(MAX(id), 0) + 1
        FROM chat.chat_messages
        """
    ).fetchone()[0]

    connection.execute(
        sql.SQL(
            "ALTER TABLE chat.chat_messages "
            "ALTER COLUMN id RESTART WITH {}"
        ).format(sql.Literal(next_id))
    )

    print(
        f"PASS | Next message ID: {next_id}"
    )


def migrate(connection, snapshot, verify_only):

    if verify_only:

        connection.execute(
            "SET TRANSACTION READ ONLY"
        )

        verify_target(connection, snapshot)

        return

    connection.execute(
        """
        LOCK TABLE
            chat.chat_sessions,
            chat.chat_messages,
            telemetry.execution_traces
        IN ACCESS EXCLUSIVE MODE
        """
    )

    targets = {}

    for spec in TABLES:

        _, schema, table, _, _, _ = spec

        targets[(schema, table)] = read_target(
            connection, spec
        )

    if any(targets.values()):

        print(
            "Existing PostgreSQL records detected. "
            "Checking for an identical migration."
        )

        verify_target(connection, snapshot)

        print(
            "Existing migration matches. "
            "No records overwritten."
        )

        return

    for spec in TABLES:

        _, schema, table, _, _, _ = spec

        records = snapshot[(schema, table)]

        insert_records(
            connection,
            spec,
            records,
        )

        print(
            f"Migrated | {schema}.{table}: "
            f"{len(records)} records"
        )

    verify_target(connection, snapshot)

    synchronize_message_sequence(connection)


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--verify-only",
        action="store_true",
    )

    args = parser.parse_args()

    try:

        directory = (
            STORAGE_DIR
            if args.verify_only
            else create_backups()
        )

        snapshot = load_snapshot(directory)

        password = getpass(
            "PostgreSQL admin password: "
        )

        with psycopg.connect(
            host="127.0.0.1",
            port=5433,
            dbname="kairo",
            user="kairo_admin",
            password=password,
            connect_timeout=10,
        ) as connection:

            migrate(
                connection,
                snapshot,
                args.verify_only,
            )

        if args.verify_only:
            print("\nVERIFICATION PASSED")
        else:
            print("\nMIGRATION SUCCESSFUL")

        print(
            "Original SQLite databases preserved."
        )

        print(
            "No runtime cutover performed."
        )

        return 0

    except Exception as exc:

        print(
            f"\nFAILED | {type(exc).__name__}"
        )

        if isinstance(exc, MigrationError):
            print(str(exc))

        elif isinstance(exc, psycopg.Error):
            print(f"SQLSTATE: {exc.sqlstate}")
            print(
                "Check PostgreSQL connectivity, "
                "credentials and schema."
            )

        else:
            print(str(exc))

        print(
            "No runtime cutover performed."
        )

        return 1


if __name__ == "__main__":
    raise SystemExit(main())
