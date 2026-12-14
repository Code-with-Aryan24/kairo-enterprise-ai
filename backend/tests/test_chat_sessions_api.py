from unittest.mock import Mock

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.api import chat as chat_api
from app.services import chat_service


@pytest.fixture
def environment(tmp_path, monkeypatch):
    monkeypatch.setattr(
        chat_service,
        "DB_PATH",
        tmp_path / "test_chat_history.db",
    )

    sources = [
        {
            "document_id": "indexed-doc",
            "chunk_id": 0,
            "page_numbers": [1],
            "score": 0.85,
            "supporting_text": ["The budget is 50000."],
        }
    ]

    generator = Mock(
        return_value={
            "answer": "The budget is 50000.",
            "sources": sources,
        }
    )

    monkeypatch.setattr(
        chat_api,
        "generate_rag_answer",
        generator,
    )

    monkeypatch.setattr(
        chat_api,
        "execute_multi_agent",
        generator,
    )


    def mock_get_document(document_id):
        if document_id == "indexed-doc":
            return {
                "document_id": document_id,
                "filename": "Policy.pdf",
                "indexed": True,
            }

        if document_id == "legacy-doc":
            return {
                "document_id": document_id,
                "filename": "Legacy.pdf",
                "indexed": False,
            }

        raise HTTPException(
            status_code=404,
            detail="Document not found.",
        )

    monkeypatch.setattr(
        chat_api,
        "get_document",
        mock_get_document,
    )

    app = FastAPI()
    app.include_router(chat_api.router)

    with TestClient(app) as client:
        yield client, generator, sources


def create_session(client, document_id=None):
    response = client.post(
        "/api/chat/sessions",
        json={"document_id": document_id},
    )

    assert response.status_code == 201

    return response.json()["id"]


def test_create_and_list_sessions(environment):
    client, generator, _ = environment

    session_id = create_session(client)

    response = client.get("/api/chat/sessions")

    assert response.status_code == 200
    assert response.json()["total"] == 1

    session = response.json()["sessions"][0]

    assert session["id"] == session_id
    assert session["title"] == "New Chat"
    assert session["message_count"] == 0

    generator.assert_not_called()


def test_chat_exchange_is_persisted(environment):
    client, generator, sources = environment

    session_id = create_session(
        client,
        "indexed-doc",
    )

    response = client.post(
        "/api/chat",
        json={
            "query": "What is the budget?",
            "document_id": "indexed-doc",
            "session_id": session_id,
        },
    )

    assert response.status_code == 200
    assert response.json()["session_id"] == session_id

    generator.assert_called_once_with(
        "What is the budget?",
        top_k=3,
        document_id="indexed-doc",
    )

    restored = client.get(
        f"/api/chat/sessions/{session_id}"
    ).json()

    assert restored["title"] == "What is the budget?"
    assert len(restored["messages"]) == 2

    user, assistant = restored["messages"]

    assert user["role"] == "user"
    assert assistant["role"] == "assistant"

    assert user["content"] == "What is the budget?"
    assert assistant["content"] == "The budget is 50000."

    assert assistant["sources"] == sources
    assert assistant["scope_label"] == "Policy.pdf"
    assert assistant["document_id"] == "indexed-doc"


def test_stateless_chat_remains_compatible(environment):
    client, generator, _ = environment

    response = client.post(
        "/api/chat",
        json={"query": "What is the budget?"},
    )

    assert response.status_code == 200
    assert "session_id" not in response.json()

    sessions = client.get("/api/chat/sessions").json()

    assert sessions["total"] == 0

    generator.assert_called_once_with(
        "What is the budget?",
        top_k=3,
        document_id=None,
    )


def test_unknown_session_rejected_before_generation(
    environment,
):
    client, generator, _ = environment

    response = client.post(
        "/api/chat",
        json={
            "query": "Test question",
            "session_id": "invalid-session",
        },
    )

    assert response.status_code == 404

    generator.assert_not_called()


@pytest.mark.parametrize(
    "document_id,expected_status",
    [
        ("missing-doc", 404),
        ("legacy-doc", 409),
        ("   ", 422),
    ],
)
def test_invalid_session_scope(
    environment,
    document_id,
    expected_status,
):
    client, generator, _ = environment

    response = client.post(
        "/api/chat/sessions",
        json={"document_id": document_id},
    )

    assert response.status_code == expected_status

    assert client.get(
        "/api/chat/sessions"
    ).json()["total"] == 0

    generator.assert_not_called()


def test_invalid_chat_scope_does_not_save_exchange(
    environment,
):
    client, generator, _ = environment

    session_id = create_session(client)

    response = client.post(
        "/api/chat",
        json={
            "query": "Test question",
            "session_id": session_id,
            "document_id": "legacy-doc",
        },
    )

    assert response.status_code == 409

    restored = client.get(
        f"/api/chat/sessions/{session_id}"
    ).json()

    assert restored["messages"] == []

    generator.assert_not_called()


def test_delete_session(environment):
    client, _, _ = environment

    session_id = create_session(client)

    response = client.delete(
        f"/api/chat/sessions/{session_id}"
    )

    assert response.status_code == 200
    assert response.json()["deleted"] is True

    assert client.get(
        f"/api/chat/sessions/{session_id}"
    ).status_code == 404

    assert client.delete(
        f"/api/chat/sessions/{session_id}"
    ).status_code == 404

    assert client.get(
        "/api/chat/sessions"
    ).json()["total"] == 0


def test_blank_session_id(environment):
    client, generator, _ = environment

    response = client.post(
        "/api/chat",
        json={
            "query": "Test question",
            "session_id": "   ",
        },
    )

    assert response.status_code == 422

    generator.assert_not_called()


def test_scope_switching_within_session(environment):
    client, generator, _ = environment

    session_id = create_session(
        client,
        "indexed-doc",
    )

    first = client.post(
        "/api/chat",
        json={
            "query": "First question",
            "session_id": session_id,
            "document_id": "indexed-doc",
        },
    )

    second = client.post(
        "/api/chat",
        json={
            "query": "Second question",
            "session_id": session_id,
        },
    )

    assert first.status_code == 200
    assert second.status_code == 200

    restored = client.get(
        f"/api/chat/sessions/{session_id}"
    ).json()

    messages = restored["messages"]

    assert len(messages) == 4
    assert restored["title"] == "First question"
    assert restored["document_id"] is None

    assert [
        message["document_id"]
        for message in messages
    ] == [
        "indexed-doc",
        "indexed-doc",
        None,
        None,
    ]

    assert messages[0]["scope_label"] == "Policy.pdf"

    assert messages[2]["scope_label"] == (
        "All Enterprise Knowledge"
    )

    assert generator.call_count == 2
