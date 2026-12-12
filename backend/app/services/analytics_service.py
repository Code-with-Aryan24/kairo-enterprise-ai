
import json
import sqlite3

from contextlib import closing

from app.services import telemetry_service
import os
from dotenv import load_dotenv


# Start of verified, fully instrumented live executions.
load_dotenv()

BASELINE_START = os.getenv(
    "KAIRO_ANALYTICS_BASELINE_START",
    "",
).strip()


STAGES = (
    "retrieval",
    "generation",
    "citation_validation",
    "persistence",
)


def get_execution_traces():
    if not telemetry_service.DB_PATH.exists():
        return []

    with closing(
        sqlite3.connect(
            telemetry_service.DB_PATH,
            timeout=5,
        )
    ) as connection:

        connection.row_factory = sqlite3.Row

        rows = connection.execute(
            """
            SELECT *
            FROM execution_traces
            WHERE created_at >= ?
            ORDER BY created_at DESC
            """,
            (BASELINE_START,),
        ).fetchall()

    traces = []

    for row in rows:
        trace = dict(row)

        trace["timings"] = json.loads(
            trace.pop("timings_json")
        )

        trace["counters"] = json.loads(
            trace.pop("counters_json")
        )

        traces.append(trace)

    return traces


def get_analytics_summary():
    traces = get_execution_traces()

    total = len(traces)

    outcomes = {}

    for trace in traces:
        outcome = trace["outcome"]

        outcomes[outcome] = (
            outcomes.get(outcome, 0) + 1
        )

    def counter_total(name):
        return sum(
            trace["counters"].get(name, 0)
            for trace in traces
        )

    def average(values):
        return (
            round(sum(values) / len(values), 3)
            if values
            else None
        )

    generated = counter_total("generated_claims")
    accepted = counter_total("accepted_claims")
    rejected = counter_total("rejected_claims")

    api_attempts = counter_total("api_attempts")

    stage_metrics = {}

    for stage in STAGES:

        values = [
            trace["timings"][stage]
            for trace in traces
            if stage in trace["timings"]
        ]

        stage_metrics[stage] = {
            "average_ms": average(values),
            "total_ms": round(sum(values), 3),
            "executions": len(values),
        }

    return {
        "baseline_start": BASELINE_START,
        "total_executions": total,

        "average_latency_ms": average([
            trace["total_latency_ms"]
            for trace in traces
        ]),

        "outcomes": outcomes,

        "grounded_answers": outcomes.get(
            "grounded_answer", 0
        ),

        "execution_errors": outcomes.get(
            "error", 0
        ),

        "generation_failures": (
            outcomes.get("generation_unavailable", 0)
            + outcomes.get("generation_incomplete", 0)
        ),

        "api_attempts": api_attempts,

        "api_retries": counter_total(
            "api_retries"
        ),

        "average_api_attempts": (
            round(api_attempts / total, 3)
            if total
            else None
        ),

        "retrieval_calls": counter_total(
            "retrieval_calls"
        ),

        "retrieved_chunks": counter_total(
            "retrieved_chunks"
        ),

        "generated_claims": generated,
        "accepted_claims": accepted,
        "rejected_claims": rejected,

        "claim_acceptance_rate": (
            round(accepted / generated * 100, 2)
            if generated
            else None
        ),

        "stage_metrics": stage_metrics,

        "recent_traces": traces[:10],
    }
