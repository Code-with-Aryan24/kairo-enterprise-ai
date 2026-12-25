"""Offline migration safety tests; no running PostgreSQL required."""
import sqlite3
from contextlib import closing
from datetime import date

import pytest

from app.database import enterprise_db
from migrate_enterprise_postgres import (
    MigrationError, TABLES, compare_rows, create_backup, read_snapshot,
    normalize_record,
)


@pytest.fixture
def source(tmp_path, monkeypatch):
    path = tmp_path / "enterprise.db"
    monkeypatch.setattr(enterprise_db, "DB_PATH", path)
    enterprise_db.initialize_database()
    return path


def test_source_counts(source):
    snapshot = read_snapshot(source)
    assert [len(snapshot[name]) for name in TABLES] == [4, 6, 12, 6, 6, 5]


def test_dates_normalized(source):
    snapshot = read_snapshot(source)
    assert all(type(row[-1]) is date for row in snapshot["expense_claims"])


def test_backup_snapshot_preserves_original(source, tmp_path):
    backup = create_backup(source, tmp_path / "backups")
    assert read_snapshot(backup) == read_snapshot(source)
    with closing(sqlite3.connect(source)) as conn, conn:
        conn.execute("UPDATE employees SET designation = 'New' WHERE employee_id = 'EMP-1001'")
    assert read_snapshot(backup) != read_snapshot(source)


def test_backup_unique(source, tmp_path):
    assert create_backup(source, tmp_path) != create_backup(source, tmp_path)


def test_missing_source_does_not_create_file(tmp_path):
    missing = tmp_path / "missing.db"
    with pytest.raises(sqlite3.OperationalError):
        read_snapshot(missing)
    assert not missing.exists()


def test_failed_backup_does_not_leave_partial_copy(tmp_path):
    backups = tmp_path / "backups"
    with pytest.raises(sqlite3.OperationalError):
        create_backup(tmp_path / "missing.db", backups)
    assert not list(backups.iterdir())


def test_invalid_foreign_key_rejected(source):
    with closing(sqlite3.connect(source)) as conn, conn:
        conn.execute("UPDATE employees SET department_id='MISSING' WHERE employee_id='EMP-1001'")
    with pytest.raises(MigrationError, match="foreign key"):
        read_snapshot(source)


def test_unexpected_table_rejected(source):
    with closing(sqlite3.connect(source)) as conn, conn:
        conn.execute("CREATE TABLE extra (id INTEGER)")
    with pytest.raises(MigrationError, match="tables"):
        read_snapshot(source)


def test_same_count_changed_data_rejected():
    with pytest.raises(MigrationError, match="Record mismatch"):
        compare_rows([("EMP-1001", "A")], [("EMP-1001", "B")], "employees")


def test_order_independent_comparison():
    compare_rows([("a", 1), ("b", 2)], [("b", 2), ("a", 1)], "example")


def test_duplicate_row_rejected():
    with pytest.raises(MigrationError):
        compare_rows([("a", 1), ("a", 1)], [("a", 1)], "example")


def test_invalid_date_rejected():
    with pytest.raises(ValueError):
        normalize_record(("created_at",), ("2026-02-30",))


def test_noncanonical_date_rejected():
    with pytest.raises(MigrationError):
        normalize_record(("created_at",), ("20261201",))


def test_noninteger_amount_rejected():
    with pytest.raises(MigrationError):
        normalize_record(("amount_paise",), (1.5,))
