
import json
import sqlite3

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest

from app.services import telemetry_service as telemetry


@pytest.fixture(autouse=True)
def temporary_database(tmp_path, monkeypatch):
    database = tmp_path / "telemetry.db"

    monkeypatch.setattr(
        telemetry,
        "DB_PATH",
        database,
    )

    return database


def read_traces():
    with closing(
        sqlite3.connect(telemetry.DB_PATH)
    ) as connection:

        connection.row_factory = sqlite3.Row

        rows = connection.execute(
            "SELECT * FROM execution_traces"
        ).fetchall()

        return [dict(row) for row in rows]


def test_trace_persistence():
    with telemetry.execution_trace() as trace:
        trace_id = trace.trace_id

    rows = read_traces()

    assert len(rows) == 1
    assert rows[0]["trace_id"] == trace_id
    assert rows[0]["outcome"] == "completed"
    assert rows[0]["total_latency_ms"] >= 0


def test_scope_and_top_k():
    with telemetry.execution_trace(
        document_scoped=True,
        top_k=5,
    ):
        pass

    row = read_traces()[0]

    assert row["scope"] == "document"
    assert row["top_k"] == 5


def test_stage_timing():
    with telemetry.execution_trace():
        with telemetry.measure_stage("retrieval"):
            pass

    timings = json.loads(
        read_traces()[0]["timings_json"]
    )

    assert "retrieval" in timings
    assert timings["retrieval"] >= 0


def test_counter_accumulation():
    with telemetry.execution_trace():
        telemetry.increment_counter("api_attempts")
        telemetry.increment_counter("api_attempts")
        telemetry.increment_counter(
            "retrieved_chunks", 3
        )

    counters = json.loads(
        read_traces()[0]["counters_json"]
    )

    assert counters["api_attempts"] == 2
    assert counters["retrieved_chunks"] == 3


def test_outcome_classification():
    with telemetry.execution_trace():
        telemetry.set_outcome("no_context")

    assert read_traces()[0]["outcome"] == "no_context"


def test_error_trace_persistence():
    with pytest.raises(ValueError):
        with telemetry.execution_trace():
            raise ValueError("Sensitive error message")

    row = read_traces()[0]

    assert row["outcome"] == "error"
    assert row["error_type"] == "ValueError"
    assert "Sensitive error message" not in str(row)


def test_context_cleanup():
    assert telemetry.get_current_trace() is None

    with telemetry.execution_trace():
        assert telemetry.get_current_trace() is not None

    assert telemetry.get_current_trace() is None


def test_operations_without_active_trace():
    telemetry.increment_counter("api_attempts")
    telemetry.set_outcome("grounded_answer")

    with telemetry.measure_stage("retrieval"):
        pass

    assert telemetry.get_current_trace() is None
    assert not telemetry.DB_PATH.exists()


def test_unsupported_metrics_are_ignored():
    with telemetry.execution_trace():
        telemetry.increment_counter("private_query")
        telemetry.increment_counter("api_attempts", -1)

        with telemetry.measure_stage("private_content"):
            pass

        telemetry.set_outcome("unknown_outcome")

    row = read_traces()[0]

    assert json.loads(row["counters_json"]) == {}
    assert json.loads(row["timings_json"]) == {}
    assert row["outcome"] == "completed"


def test_telemetry_failure_does_not_break_execution(
    monkeypatch,
):
    def failing_save(trace):
        raise sqlite3.OperationalError(
            "Database unavailable"
        )

    monkeypatch.setattr(
        telemetry,
        "save_trace",
        failing_save,
    )

    with telemetry.execution_trace():
        result = "Primary operation completed"

    assert result == "Primary operation completed"
    assert telemetry.get_current_trace() is None


def test_concurrent_trace_isolation():
    telemetry.initialize_database()

    def execute(count):
        with telemetry.execution_trace() as trace:
            telemetry.increment_counter(
                "api_attempts", count
            )
            return trace.trace_id

    with ThreadPoolExecutor(max_workers=2) as executor:
        trace_ids = list(
            executor.map(execute, [1, 3])
        )

    rows = read_traces()

    assert len(set(trace_ids)) == 2
    assert len(rows) == 2

    counts = sorted(
        json.loads(row["counters_json"])["api_attempts"]
        for row in rows
    )

    assert counts == [1, 3]
