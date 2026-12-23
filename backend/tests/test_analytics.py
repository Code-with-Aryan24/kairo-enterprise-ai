import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import analytics as analytics_api
from app.services import analytics_service as analytics
from app.services import telemetry_service as telemetry


@pytest.fixture(autouse=True)
def baseline(monkeypatch):
    monkeypatch.setattr(analytics, 'BASELINE_START', '2026-01-01T00:00:00+00:00')


def seed_trace(index, outcome='grounded_answer', latency=100, timings=None,
               counters=None, created_at=None):
    telemetry.initialize_database()
    timestamp = created_at or (datetime(2026, 1, 1, tzinfo=timezone.utc)
                               + timedelta(seconds=index)).isoformat()
    with closing(sqlite3.connect(telemetry.DB_PATH)) as connection:
        with connection:
            connection.execute('''INSERT INTO execution_traces
                (trace_id, created_at, scope, top_k, outcome, total_latency_ms,
                 timings_json, counters_json, error_type)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                (f'trace-{index}', timestamp, 'global', 3, outcome, latency,
                 json.dumps(timings or {}), json.dumps(counters or {}), None))


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(analytics_api.router)
    with TestClient(app) as test_client:
        yield test_client


def test_empty_database():
    for initialized in (False, True):
        if initialized:
            telemetry.initialize_database()
        summary = analytics.get_analytics_summary()
        assert summary['total_executions'] == 0
        assert summary['average_latency_ms'] is None
        assert summary['average_api_attempts'] is None
        assert summary['claim_acceptance_rate'] is None
        assert summary['recent_traces'] == []
        assert summary['outcomes'] == {}
        for stage in analytics.STAGES:
            assert summary['stage_metrics'][stage] == {
                'average_ms': None, 'total_ms': 0, 'executions': 0}


def test_baseline_filter(monkeypatch):
    seed_trace(1, created_at='2025-12-31T23:59:59+00:00')
    seed_trace(2, created_at='2026-01-01T00:00:00+00:00')
    seed_trace(3)
    assert analytics.get_analytics_summary()['total_executions'] == 2
    monkeypatch.setattr(analytics, 'BASELINE_START', '')
    assert analytics.get_analytics_summary()['total_executions'] == 3


def test_execution_aggregation():
    seed_trace(1, latency=100, counters={'api_attempts': 2, 'api_retries': 1,
                                       'retrieval_calls': 2, 'retrieved_chunks': 3})
    seed_trace(2, 'insufficient_evidence', 200, counters={'api_attempts': 1})
    seed_trace(3, 'error', 300)
    seed_trace(4, 'generation_unavailable', 400)
    seed_trace(5, 'generation_incomplete', 500)
    summary = analytics.get_analytics_summary()
    assert summary['total_executions'] == 5
    assert summary['average_latency_ms'] == 300
    assert summary['grounded_answers'] == 1
    assert summary['execution_errors'] == 1
    assert summary['generation_failures'] == 2
    assert summary['outcomes']['insufficient_evidence'] == 1
    assert summary['api_attempts'] == 3
    assert summary['api_retries'] == 1
    assert summary['average_api_attempts'] == 0.6
    assert summary['retrieval_calls'] == 2
    assert summary['retrieved_chunks'] == 3


def test_claim_acceptance():
    seed_trace(1, counters={'generated_claims': 3, 'accepted_claims': 2,
                            'rejected_claims': 1})
    seed_trace(2, counters={'generated_claims': 1, 'accepted_claims': 1})
    summary = analytics.get_analytics_summary()
    assert summary['generated_claims'] == 4
    assert summary['accepted_claims'] == 3
    assert summary['rejected_claims'] == 1
    assert summary['claim_acceptance_rate'] == 75.0


def test_stage_aggregation():
    seed_trace(1, timings={'retrieval': 10, 'generation': 80, 'persistence': 5})
    seed_trace(2, timings={'retrieval': 20, 'generation': 60})
    stages = analytics.get_analytics_summary()['stage_metrics']
    assert stages['retrieval'] == {'average_ms': 15, 'total_ms': 30, 'executions': 2}
    assert stages['generation'] == {'average_ms': 70, 'total_ms': 140, 'executions': 2}
    assert stages['persistence'] == {'average_ms': 5, 'total_ms': 5, 'executions': 1}
    assert stages['citation_validation'] == {
        'average_ms': None, 'total_ms': 0, 'executions': 0}


def test_recent_traces_order_and_limit():
    for index in range(12):
        seed_trace(index)
    summary = analytics.get_analytics_summary()
    assert summary['total_executions'] == 12
    assert [t['trace_id'] for t in summary['recent_traces']] == [
        f'trace-{i}' for i in range(11, 1, -1)]
    assert summary['recent_traces'][0]['timings'] == {}
    assert summary['recent_traces'][0]['counters'] == {}


def test_analytics_api_success(client):
    seed_trace(1)
    response = client.get('/api/analytics/summary')
    assert response.status_code == 200
    assert response.json()['total_executions'] == 1
    assert response.json()['grounded_answers'] == 1


def test_analytics_api_failure(client, monkeypatch):
    def fail():
        raise sqlite3.OperationalError('private database details')
    monkeypatch.setattr(analytics_api, 'get_analytics_summary', fail)
    response = client.get('/api/analytics/summary')
    assert response.status_code == 503
    assert response.json() == {'detail': 'Analytics data is temporarily unavailable.'}


# Sprint 10.5: Source-aware enterprise telemetry.


def test_tool_source_metrics_empty():
    sources = analytics.get_analytics_summary()["enterprise_metrics"]["tool_sources"]
    for name in ("sap", "local"):
        assert sources[name] == {
            "tool_calls": 0,
            "successful_tool_calls": 0,
            "failed_tool_calls": 0,
            "tool_success_rate": None,
            "average_latency_ms": None,
            "timed_tool_calls": 0,
        }
    assert sources["unclassified_tool_calls"] == 0


def test_historical_tools_remain_unclassified():
    seed_trace(1, counters={
        "executed_tool_calls": 3,
        "successful_tool_calls": 3,
    })
    metrics = analytics.get_analytics_summary()["enterprise_metrics"]
    assert metrics["executed_tool_calls"] == 3
    assert metrics["tool_sources"]["sap"]["tool_calls"] == 0
    assert metrics["tool_sources"]["local"]["tool_calls"] == 0
    assert metrics["tool_sources"]["unclassified_tool_calls"] == 3


def test_source_latency_weighted_by_tool_calls():
    seed_trace(1, timings={
        "sap_tool_execution": 300,
        "local_tool_execution": 10,
    }, counters={
        "executed_tool_calls": 3,
        "sap_tool_calls": 2,
        "sap_successful_tool_calls": 1,
        "sap_failed_tool_calls": 1,
        "sap_timed_tool_calls": 2,
        "local_tool_calls": 1,
        "local_successful_tool_calls": 1,
        "local_timed_tool_calls": 1,
    })
    seed_trace(2, timings={"sap_tool_execution": 600}, counters={
        "executed_tool_calls": 1,
        "sap_tool_calls": 1,
        "sap_successful_tool_calls": 1,
        "sap_timed_tool_calls": 1,
    })
    sources = analytics.get_analytics_summary()["enterprise_metrics"]["tool_sources"]
    assert sources["sap"]["tool_calls"] == 3
    assert sources["sap"]["successful_tool_calls"] == 2
    assert sources["sap"]["failed_tool_calls"] == 1
    assert sources["sap"]["tool_success_rate"] == 66.67
    assert sources["sap"]["average_latency_ms"] == 300
    assert sources["local"]["average_latency_ms"] == 10
    assert sources["unclassified_tool_calls"] == 0


def test_record_source_metrics_and_invalid_duration():
    with telemetry.execution_trace() as trace:
        telemetry.record_business_tool_execution("sap_sandbox", "success", 100)
        telemetry.record_business_tool_execution("sap_sandbox", "unavailable", 50)
        telemetry.record_business_tool_execution("local", "success", None)
        telemetry.record_business_tool_execution("unknown", "success", 99)
        telemetry.increment_counter("executed_tool_calls", 4)
        assert trace.counters["sap_tool_calls"] == 2
        assert trace.counters["sap_failed_tool_calls"] == 1
        assert trace.counters["local_tool_calls"] == 1
        assert "local_timed_tool_calls" not in trace.counters
    sources = analytics.get_analytics_summary()["enterprise_metrics"]["tool_sources"]
    assert sources["sap"]["average_latency_ms"] == 75
    assert sources["local"]["average_latency_ms"] is None
    assert sources["unclassified_tool_calls"] == 1


def test_source_metrics_api_contract(client):
    seed_trace(1, counters={"executed_tool_calls": 1, "sap_tool_calls": 1,
                           "sap_successful_tool_calls": 1})
    response = client.get("/api/analytics/summary")
    assert response.status_code == 200
    sources = response.json()["enterprise_metrics"]["tool_sources"]
    assert sources["sap"]["tool_calls"] == 1
    assert sources["sap"]["tool_success_rate"] == 100.0
    assert sources["sap"]["average_latency_ms"] is None


def test_orchestrator_records_sap_and_local_separately(monkeypatch):
    from app.services import orchestrator_service, tool_execution_service

    def fake_tool(agent_id, tool_name, parameters):
        return {
            "agent_id": agent_id,
            "tool_name": tool_name,
            "parameters": parameters,
            "status": "unavailable",
            "data": None,
            "provenance": None,
            "error": "Test provider unavailable.",
            "execution_time_ms": 100 if tool_name.startswith("get_sap_") else 5,
        }

    monkeypatch.setattr(tool_execution_service, "execute_tool", fake_tool)

    with telemetry.execution_trace() as trace:
        response = orchestrator_service.execute_multi_agent(
            "Show SAP partner 202 and purchase order PO-1001"
        )
        assert trace.counters["sap_tool_calls"] == 1
        assert trace.counters["local_tool_calls"] == 1
        assert trace.counters["sap_failed_tool_calls"] == 1
        assert trace.counters["local_failed_tool_calls"] == 1
        assert trace.timings["sap_tool_execution"] == 100
        assert trace.timings["local_tool_execution"] == 5
        assert trace.outcome == "business_unavailable"
        tools = response["orchestration"]["tool_results"]
        assert tools[0]["source_system"] == "sap_sandbox"
        assert tools[1]["tool_name"] == "get_purchase_order"
