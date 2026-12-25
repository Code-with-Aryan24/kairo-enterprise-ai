import json
import logging
import math
import sqlite3

from contextlib import contextmanager, closing
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from app.database import persistence_runtime as runtime


logger = logging.getLogger(__name__)

DB_PATH = Path("storage/telemetry.db")




ALLOWED_STAGES = {
    "retrieval",
    "generation",
    "citation_validation",
    "persistence",
    "orchestration",
    "evidence_consolidation",

    # Sprint 8: Enterprise execution
    "tool_planning",
    "tool_execution",
    "business_response",
    "sap_tool_execution",
    "local_tool_execution",
}


ALLOWED_COUNTERS = {
    "retrieval_calls",
    "subqueries",
    "scored_candidates",
    "threshold_candidates",
    "retrieved_chunks",
    "employment_fallbacks",
    "adjacent_expansions",
    "api_attempts",
    "api_retries",
    "answer_attempts",
    "generated_claims",
    "accepted_claims",
    "rejected_claims",
    "selected_agents",
    "executed_agents",
    "agent_fallbacks",
    "duplicate_chunks_removed",
    "consolidated_chunks",
    "multi_agent_requests",
    "standard_requests",

    # Sprint 8: Enterprise execution
    "business_requests",
    "mixed_requests",
    "business_requests_rejected",
    "planned_tool_calls",
    "executed_tool_calls",
    "successful_tool_calls",
    "failed_tool_calls",
    "sap_tool_calls",
    "sap_successful_tool_calls",
    "sap_failed_tool_calls",
    "sap_timed_tool_calls",
    "local_tool_calls",
    "local_successful_tool_calls",
    "local_failed_tool_calls",
    "local_timed_tool_calls",
}


ALLOWED_OUTCOMES = {
    "completed",
    "grounded_answer",
    "no_context",
    "insufficient_evidence",
    "generation_unavailable",
    "generation_incomplete",
    "request_rejected",
    "error",

    # Sprint 8: Enterprise execution
    "partial_enterprise_answer",
    "business_unavailable",
}



@dataclass
class ExecutionTrace:
    trace_id: str
    created_at: str
    scope: str
    top_k: int

    started_at: float = field(
        default_factory=perf_counter
    )

    outcome: str = "completed"

    timings: dict = field(default_factory=dict)
    counters: dict = field(default_factory=dict)

    error_type: str | None = None


_current_trace: ContextVar[ExecutionTrace | None] = (
    ContextVar("kairo_execution_trace", default=None)
)


def initialize_database():
    if runtime.selected_backend("telemetry") == "postgresql":
        with runtime.postgres_connection("telemetry", read_only=True) as connection:
            connection.execute("SELECT 1 FROM telemetry.execution_traces LIMIT 0")
        return

    DB_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with closing(
        sqlite3.connect(DB_PATH, timeout=5)
    ) as connection:

        with connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS execution_traces (
                    trace_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    top_k INTEGER NOT NULL,
                    outcome TEXT NOT NULL,
                    total_latency_ms REAL NOT NULL,
                    timings_json TEXT NOT NULL,
                    counters_json TEXT NOT NULL,
                    error_type TEXT
                )
                """
            )

            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS
                idx_execution_traces_created_at
                ON execution_traces(created_at)
                """
            )


def get_current_trace():
    return _current_trace.get()


def increment_counter(name: str, amount: int = 1):
    trace = get_current_trace()

    if trace is None:
        return

    if name not in ALLOWED_COUNTERS:
        return

    if type(amount) is not int or amount < 0:
        return

    trace.counters[name] = (
        trace.counters.get(name, 0) + amount
    )


def record_business_tool_execution(source_system, status, execution_time_ms):
    """Record a classified tool invocation, not a provider HTTP request."""
    trace = get_current_trace()
    prefix = {"sap_sandbox": "sap", "local": "local"}.get(source_system)

    if trace is None or prefix is None:
        return

    increment_counter(f"{prefix}_tool_calls")
    outcome = "successful" if status == "success" else "failed"
    increment_counter(f"{prefix}_{outcome}_tool_calls")

    if (
        type(execution_time_ms) in (int, float)
        and math.isfinite(execution_time_ms)
        and execution_time_ms >= 0
    ):
        increment_counter(f"{prefix}_timed_tool_calls")
        stage = f"{prefix}_tool_execution"
        trace.timings[stage] = trace.timings.get(stage, 0.0) + execution_time_ms


def set_outcome(outcome: str):
    trace = get_current_trace()

    if trace is None:
        return

    if outcome in ALLOWED_OUTCOMES:
        trace.outcome = outcome


@contextmanager
def measure_stage(name: str):
    trace = get_current_trace()

    if trace is None or name not in ALLOWED_STAGES:
        yield
        return

    started_at = perf_counter()

    try:
        yield

    finally:
        elapsed_ms = (
            perf_counter() - started_at
        ) * 1000

        trace.timings[name] = (
            trace.timings.get(name, 0.0)
            + elapsed_ms
        )


def save_trace(trace: ExecutionTrace):
    total_latency_ms = round(
        (perf_counter() - trace.started_at) * 1000,
        3,
    )

    timings = {
        name: round(value, 3)
        for name, value in trace.timings.items()
    }

    if runtime.selected_backend("telemetry") == "postgresql":
        with runtime.postgres_connection("telemetry") as connection:
            connection.execute(
                """
                INSERT INTO telemetry.execution_traces (
                    trace_id, created_at, scope, top_k, outcome,
                    total_latency_ms, timings_json, counters_json, error_type
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    trace.trace_id, trace.created_at, trace.scope, trace.top_k,
                    trace.outcome, total_latency_ms, runtime.jsonb(timings),
                    runtime.jsonb(trace.counters), trace.error_type,
                ),
            )
        return

    initialize_database()

    with closing(
        sqlite3.connect(DB_PATH, timeout=5)
    ) as connection:

        with connection:
            connection.execute(
                """
                INSERT INTO execution_traces (
                    trace_id,
                    created_at,
                    scope,
                    top_k,
                    outcome,
                    total_latency_ms,
                    timings_json,
                    counters_json,
                    error_type
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    trace.trace_id,
                    trace.created_at,
                    trace.scope,
                    trace.top_k,
                    trace.outcome,
                    total_latency_ms,
                    json.dumps(timings),
                    json.dumps(trace.counters),
                    trace.error_type,
                ),
            )


@contextmanager
def execution_trace(
    document_scoped: bool = False,
    top_k: int = 3,
):
    trace = ExecutionTrace(
        trace_id=str(uuid4()),
        created_at=datetime.now(
            timezone.utc
        ).isoformat(),
        scope=(
            "document"
            if document_scoped
            else "global"
        ),
        top_k=top_k,
    )

    token = _current_trace.set(trace)

    try:
        yield trace

    except Exception as exc:
        if trace.outcome != "request_rejected":
            trace.outcome = "error"

        trace.error_type = type(exc).__name__

        raise

    finally:
        try:
            save_trace(trace)

        except Exception as exc:
            # Telemetry failure must not prevent
            # the primary chat operation.
            logger.warning(
                "Telemetry persistence failed: %s",
                type(exc).__name__,
            )

        finally:
            _current_trace.reset(token)
