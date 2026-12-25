"""Offline tests for PostgreSQL knowledge lifecycle dispatch and validation."""
from copy import deepcopy

import pytest

from app.database import knowledge_runtime as runtime, knowledge_store as store
from app.api import documents


@pytest.fixture
def config(monkeypatch):
    options = {}
    monkeypatch.setattr(runtime, "settings", lambda: options)
    return options


def test_storage_defaults_json(config):
    assert runtime.storage_backend() == "json"


def test_incompatible_storage_and_retrieval_rejected(config):
    config.update(KNOWLEDGE_STORAGE_BACKEND="postgresql", KNOWLEDGE_RETRIEVAL_BACKEND="json")
    with pytest.raises(runtime.KnowledgeDatabaseError):
        runtime.selected_backend()


def test_postgres_storage_allows_mutations(config):
    config.update(KNOWLEDGE_STORAGE_BACKEND="postgresql", KNOWLEDGE_RETRIEVAL_BACKEND="postgresql")
    documents.require_mutable_knowledge()


def test_postgres_registry_does_not_read_json(monkeypatch, config):
    config.update(KNOWLEDGE_STORAGE_BACKEND="postgresql", KNOWLEDGE_RETRIEVAL_BACKEND="postgresql")
    monkeypatch.setattr(store, "load_registry", lambda: [{"document_id":"a","indexed":True}])
    assert documents.load_registry() == [{"document_id":"a","indexed":True}]


def test_postgres_registry_forbids_json_writes(config):
    config["KNOWLEDGE_STORAGE_BACKEND"]="postgresql"
    with pytest.raises(runtime.KnowledgeDatabaseError):
        documents.save_registry([])


def test_indexed_status_comes_from_postgres(config):
    config["KNOWLEDGE_STORAGE_BACKEND"]="postgresql"
    assert documents.describe({"document_id":"a","indexed":True})["indexed"] is True
    assert documents.describe({"document_id":"b","indexed":False,"chunk_count":3})["indexed"] is False


def test_writer_requires_independent_password(config):
    config["POSTGRES_KNOWLEDGE_PASSWORD"]="dummy"
    with pytest.raises(runtime.KnowledgeDatabaseError):
        store.writer_options()


def test_writer_cannot_use_admin(config):
    config.update(POSTGRES_KNOWLEDGE_WRITER_PASSWORD="dummy", POSTGRES_KNOWLEDGE_WRITER_USER="kairo_admin")
    with pytest.raises(runtime.KnowledgeDatabaseError):
        store.writer_options()


@pytest.fixture
def payload():
    doc = {"document_id":"a","chunk_count":1}
    chunks = {"document_id":"a","embedding_model":store.MODEL,"embedding_dimensions":384,
              "chunks":[{"chunk_id":7,"text":"Policy","page_numbers":[2],
                         "page_segments":[{"page_number":2,"text":"Policy"}],
                         "embedding":[0.1]*384}]}
    return doc, chunks


def test_validate_chunk_payload(payload):
    doc, chunks = payload
    rows = store.validate_chunks(doc, chunks)
    assert rows[0][:5] == (7,0,"Policy",[2],[{"page_number":2,"text":"Policy"}])


def test_invalid_chunk_count(payload):
    doc, chunks = payload
    doc["chunk_count"]=3
    with pytest.raises(ValueError):
        store.validate_chunks(doc, chunks)


def test_duplicate_chunk_id(payload):
    doc, chunks = payload
    doc["chunk_count"]=2
    chunks["chunks"].append(deepcopy(chunks["chunks"][0]))
    with pytest.raises(ValueError):
        store.validate_chunks(doc, chunks)


def test_bad_page_mapping(payload):
    doc, chunks = payload
    chunks["chunks"][0]["page_segments"][0]["page_number"]=9
    with pytest.raises(ValueError):
        store.validate_chunks(doc, chunks)


def test_zero_embedding_rejected(payload):
    doc, chunks = payload
    chunks["chunks"][0]["embedding"]=[0]*384
    with pytest.raises(ValueError):
        store.validate_chunks(doc, chunks)


def test_unsupported_metadata_field():
    with pytest.raises(ValueError):
        store.update_metadata("a","filename","changed")
