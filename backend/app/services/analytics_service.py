import json
import sqlite3
import os

from contextlib import closing
from dotenv import load_dotenv

from app.services import telemetry_service
from app.database import persistence_runtime as runtime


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


ENTERPRISE_STAGES = (
    "tool_planning",
    "tool_execution",
    "business_response",
)


def get_execution_traces():

    if runtime.selected_backend("telemetry") == "postgresql":
        with runtime.postgres_connection("telemetry", read_only=True) as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM telemetry.execution_traces
                WHERE created_at >= %s
                ORDER BY created_at DESC, trace_id ASC
                """,
                (BASELINE_START,),
            ).fetchall()

        traces = []
        for row in rows:
            trace = dict(row)
            trace["timings"] = trace.pop("timings_json")
            trace["counters"] = trace.pop("counters_json")
            traces.append(trace)
        return traces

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
            ORDER BY created_at DESC, trace_id ASC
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

    def build_stage_metrics(stages):

        metrics = {}

        for stage in stages:

            values = [
                trace["timings"][stage]
                for trace in traces
                if stage in trace["timings"]
            ]

            metrics[stage] = {
                "average_ms": average(values),
                "total_ms": round(sum(values), 3),
                "executions": len(values),
            }

        return metrics

    generated = counter_total("generated_claims")
    accepted = counter_total("accepted_claims")
    rejected = counter_total("rejected_claims")

    api_attempts = counter_total("api_attempts")

    # Existing document pipeline metrics.

    stage_metrics = build_stage_metrics(STAGES)

    # Sprint 8: Enterprise execution metrics.

    business_requests = counter_total(
        "business_requests"
    )

    mixed_requests = counter_total(
        "mixed_requests"
    )

    planned_tools = counter_total(
        "planned_tool_calls"
    )

    executed_tools = counter_total(
        "executed_tool_calls"
    )

    successful_tools = counter_total(
        "successful_tool_calls"
    )

    failed_tools = counter_total(
        "failed_tool_calls"
    )

    business_only_traces = [
        trace
        for trace in traces
        if trace["counters"].get(
            "business_requests", 0
        ) > 0
        and trace["counters"].get(
            "mixed_requests", 0
        ) == 0
    ]

    mixed_traces = [
        trace
        for trace in traces
        if trace["counters"].get(
            "mixed_requests", 0
        ) > 0
    ]

    def source_metrics(prefix):
        calls = counter_total(f"{prefix}_tool_calls")
        successful = counter_total(f"{prefix}_successful_tool_calls")
        failed = counter_total(f"{prefix}_failed_tool_calls")
        timed = counter_total(f"{prefix}_timed_tool_calls")
        duration = sum(
            trace["timings"].get(f"{prefix}_tool_execution", 0)
            for trace in traces
        )
        return {
            "tool_calls": calls,
            "successful_tool_calls": successful,
            "failed_tool_calls": failed,
            "tool_success_rate": (
                round(successful / calls * 100, 2) if calls else None
            ),
            "average_latency_ms": round(duration / timed, 3) if timed else None,
            "timed_tool_calls": timed,
        }

    sap_metrics = source_metrics("sap")
    local_metrics = source_metrics("local")

    enterprise_metrics = {
        "tool_sources": {
            "sap": sap_metrics,
            "local": local_metrics,
            # Existing historical traces did not distinguish source systems.
            "unclassified_tool_calls": max(
                0, executed_tools - sap_metrics["tool_calls"] - local_metrics["tool_calls"]
            ),
        },

        "business_requests": business_requests,

        "business_only_requests": (
            business_requests - mixed_requests
        ),

        "mixed_requests": mixed_requests,

        "rejected_business_requests": counter_total(
            "business_requests_rejected"
        ),

        "planned_tool_calls": planned_tools,

        "executed_tool_calls": executed_tools,

        "successful_tool_calls": successful_tools,

        "failed_tool_calls": failed_tools,

        "tool_success_rate": (
            round(
                successful_tools / executed_tools * 100,
                2,
            )
            if executed_tools
            else None
        ),

        "partial_enterprise_answers": outcomes.get(
            "partial_enterprise_answer", 0
        ),

        "business_unavailable": outcomes.get(
            "business_unavailable", 0
        ),

        "business_only_average_latency_ms": average([
            trace["total_latency_ms"]
            for trace in business_only_traces
        ]),

        "mixed_average_latency_ms": average([
            trace["total_latency_ms"]
            for trace in mixed_traces
        ]),

        "business_only_api_attempts": sum(
            trace["counters"].get("api_attempts", 0)
            for trace in business_only_traces
        ),

        "stage_metrics": build_stage_metrics(
            ENTERPRISE_STAGES
        ),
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

        "enterprise_metrics": enterprise_metrics,

        "recent_traces": traces[:10],
    }
