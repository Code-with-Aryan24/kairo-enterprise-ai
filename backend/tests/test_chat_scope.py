from unittest.mock import Mock

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.api import chat as chat_api


@pytest.fixture
def setup_chat(monkeypatch):
    app = FastAPI()
    app.include_router(chat_api.router)

    generator = Mock(return_value={
        "answer": "Test answer",
        "sources": [],
    })

    def lookup_document(document_id):
        documents = {
            "indexed-doc": {
                "document_id": "indexed-doc",
                "indexed": True,
            },
            "legacy-doc": {
                "document_id": "legacy-doc",
                "indexed": False,
            },
        }

        if document_id not in documents:
            raise HTTPException(
                status_code=404,
                detail="Document not found.",
            )

        return documents[document_id]

    lookup = Mock(side_effect=lookup_document)

    monkeypatch.setattr(
        chat_api, "generate_rag_answer", generator
    )

    monkeypatch.setattr(
        chat_api, "execute_multi_agent", generator
    )

    monkeypatch.setattr(
        chat_api, "get_document", lookup
    )

    return TestClient(app), generator, lookup


def test_global_chat(setup_chat):
    client, generator, lookup = setup_chat

    response = client.post(
        "/api/chat",
        json={"query": "What is the project budget?"},
    )

    assert response.status_code == 200
    assert response.json()["answer"] == "Test answer"

    lookup.assert_not_called()

    generator.assert_called_once_with(
        "What is the project budget?",
        top_k=3,
        document_id=None,
    )


def test_indexed_document_scope(setup_chat):
    client, generator, lookup = setup_chat

    response = client.post(
        "/api/chat",
        json={
            "query": "What is the project budget?",
            "document_id": "indexed-doc",
        },
    )

    assert response.status_code == 200

    lookup.assert_called_once_with("indexed-doc")

    generator.assert_called_once_with(
        "What is the project budget?",
        top_k=3,
        document_id="indexed-doc",
    )


def test_unknown_document_scope(setup_chat):
    client, generator, lookup = setup_chat

    response = client.post(
        "/api/chat",
        json={
            "query": "What is the project budget?",
            "document_id": "missing-doc",
        },
    )

    assert response.status_code == 404
    generator.assert_not_called()


def test_non_indexed_document_scope(setup_chat):
    client, generator, lookup = setup_chat

    response = client.post(
        "/api/chat",
        json={
            "query": "What is the project budget?",
            "document_id": "legacy-doc",
        },
    )

    assert response.status_code == 409
    generator.assert_not_called()


@pytest.mark.parametrize("document_id", ["", "   "])
def test_empty_document_scope(setup_chat, document_id):
    client, generator, lookup = setup_chat

    response = client.post(
        "/api/chat",
        json={
            "query": "What is the project budget?",
            "document_id": document_id,
        },
    )

    assert response.status_code == 422
    lookup.assert_not_called()
    generator.assert_not_called()


def test_scope_whitespace_normalization(setup_chat):
    client, generator, lookup = setup_chat

    response = client.post(
        "/api/chat",
        json={
            "query": "What is the project budget?",
            "document_id": "  indexed-doc  ",
            "top_k": 5,
        },
    )

    assert response.status_code == 200

    lookup.assert_called_once_with("indexed-doc")

    generator.assert_called_once_with(
        "What is the project budget?",
        top_k=5,
        document_id="indexed-doc",
    )
