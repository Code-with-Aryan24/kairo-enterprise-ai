
import pytest

from app.agents import AgentRequest
from app.services.routing_service import (
    route_query,
    score_domains,
)
from app.services.orchestrator_service import (
    Orchestrator,
)

@pytest.fixture(autouse=True)
def mock_hybrid_router(monkeypatch):
    monkeypatch.setattr(
        "app.services.orchestrator_service.route_hybrid",
        route_query,
    )

@pytest.mark.parametrize(
    "query,expected_agent",
    [
        ("How many annual leave days do I get?", "hr"),
        ("What is my reimbursement limit?", "finance"),
        ("Which cloud provider is approved?", "it"),
        ("Explain SAP BTP orchestration", "sap"),
        ("Tell me about the company", "general"),
    ],
)
def test_single_agent_routing(query, expected_agent):
    decision = route_query(query)

    assert decision.agent_ids == (expected_agent,)


def test_multi_agent_routing():
    decision = route_query(
        "What is my annual leave and reimbursement limit?"
    )

    assert set(decision.agent_ids) == {"hr", "finance"}


def test_case_insensitive_routing():
    assert route_query(
        "ANNUAL LEAVE"
    ).agent_ids == ("hr",)


def test_keyword_boundaries():
    scores = score_domains("What happened in April?")

    assert scores["hr"] == 0
    assert scores["sap"] == 0


def test_overlapping_keywords():
    scores = score_domains("annual leave")

    assert scores["hr"] == 3


def test_repeated_keyword():
    scores = score_domains("budget budget budget")

    assert scores["finance"] == 3


def test_excessive_domain_fallback():
    decision = route_query(
        "Annual leave, reimbursement and cybersecurity"
    )

    assert decision.agent_ids == ("general",)


def test_weak_match_fallback():
    decision = route_query("Tell me about software")

    assert decision.agent_ids == ("general",)


def test_single_agent_plan():
    orchestrator = Orchestrator()

    result = orchestrator.plan(
        AgentRequest(
            query="What is my reimbursement limit?",
            top_k=4,
        )
    )

    assert len(result.agent_plans) == 1
    assert result.agent_plans[0].agent_id == "finance"
    assert result.agent_plans[0].domains == ("finance",)
    assert result.agent_plans[0].top_k == 4


def test_multi_agent_plan():
    orchestrator = Orchestrator()

    result = orchestrator.plan(
        AgentRequest(
            query="Annual leave and reimbursement"
        )
    )

    assert len(result.agent_plans) == 2

    assert {
        plan.agent_id for plan in result.agent_plans
    } == {"hr", "finance"}


def test_explicit_document_scope():
    orchestrator = Orchestrator()

    result = orchestrator.plan(
        AgentRequest(
            query="What is my annual leave?",
            document_id="test-document",
        )
    )

    assert result.routing.strategy == "document_scope"
    assert result.routing.agent_ids == ("general",)
    assert len(result.agent_plans) == 1

    assert (
        result.agent_plans[0].document_id
        == "test-document"
    )


def test_empty_query():
    with pytest.raises(ValueError):
        Orchestrator().plan(
            AgentRequest(query="   ")
        )


@pytest.mark.parametrize("top_k", [0, 11])
def test_invalid_top_k(top_k):
    with pytest.raises(ValueError):
        Orchestrator().plan(
            AgentRequest(
                query="Annual leave",
                top_k=top_k,
            )
        )
