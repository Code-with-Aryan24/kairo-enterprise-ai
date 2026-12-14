
import pytest

from app.services import retrieval_service as retrieval


@pytest.fixture
def sample_knowledge(monkeypatch):
    chunks = [
        {
            "document_id": document_id,
            "chunk_id": 0,
            "text": text,
            "page_numbers": [1],
            "page_segments": [
                {"page_number": 1, "text": text}
            ],
            "embedding": [1.0, 0.0],
        }
        for document_id, text in [
            ("hr-doc", "Annual leave entitlement is 24 days."),
            ("finance-doc", "Internet reimbursement is INR 1500."),
            ("it-doc", "Azure is the approved cloud provider."),
        ]
    ]

    monkeypatch.setattr(
        retrieval, "load_chunks", lambda: chunks
    )

    monkeypatch.setattr(
        retrieval, "embed_text", lambda query: [1.0, 0.0]
    )


def test_global_retrieval(sample_knowledge):
    results = retrieval.retrieve("Enterprise policy")

    assert len(results) == 3


def test_single_document_scope(sample_knowledge):
    results = retrieval.retrieve(
        "Annual leave",
        document_id="hr-doc",
    )

    assert len(results) == 1
    assert results[0]["document_id"] == "hr-doc"


def test_multiple_document_scope(sample_knowledge):
    results = retrieval.retrieve(
        "Annual leave and reimbursement",
        document_ids=["hr-doc", "finance-doc"],
    )

    assert {
        chunk["document_id"] for chunk in results
    } == {"hr-doc", "finance-doc"}


def test_empty_document_scope(sample_knowledge):
    results = retrieval.retrieve(
        "Annual leave",
        document_ids=[],
    )

    assert results == []


def test_unknown_document_scope(sample_knowledge):
    results = retrieval.retrieve(
        "Annual leave",
        document_ids=["unknown-doc"],
    )

    assert results == []


def test_conflicting_scopes(sample_knowledge):
    with pytest.raises(ValueError):
        retrieval.retrieve(
            "Annual leave",
            document_id="hr-doc",
            document_ids=["finance-doc"],
        )


def test_compound_query_scope(sample_knowledge):
    results = retrieval.retrieve(
        "What is my annual leave and what is my reimbursement?",
        document_ids=["hr-doc", "finance-doc"],
    )

    assert {
        chunk["document_id"] for chunk in results
    } == {"hr-doc", "finance-doc"}

    keys = [
        (chunk["document_id"], chunk["chunk_id"])
        for chunk in results
    ]

    assert len(keys) == len(set(keys))


def test_top_k_limit(sample_knowledge):
    results = retrieval.retrieve(
        "Enterprise policy",
        top_k=1,
        document_ids=["hr-doc", "finance-doc"],
    )

    assert len(results) == 1


def test_duplicate_document_ids(sample_knowledge):
    results = retrieval.retrieve(
        "Annual leave",
        document_ids=["hr-doc", "hr-doc"],
    )

    assert len(results) == 1


def test_invalid_document_ids_type(sample_knowledge):
    with pytest.raises(TypeError):
        retrieval.retrieve(
            "Annual leave",
            document_ids="hr-doc",
        )
