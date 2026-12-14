from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import chat as chat_api
from app.services import agent_execution_service, generation_service
from app.services.agent_execution_service import AgentExecutionResult
from app.services.orchestrator_service import execute_multi_agent
from app.services.telemetry_service import execution_trace


@pytest.fixture
def api():
    app = FastAPI()
    app.include_router(chat_api.router)
    return TestClient(app)


@pytest.fixture
def pipelines(monkeypatch):
    standard = Mock(return_value={"answer": "Standard", "sources": []})
    multi = Mock(return_value={"answer": "Multi", "sources": [],
                              "orchestration": {"selected_agents": ["hr"]}})
    monkeypatch.setattr(chat_api, "generate_rag_answer", standard)
    monkeypatch.setattr(chat_api, "execute_multi_agent", multi)
    return standard, multi


def test_default_multi_agent(api, pipelines):
    standard, multi = pipelines
    response = api.post("/api/chat", json={"query": "Annual leave"})
    assert response.status_code == 200
    assert response.json()["execution_mode"] == "multi_agent"
    assert response.json()["orchestration"]["selected_agents"] == ["hr"]
    multi.assert_called_once_with("Annual leave", top_k=3, document_id=None)
    standard.assert_not_called()


def test_standard_mode(api, pipelines):
    standard, multi = pipelines
    response = api.post("/api/chat", json={"query": "Annual leave", "execution_mode": "standard"})
    assert response.status_code == 200
    assert response.json()["execution_mode"] == "standard"
    assert response.json()["orchestration"] is None
    standard.assert_called_once_with("Annual leave", top_k=3, document_id=None)
    multi.assert_not_called()


def test_invalid_mode(api, pipelines):
    response = api.post("/api/chat", json={"query": "Annual leave", "execution_mode": "invalid"})
    assert response.status_code == 422
    for pipeline in pipelines:
        pipeline.assert_not_called()


def test_api_scope_forwarding(api, pipelines, monkeypatch):
    standard, multi = pipelines
    lookup = Mock(return_value={"indexed": True, "filename": "Policy.pdf"})
    monkeypatch.setattr(chat_api, "get_document", lookup)
    response = api.post("/api/chat", json={"query": "Annual leave", "document_id": "doc-a", "top_k": 2})
    assert response.status_code == 200
    lookup.assert_called_once_with("doc-a")
    multi.assert_called_once_with("Annual leave", top_k=2, document_id="doc-a")
    standard.assert_not_called()


QUERY = "What is my annual leave and reimbursement limit?"


def chunk(doc, number):
    return {"document_id": doc, "chunk_id": number, "score": 0.8,
            "text": "Policy evidence", "page_numbers": [1]}


@pytest.fixture
def execution(monkeypatch):
    def fake_execute(plan):
        if plan.document_id is not None:
            return AgentExecutionResult(plan.agent_id, [chunk(plan.document_id, 0)], (plan.document_id,))
        contexts = [chunk("shared", 0), chunk(plan.agent_id, 1)]
        return AgentExecutionResult(plan.agent_id, contexts, ("shared", plan.agent_id))
    agent = Mock(side_effect=fake_execute)
    generate = Mock(return_value={"answer": "Grounded answer", "sources": []})
    monkeypatch.setattr(agent_execution_service, "execute_agent", agent)
    monkeypatch.setattr(generation_service, "generate_from_contexts", generate)
    return agent, generate


def test_multi_agent_routing(execution):
    agent, generate = execution
    result = execute_multi_agent(QUERY)
    assert result["orchestration"]["selected_agents"] == ["hr", "finance"]
    assert [call.args[0].agent_id for call in agent.call_args_list] == ["hr", "finance"]


def test_evidence_deduplication(execution):
    result = execute_multi_agent(QUERY)
    assert result["orchestration"]["evidence"] == {
        "retrieved_count": 4, "unique_count": 3,
        "duplicates_removed": 1, "final_context_count": 3}
    contexts = execution[1].call_args.args[1]
    assert len({(c["document_id"], c["chunk_id"]) for c in contexts}) == 3
    shared = next(c for c in contexts if c["document_id"] == "shared")
    assert set(shared["contributing_agents"]) == {"hr", "finance"}


def test_context_budget(execution):
    result = execute_multi_agent(QUERY, top_k=2)
    assert result["orchestration"]["context_budget"] == 2
    assert result["orchestration"]["evidence"]["final_context_count"] == 2
    assert len(execution[1].call_args.args[1]) == 2


def test_shared_generation_once(execution):
    result = execute_multi_agent(QUERY)
    generate = execution[1]
    generate.assert_called_once()
    assert generate.call_args.args[0] == QUERY
    assert result["answer"] == "Grounded answer"
    assert result["sources"] == []


def test_explicit_document_scope(execution):
    agent, generate = execution
    result = execute_multi_agent(QUERY, document_id="doc-a")
    assert result["orchestration"]["strategy"] == "document_scope"
    assert result["orchestration"]["selected_agents"] == ["general"]
    agent.assert_called_once()
    assert agent.call_args.args[0].document_id == "doc-a"
    assert all(c["document_id"] == "doc-a" for c in generate.call_args.args[1])


def test_orchestration_telemetry(execution, tmp_path, monkeypatch):
    from app.services import telemetry_service
    monkeypatch.setattr(telemetry_service, "DB_PATH", tmp_path / "integration.db")
    with execution_trace(top_k=3) as trace:
        execute_multi_agent(QUERY)
        assert trace.counters["selected_agents"] == 2
        assert trace.counters["executed_agents"] == 2
        assert trace.counters["agent_fallbacks"] == 0
        assert trace.counters["duplicate_chunks_removed"] == 1
        assert trace.counters["consolidated_chunks"] == 3
        assert "orchestration" in trace.timings
        assert "evidence_consolidation" in trace.timings
