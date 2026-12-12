
import pytest

from app.services import telemetry_service


@pytest.fixture(autouse=True)
def isolate_telemetry_database(tmp_path, monkeypatch):
    """
    Keep automated test telemetry separate from
    the actual KAIRO workspace database.
    """

    test_database = tmp_path / "telemetry.db"

    monkeypatch.setattr(
        telemetry_service,
        "DB_PATH",
        test_database,
    )
