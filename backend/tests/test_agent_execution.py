
import pytest

from app.agents import AgentPlan
from app.services import agent_execution_service as execution


@pytest.fixture
def knowledge_registry(monkeypatch):

    documents = [
        {
            "document_id": "hr-doc",
            "domains": ["hr"],
            "indexed": True,
        },
        {
            "document_id": "finance-doc",
            "domains": ["finance"],
            "indexed": True,
        },
        {
            "document_id": "shared-doc",
            "domains": ["hr", "finance", "it"],
            "indexed": True,
        },
        {
            "document_id": "legacy-doc",
            "indexed": True,
        },
        {
            "document_id": "unindexed-doc",
            "domains": ["hr"],
            "indexed": False,
        },
    ]

    monkeypatch.setattr(
        execution,
        "load_registry",
        lambda: documents,
    )

    monkeypatch.setattr(
        execution,
        "describe",
        lambda document: document,
    )


@pytest.fixture
def retrieval_calls(monkeypatch):

    calls = []

    def fake_retrieve(query, **kwargs):

        calls.append(kwargs)

        return [
            {
                "document_id": "sample-doc",
                "chunk_id": 0,
                "score": 0.8,
            }
        ]

    monkeypatch.setattr(
        execution, "retrieve", fake_retrieve
    )

    return calls


def make_plan(
    agent_id="hr",
    domains=("hr",),
    document_id=None,
):
    return AgentPlan(
        agent_id=agent_id,
        query="Enterprise policy question",
        domains=domains,
        top_k=3,
        document_id=document_id,
    )


def test_hr_document_resolution(knowledge_registry):

    assert set(
        execution.resolve_domain_documents(("hr",))
    ) == {"hr-doc", "shared-doc"}


def test_finance_document_resolution(knowledge_registry):

    assert set(
        execution.resolve_domain_documents(("finance",))
    ) == {"finance-doc", "shared-doc"}


def test_multiple_domains(knowledge_registry):

    assert set(
        execution.resolve_domain_documents(
            ("hr", "finance")
        )
    ) == {"hr-doc", "finance-doc", "shared-doc"}


def test_general_domain_resolution():

    assert execution.resolve_domain_documents(()) is None


def test_unavailable_domain(knowledge_registry):

    assert execution.resolve_domain_documents(
        ("sap",)
    ) == ()


def test_specialized_execution(
    knowledge_registry,
    retrieval_calls,
):

    result = execution.execute_agent(make_plan())

    assert result.agent_id == "hr"
    assert not result.fallback_used
    assert set(result.document_ids) == {
        "hr-doc", "shared-doc"
    }

    assert len(retrieval_calls) == 1

    assert set(
        retrieval_calls[0]["document_ids"]
    ) == {"hr-doc", "shared-doc"}


def test_general_execution(retrieval_calls):

    result = execution.execute_agent(
        make_plan("general", ())
    )

    assert result.document_ids is None
    assert not result.fallback_used

    assert retrieval_calls == [{"top_k": 3}]


def test_explicit_document_precedence(retrieval_calls):

    result = execution.execute_agent(
        make_plan(document_id="selected-doc")
    )

    assert result.document_ids == ("selected-doc",)
    assert not result.fallback_used

    assert retrieval_calls == [
        {
            "top_k": 3,
            "document_id": "selected-doc",
        }
    ]


def test_missing_domain_fallback(
    knowledge_registry,
    retrieval_calls,
):

    result = execution.execute_agent(
        make_plan("sap", ("sap",))
    )

    assert result.fallback_used
    assert result.document_ids is None
    assert result.fallback_reason == (
        "No indexed domain documents."
    )

    assert retrieval_calls == [{"top_k": 3}]


def test_empty_evidence_fallback(
    knowledge_registry,
    monkeypatch,
):

    calls = []

    def fake_retrieve(query, **kwargs):

        calls.append(kwargs)

        if "document_ids" in kwargs:
            return []

        return [{"document_id": "legacy-doc"}]

    monkeypatch.setattr(
        execution, "retrieve", fake_retrieve
    )

    result = execution.execute_agent(make_plan())

    assert result.fallback_used
    assert result.document_ids is None
    assert len(calls) == 2
    assert result.contexts == [
        {"document_id": "legacy-doc"}
    ]


def test_explicit_scope_never_falls_back(
    monkeypatch,
):

    calls = []

    def fake_retrieve(query, **kwargs):
        calls.append(kwargs)
        return []

    monkeypatch.setattr(
        execution, "retrieve", fake_retrieve
    )

    result = execution.execute_agent(
        make_plan(document_id="selected-doc")
    )

    assert result.contexts == []
    assert not result.fallback_used
    assert len(calls) == 1
