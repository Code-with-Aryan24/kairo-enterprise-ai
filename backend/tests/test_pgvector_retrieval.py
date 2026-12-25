"""Offline tests for the staged pgvector retrieval path."""
from contextlib import contextmanager

import pytest

from app.database import knowledge_runtime as runtime
from app.services import retrieval_service as retrieval
from app.api import documents


@pytest.fixture(autouse=True)
def settings(monkeypatch):
    config = {}
    monkeypatch.setattr(runtime, "settings", lambda: config)
    return config


def test_default_json():
    assert runtime.selected_backend() == "json"


def test_invalid_backend(settings):
    settings["KNOWLEDGE_RETRIEVAL_BACKEND"] = "unknown"
    with pytest.raises(runtime.KnowledgeDatabaseError):
        runtime.selected_backend()


def test_reader_does_not_use_admin_password(settings):
    settings["POSTGRES_PASSWORD"] = "dummy"
    with pytest.raises(runtime.KnowledgeDatabaseError):
        runtime.reader_options()


def test_admin_user_rejected(settings):
    settings.update(POSTGRES_KNOWLEDGE_PASSWORD="dummy", POSTGRES_KNOWLEDGE_USER="kairo_admin")
    with pytest.raises(runtime.KnowledgeDatabaseError):
        runtime.reader_options()


def test_restricted_reader_options(settings):
    settings["POSTGRES_KNOWLEDGE_PASSWORD"] = "dummy"
    options = runtime.reader_options()
    assert options["user"] == "kairo_knowledge_reader"
    assert options["port"] == 5433


@pytest.mark.parametrize("bad", [[1] * 383, [float("nan")] * 384])
def test_invalid_vector_rejected(bad):
    with pytest.raises(ValueError):
        runtime.vector_parameter(bad)


def test_scoped_sql_uses_bound_parameters(monkeypatch):
    class Fake:
        def execute(self, sql, parameters):
            assert "OPERATOR(public.<=>)" in sql
            assert "document_id = ANY(%s::text[])" in sql
            assert parameters[0] == ["doc'a", "doc-b"]
            assert parameters[1] == parameters[0]
            assert parameters[2] is False
            assert len(__import__("json").loads(parameters[3])) == 384
            return self

        def fetchall(self):
            return [{"semantic_score": 0.8}, {"semantic_score": None}]

    @contextmanager
    def connection():
        yield Fake()

    monkeypatch.setattr(runtime, "postgres_reader", connection)
    assert runtime.load_scored_chunks([0.1]*384, document_ids=["doc-b", "doc'a"])[0]["semantic_score"] == 0.8


@pytest.fixture
def sample():
    return [
        {"document_id":"hr", "chunk_id":0, "text":"Annual leave policy", "page_numbers":[1],
         "page_segments":[{"page_number":1,"text":"Annual leave policy"}], "embedding":[1.,0.]},
        {"document_id":"finance", "chunk_id":0, "text":"Annual expense policy", "page_numbers":[2],
         "page_segments":[{"page_number":2,"text":"Annual expense policy"}], "embedding":[0.,1.]},
    ]


def test_postgres_keeps_hybrid_and_global_idf(monkeypatch, settings, sample):
    monkeypatch.setattr(retrieval, "embed_text", lambda query: [1.,0.])
    monkeypatch.setattr(retrieval, "load_chunks", lambda: sample)
    expected = retrieval.retrieve("annual leave policy", document_id="hr")

    def scored(query_vector, document_id=None, document_ids=None):
        assert document_id == "hr"
        return [
            {**{k:v for k,v in row.items() if k != "embedding"},
             "semantic_score": 1.0 if row["document_id"] == "hr" else None}
            for row in sample
        ]

    monkeypatch.setattr(runtime, "load_scored_chunks", scored)
    settings["KNOWLEDGE_RETRIEVAL_BACKEND"] = "postgresql"
    monkeypatch.setattr(retrieval, "load_chunks", lambda: pytest.fail("Unexpected JSON chunk load"))
    assert retrieval.retrieve("annual leave policy", document_id="hr") == expected


def test_postgres_failure_does_not_fallback(monkeypatch, settings):
    settings["KNOWLEDGE_RETRIEVAL_BACKEND"] = "postgresql"
    monkeypatch.setattr(retrieval, "embed_text", lambda query: [1.,0.])

    def fail(*args, **kwargs):
        raise runtime.KnowledgeDatabaseError("Connection unavailable")

    monkeypatch.setattr(runtime, "load_scored_chunks", fail)
    monkeypatch.setattr(retrieval, "load_chunks", lambda: pytest.fail("Unexpected JSON fallback"))
    with pytest.raises(runtime.KnowledgeDatabaseError):
        retrieval.retrieve("policy")


def test_empty_scope_does_not_query_database(monkeypatch, settings):
    settings["KNOWLEDGE_RETRIEVAL_BACKEND"] = "postgresql"
    monkeypatch.setattr(runtime, "load_scored_chunks", lambda *a, **kw: pytest.fail("Unexpected query"))
    assert retrieval.retrieve("policy", document_ids=[]) == []


def test_snapshot_blocks_document_mutations(settings):
    settings["KNOWLEDGE_RETRIEVAL_BACKEND"] = "postgresql"
    with pytest.raises(documents.HTTPException) as exc:
        documents.require_mutable_knowledge()
    assert exc.value.status_code == 409


def test_json_allows_document_mutations():
    documents.require_mutable_knowledge()
