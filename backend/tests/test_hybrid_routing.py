
import pytest

from app.agents import AgentRequest

from app.services import hybrid_routing_service as hybrid
from app.services import orchestrator_service as orchestrator

from app.services.ml_routing_service import (
    MLRoutingPrediction,
)


def mock_prediction(monkeypatch, domains):

    probabilities = {
        domain: 0.85 if domain in domains else 0.10
        for domain in ("hr", "finance", "it", "sap")
    }

    selected = (
        tuple(domains)
        if 1 <= len(domains) <= 2
        else ("general",)
    )

    prediction = MLRoutingPrediction(
        agent_ids=selected,
        probabilities=probabilities,
        threshold=0.55,
        reason="Mock ML prediction.",
    )

    monkeypatch.setattr(
        hybrid,
        "predict_domains",
        lambda query: prediction,
    )


def test_router_agreement(monkeypatch):

    mock_prediction(monkeypatch, ["hr"])

    result = hybrid.route_hybrid("Annual leave")

    assert result.agent_ids == ("hr",)
    assert result.decision_source == "agreement"


def test_semantic_routing(monkeypatch):

    mock_prediction(monkeypatch, ["hr"])

    result = hybrid.route_hybrid(
        "How many days can I take off work?"
    )

    assert result.agent_ids == ("hr",)
    assert result.keyword_agents == ("general",)
    assert result.decision_source == "ml"


def test_keyword_preservation(monkeypatch):

    mock_prediction(monkeypatch, [])

    result = hybrid.route_hybrid("Annual leave")

    assert result.agent_ids == ("hr",)
    assert result.decision_source == "keyword"


def test_combined_routing(monkeypatch):

    mock_prediction(monkeypatch, ["finance"])

    result = hybrid.route_hybrid("Annual leave")

    assert set(result.agent_ids) == {"hr", "finance"}
    assert result.decision_source == "combined"


def test_combined_domain_limit(monkeypatch):

    mock_prediction(monkeypatch, ["it"])

    result = hybrid.route_hybrid(
        "Annual leave and reimbursement"
    )

    assert result.agent_ids == ("general",)
    assert result.decision_source == "domain_limit"


def test_keyword_domain_limit(monkeypatch):

    mock_prediction(monkeypatch, ["hr"])

    result = hybrid.route_hybrid(
        "Annual leave, reimbursement and cybersecurity"
    )

    assert result.agent_ids == ("general",)
    assert result.decision_source == "domain_limit"


def test_ml_domain_limit(monkeypatch):

    mock_prediction(
        monkeypatch,
        ["hr", "finance", "it"],
    )

    result = hybrid.route_hybrid("Annual leave")

    assert result.agent_ids == ("general",)
    assert result.decision_source == "domain_limit"


def test_general_agreement(monkeypatch):

    mock_prediction(monkeypatch, [])

    result = hybrid.route_hybrid(
        "Who manages Project Horizon?"
    )

    assert result.agent_ids == ("general",)
    assert result.decision_source == "agreement"


def test_ml_failure_fallback(monkeypatch):

    def fail(query):
        raise FileNotFoundError("Model unavailable")

    monkeypatch.setattr(
        hybrid,
        "predict_domains",
        fail,
    )

    result = hybrid.route_hybrid("Annual leave")

    assert result.agent_ids == ("hr",)
    assert result.fallback_used is True
    assert result.decision_source == "keyword_fallback"


def test_empty_query():

    with pytest.raises(ValueError):
        hybrid.route_hybrid("   ")


def test_routing_metadata(monkeypatch):

    mock_prediction(monkeypatch, ["hr"])

    result = hybrid.route_hybrid("Annual leave")

    assert result.strategy == "hybrid"
    assert result.ml_threshold == 0.55
    assert result.ml_probabilities["hr"] == 0.85
    assert result.scores["hr"] == 3
    assert result.fallback_used is False


def test_hybrid_orchestrator_integration(monkeypatch):

    mock_prediction(monkeypatch, ["hr"])

    plan = orchestrator.Orchestrator().plan(
        AgentRequest(
            query="How many days can I take off work?",
            top_k=3,
        )
    )

    assert plan.routing.strategy == "hybrid"
    assert plan.routing.decision_source == "ml"
    assert len(plan.agent_plans) == 1
    assert plan.agent_plans[0].agent_id == "hr"


def test_document_scope_bypasses_hybrid(monkeypatch):

    def unexpected_call(query):
        pytest.fail("Hybrid routing should be bypassed.")

    monkeypatch.setattr(
        orchestrator,
        "route_hybrid",
        unexpected_call,
    )

    plan = orchestrator.Orchestrator().plan(
        AgentRequest(
            query="Annual leave",
            document_id="test-document",
        )
    )

    assert plan.routing.strategy == "document_scope"
    assert plan.routing.agent_ids == ("general",)
    assert plan.agent_plans[0].document_id == "test-document"
