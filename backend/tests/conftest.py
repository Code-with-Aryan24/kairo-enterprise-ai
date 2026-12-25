import pytest

from app.services import chat_service, telemetry_service


@pytest.fixture(autouse=True)
def isolate_database_backends(monkeypatch):
    monkeypatch.setenv("CHAT_DB_BACKEND", "sqlite")
    monkeypatch.setenv("TELEMETRY_DB_BACKEND", "sqlite")
    monkeypatch.setenv(
        "ENTERPRISE_DB_BACKEND",
        "sqlite",
    )

    monkeypatch.setenv(
        "KNOWLEDGE_RETRIEVAL_BACKEND",
        "json",
    )

    monkeypatch.setenv(
        "KNOWLEDGE_STORAGE_BACKEND",
        "json",
    )


@pytest.fixture(autouse=True)
def isolate_telemetry_database(tmp_path, monkeypatch):
    monkeypatch.setattr(
        telemetry_service,
        "DB_PATH",
        tmp_path / "telemetry_test.db",
    )


@pytest.fixture(autouse=True)
def isolate_chat_database(tmp_path, monkeypatch):
    monkeypatch.setattr(
        chat_service, "DB_PATH", tmp_path / "chat_history_test.db",
    )
