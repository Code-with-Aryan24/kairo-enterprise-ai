
import pytest

from app.services.agent_execution_service import (
    AgentExecutionResult,
)
from app.services.evidence_service import (
    consolidate_evidence,
)


def chunk(doc, chunk_id=0, score=0.8):
    return {
        "document_id": doc,
        "chunk_id": chunk_id,
        "score": score,
        "text": "Sample evidence",
        "page_numbers": [1],
        "page_segments": [
            {
                "page_number": 1,
                "text": "Sample evidence",
            }
        ],
    }


def result(agent, contexts):
    return AgentExecutionResult(
        agent_id=agent,
        contexts=contexts,
        document_ids=None,
    )


def test_empty_evidence():
    evidence = consolidate_evidence([])

    assert evidence.contexts == []
    assert evidence.retrieved_count == 0
    assert evidence.unique_count == 0


def test_single_agent():
    evidence = consolidate_evidence([
        result("hr", [chunk("hr-doc")])
    ])

    assert len(evidence.contexts) == 1
    assert evidence.duplicates_removed == 0


def test_duplicate_evidence():
    evidence = consolidate_evidence([
        result("hr", [chunk("shared")]),
        result("finance", [chunk("shared")]),
    ])

    assert evidence.retrieved_count == 2
    assert evidence.unique_count == 1
    assert evidence.duplicates_removed == 1


def test_agent_provenance():
    evidence = consolidate_evidence([
        result("hr", [chunk("shared")]),
        result("finance", [chunk("shared")]),
    ])

    assert evidence.contexts[0][
        "contributing_agents"
    ] == ["hr", "finance"]


def test_distinct_documents():
    evidence = consolidate_evidence([
        result("hr", [chunk("hr-doc")]),
        result("finance", [chunk("finance-doc")]),
    ])

    assert evidence.unique_count == 2


def test_distinct_chunks():
    evidence = consolidate_evidence([
        result("hr", [
            chunk("shared", 0),
            chunk("shared", 1),
        ])
    ])

    assert evidence.unique_count == 2


def test_highest_duplicate_score():
    evidence = consolidate_evidence([
        result("hr", [chunk("shared", score=0.5)]),
        result("finance", [
            chunk("shared", score=0.9)
        ]),
    ])

    assert evidence.contexts[0]["score"] == 0.9


def test_round_robin_budget():
    evidence = consolidate_evidence([
        result("hr", [
            chunk("hr-doc", 0, 0.95),
            chunk("hr-doc", 1, 0.90),
        ]),
        result("finance", [
            chunk("finance-doc", 0, 0.70),
        ]),
    ], max_contexts=2)

    assert [
        c["document_id"]
        for c in evidence.contexts
    ] == ["hr-doc", "finance-doc"]


def test_original_context_unchanged():
    original = chunk("shared")

    consolidate_evidence([
        result("hr", [original])
    ])

    assert "contributing_agents" not in original


def test_page_evidence_preserved():
    original = chunk("shared")

    evidence = consolidate_evidence([
        result("hr", [original])
    ])

    assert evidence.contexts[0]["page_segments"] == (
        original["page_segments"]
    )


def test_agent_contribution_counts():
    evidence = consolidate_evidence([
        result("hr", [chunk("shared")]),
        result("finance", [chunk("shared")]),
    ])

    assert evidence.agent_contributions == {
        "hr": 1,
        "finance": 1,
    }


def test_invalid_context_budget():
    with pytest.raises(ValueError):
        consolidate_evidence([], max_contexts=0)
