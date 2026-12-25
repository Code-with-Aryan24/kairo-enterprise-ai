"""Offline backend dispatch tests. No live PostgreSQL connection needed."""
from contextlib import contextmanager
from datetime import date
from decimal import Decimal

import pytest

from app.database import enterprise_runtime as runtime
from app.database import enterprise_db


@pytest.fixture(autouse=True)
def isolated_settings(monkeypatch):
    config = {}
    monkeypatch.setattr(runtime, "settings", lambda: config)
    return config


def test_default_sqlite():
    assert runtime.selected_backend() == "sqlite"
    assert runtime.database_provenance() == {"database": "enterprise.db"}


def test_postgres_selection(isolated_settings):
    isolated_settings["ENTERPRISE_DB_BACKEND"] = " PostgreSQL "
    assert runtime.selected_backend() == "postgresql"
    assert runtime.database_provenance() == {
        "database": "kairo.enterprise", "database_engine": "postgresql"
    }


def test_invalid_backend(isolated_settings):
    isolated_settings["ENTERPRISE_DB_BACKEND"] = "unknown"
    with pytest.raises(runtime.EnterpriseDatabaseError):
        runtime.selected_backend()


def test_admin_password_not_used(isolated_settings):
    isolated_settings["POSTGRES_PASSWORD"] = "admin-secret"
    with pytest.raises(runtime.EnterpriseDatabaseError):
        runtime.reader_options()


def test_admin_user_rejected(isolated_settings):
    isolated_settings.update(POSTGRES_APP_USER="kairo_admin", POSTGRES_APP_PASSWORD="dummy")
    with pytest.raises(runtime.EnterpriseDatabaseError):
        runtime.reader_options()


def test_reader_role_options(isolated_settings):
    isolated_settings["POSTGRES_APP_PASSWORD"] = "dummy"
    options = runtime.reader_options()
    assert options["user"] == "kairo_enterprise_reader"
    assert options["port"] == 5433


def test_date_and_numeric_normalization():
    result = runtime.normalize_record({"created_at": date(2026, 12, 1), "amount_paise": Decimal("450000")})
    assert result == {"created_at": "2026-12-01", "amount_paise": 450000}
    assert type(result["amount_paise"]) is int


def test_fractional_amount_rejected():
    with pytest.raises(runtime.EnterpriseDatabaseError):
        runtime.normalize_record({"amount_paise": Decimal("1.5")})


def test_postgres_parameter_binding(monkeypatch, isolated_settings):
    isolated_settings["ENTERPRISE_DB_BACKEND"] = "postgresql"

    class FakeConnection:
        def execute(self, sql, parameters):
            assert sql == "SELECT name FROM employees WHERE employee_id = %s"
            assert parameters == ("x' OR 1=1 --",)
            return self

        def fetchone(self):
            return None

    @contextmanager
    def fake_reader():
        yield FakeConnection()

    monkeypatch.setattr(runtime, "postgres_reader", fake_reader)
    assert runtime.fetch("SELECT name FROM employees WHERE employee_id = ?", ("x' OR 1=1 --",), one=True) is None


def test_no_automatic_sqlite_fallback(monkeypatch, isolated_settings):
    isolated_settings["ENTERPRISE_DB_BACKEND"] = "postgresql"

    @contextmanager
    def failing_reader():
        raise runtime.EnterpriseDatabaseError("Unavailable")
        yield

    def unexpected_sqlite():
        pytest.fail("Unexpected SQLite fallback")

    monkeypatch.setattr(runtime, "postgres_reader", failing_reader)
    monkeypatch.setattr(enterprise_db, "get_connection", unexpected_sqlite)
    with pytest.raises(runtime.EnterpriseDatabaseError):
        runtime.fetch("SELECT name FROM employees")


def test_sqlite_reads_preserved(monkeypatch, tmp_path):
    monkeypatch.setattr(enterprise_db, "DB_PATH", tmp_path / "enterprise.db")
    enterprise_db.initialize_database()
    assert runtime.fetch("SELECT name FROM employees WHERE employee_id = ?", ("EMP-1001",), one=True) == {"name": "Aditi Sharma"}
