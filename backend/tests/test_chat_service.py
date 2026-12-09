
import sqlite3

import pytest

from app.services import chat_service


@pytest.fixture(autouse=True)
def isolated_database(tmp_path, monkeypatch):
    db_path = tmp_path / "test_chat_history.db"

    monkeypatch.setattr(
        chat_service,
        "DB_PATH",
        db_path,
    )

    chat_service.initialize_database()

    return db_path


def test_create_session():
    session = chat_service.create_session()

    assert session["id"]
    assert session["title"] == "New Chat"
    assert session["document_id"] is None
    assert session["messages"] == []
    assert session["created_at"]
    assert session["updated_at"]


def test_list_sessions():
    first = chat_service.create_session()
    second = chat_service.create_session()

    sessions = chat_service.list_sessions()

    assert len(sessions) == 2

    assert {s["id"] for s in sessions} == {
        first["id"],
        second["id"],
    }

    assert all(
        s["message_count"] == 0
        for s in sessions
    )


def test_save_exchange_with_citations():
    session = chat_service.create_session(
        document_id="doc-001"
    )

    sources = [
        {
            "document_id": "doc-001",
            "chunk_id": 0,
            "page_numbers": [1],
            "score": 0.85,
            "supporting_text": [
                "The project budget is ₹50,000."
            ],
        }
    ]

    chat_service.save_exchange(
        session_id=session["id"],
        query="What is the project budget?",
        answer="The project budget is ₹50,000.",
        sources=sources,
        document_id="doc-001",
        scope_label="Project Policy.pdf",
    )

    restored = chat_service.get_session(
        session["id"]
    )

    messages = restored["messages"]

    assert len(messages) == 2
    assert messages[0]["role"] == "user"
    assert messages[1]["role"] == "assistant"

    assert messages[0]["sources"] == []
    assert messages[1]["sources"] == sources

    assert messages[1]["document_id"] == "doc-001"
    assert messages[1]["scope_label"] == (
        "Project Policy.pdf"
    )

    assert restored["title"] == (
        "What is the project budget?"
    )

    assert chat_service.list_sessions()[0][
        "message_count"
    ] == 2


def test_scope_switching_preserves_history():
    session = chat_service.create_session()

    chat_service.save_exchange(
        session_id=session["id"],
        query="First question",
        answer="First answer",
        sources=[],
        document_id="doc-001",
        scope_label="Document A.pdf",
    )

    chat_service.save_exchange(
        session_id=session["id"],
        query="Second question",
        answer="Second answer",
        sources=[],
        document_id="doc-002",
        scope_label="Document B.pdf",
    )

    restored = chat_service.get_session(
        session["id"]
    )

    messages = restored["messages"]

    assert len(messages) == 4

    assert [
        m["document_id"] for m in messages
    ] == [
        "doc-001",
        "doc-001",
        "doc-002",
        "doc-002",
    ]

    assert messages[0]["scope_label"] == (
        "Document A.pdf"
    )

    assert messages[2]["scope_label"] == (
        "Document B.pdf"
    )

    assert restored["document_id"] == "doc-002"
    assert restored["title"] == "First question"


def test_automatic_title():
    assert chat_service.build_title(
        "  What   is the budget?  "
    ) == "What is the budget?"

    long_query = "A" * 100
    title = chat_service.build_title(long_query)

    assert len(title) <= 60
    assert title.endswith("...")

    assert chat_service.build_title("   ") == (
        "New Chat"
    )


def test_delete_session_cascades_messages():
    session = chat_service.create_session()

    chat_service.save_exchange(
        session_id=session["id"],
        query="Test question",
        answer="Test answer",
        sources=[],
    )

    assert chat_service.delete_session(
        session["id"]
    ) is True

    assert chat_service.get_session(
        session["id"]
    ) is None

    with chat_service.get_connection() as connection:
        count = connection.execute(
            """
            SELECT COUNT(*)
            FROM chat_messages
            WHERE session_id = ?
            """,
            (session["id"],),
        ).fetchone()[0]

    assert count == 0


def test_unknown_session():
    assert chat_service.get_session(
        "invalid-session"
    ) is None

    assert chat_service.delete_session(
        "invalid-session"
    ) is False

    with pytest.raises(KeyError):
        chat_service.save_exchange(
            session_id="invalid-session",
            query="Test question",
            answer="Test answer",
            sources=[],
        )


def test_failed_exchange_rolls_back():
    session = chat_service.create_session()

    with pytest.raises(sqlite3.IntegrityError):
        chat_service.save_exchange(
            session_id=session["id"],
            query="Test question",
            answer=None,
            sources=[],
        )

    restored = chat_service.get_session(
        session["id"]
    )

    assert restored["messages"] == []
    assert restored["title"] == "New Chat"
