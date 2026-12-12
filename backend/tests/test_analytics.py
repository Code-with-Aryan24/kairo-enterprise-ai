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
