"""PostgreSQL implementations of the existing chat persistence contracts."""
from app.database import persistence_runtime as runtime


def initialize_database():
    # The migration creates the tables; runtime roles cannot perform DDL.
    with runtime.postgres_connection("chat", read_only=True) as connection:
        connection.execute("SELECT 1 FROM chat.chat_sessions LIMIT 0")
        connection.execute("SELECT 1 FROM chat.chat_messages LIMIT 0")


def create_session(session_id, timestamp, document_id):
    with runtime.postgres_connection("chat") as connection:
        session = connection.execute(
            """
            INSERT INTO chat.chat_sessions
                (id, title, document_id, created_at, updated_at)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING id, title, document_id, created_at, updated_at
            """,
            (session_id, "New Chat", document_id, timestamp, timestamp),
        ).fetchone()
        return {**session, "messages": []}


def list_sessions():
    with runtime.postgres_connection("chat", read_only=True) as connection:
        rows = connection.execute(
            """
            SELECT s.*, (
                SELECT COUNT(*) FROM chat.chat_messages m
                WHERE m.session_id = s.id
            ) AS message_count
            FROM chat.chat_sessions s
            ORDER BY s.updated_at DESC, s.id
            """
        ).fetchall()
        return [dict(row) for row in rows]


def get_session(session_id):
    # The repeatable-read transaction keeps the session and messages consistent.
    with runtime.postgres_connection("chat", read_only=True) as connection:
        session = connection.execute(
            "SELECT * FROM chat.chat_sessions WHERE id = %s",
            (session_id,),
        ).fetchone()
        if session is None:
            return None
        rows = connection.execute(
            "SELECT * FROM chat.chat_messages WHERE session_id = %s ORDER BY id ASC",
            (session_id,),
        ).fetchall()

        messages = []
        for row in rows:
            message = dict(row)
            # psycopg decodes JSONB; do not json.loads() the decoded objects.
            message["sources"] = message.pop("sources_json")
            message["orchestration"] = message.pop("orchestration_json", None)
            messages.append(message)
        return {**session, "messages": messages}


def save_exchange(
    session_id, query, answer, sources, document_id, scope_label,
    execution_mode, orchestration, *, utc_now, build_title,
):
    with runtime.postgres_connection("chat") as connection:
        # Replaces SQLite BEGIN IMMEDIATE with a lock on the specific session.
        # Concurrent exchanges and deletion of this session are serialized.
        session = connection.execute(
            "SELECT id FROM chat.chat_sessions WHERE id = %s FOR UPDATE",
            (session_id,),
        ).fetchone()
        if session is None:
            raise KeyError("Chat session not found.")

        timestamp = utc_now()
        count = connection.execute(
            "SELECT COUNT(*) AS count FROM chat.chat_messages WHERE session_id = %s",
            (session_id,),
        ).fetchone()["count"]
        statement = """
            INSERT INTO chat.chat_messages (
                session_id, role, content, document_id, scope_label,
                sources_json, created_at, execution_mode, orchestration_json
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """
        # Both messages and the session update commit together, or all roll back.
        connection.execute(statement, (
            session_id, "user", query, document_id, scope_label,
            runtime.jsonb([]), timestamp, None, None,
        ))
        connection.execute(statement, (
            session_id, "assistant", answer, document_id, scope_label,
            runtime.jsonb(sources), timestamp, execution_mode,
            runtime.jsonb(orchestration) if orchestration is not None else None,
        ))
        if count == 0:
            connection.execute(
                "UPDATE chat.chat_sessions SET title = %s WHERE id = %s",
                (build_title(query), session_id),
            )
        connection.execute(
            "UPDATE chat.chat_sessions SET updated_at = %s, document_id = %s WHERE id = %s",
            (timestamp, document_id, session_id),
        )


def delete_session(session_id):
    with runtime.postgres_connection("chat") as connection:
        result = connection.execute(
            "DELETE FROM chat.chat_sessions WHERE id = %s",
            (session_id,),
        )
        # ON DELETE CASCADE removes messages without direct DELETE permission.
        return result.rowcount > 0
