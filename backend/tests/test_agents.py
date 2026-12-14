
import pytest

from app.agents import (
    BaseAgent,
    AgentRegistry,
    AgentRequest,
    AgentPlan,
    HRAgent,
    create_default_registry,
)


def test_empty_registry():
    registry = AgentRegistry()
    assert len(registry) == 0
    assert registry.list_agents() == []


def test_default_registry():
    registry = create_default_registry()

    assert len(registry) == 5
    assert {
        profile.agent_id
        for profile in registry.list_agents()
    } == {"hr", "finance", "it", "sap", "general"}


def test_duplicate_registration():
    registry = AgentRegistry()
    registry.register(HRAgent())

    with pytest.raises(ValueError):
        registry.register(HRAgent())


def test_invalid_agent_registration():
    registry = AgentRegistry()

    with pytest.raises(TypeError):
        registry.register(object())


def test_unknown_agent():
    registry = create_default_registry()

    assert not registry.has_agent("unknown")

    with pytest.raises(KeyError):
        registry.get("unknown")


def test_abstract_agent_contract():
    with pytest.raises(TypeError):
        BaseAgent()


@pytest.mark.parametrize(
    "agent_id,expected_domains",
    [
        ("hr", ("hr",)),
        ("finance", ("finance",)),
        ("it", ("it",)),
        ("sap", ("sap",)),
        ("general", ()),
    ],
)
def test_agent_retrieval_plan(
    agent_id, expected_domains
):
    registry = create_default_registry()
    agent = registry.get(agent_id)

    request = AgentRequest(
        query="Sample enterprise query",
        top_k=4,
    )

    plan = agent.plan(request)

    assert isinstance(plan, AgentPlan)
    assert plan.agent_id == agent_id
    assert plan.query == request.query
    assert plan.domains == expected_domains
    assert plan.top_k == 4
    assert plan.document_id is None


@pytest.mark.parametrize(
    "agent_id",
    ["hr", "finance", "it", "sap", "general"],
)
def test_agent_preserves_document_scope(agent_id):
    registry = create_default_registry()

    request = AgentRequest(
        query="Sample scoped query",
        top_k=3,
        document_id="test-document-id",
    )

    plan = registry.get(agent_id).plan(request)

    assert plan.document_id == "test-document-id"


def test_registry_instances_are_independent():
    first = create_default_registry()
    second = create_default_registry()

    assert first is not second
    assert first.get("hr") is not second.get("hr")
