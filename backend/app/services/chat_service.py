
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


DB_PATH = Path("storage/chat_history.db")


def utc_now():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(
        str(DB_PATH),
        timeout=10,
    )

    connection.row_factory = sqlite3.Row

    try:
        connection.execute("PRAGMA foreign_keys = ON")
        yield connection
        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def initialize_database():
    with get_connection() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS chat_sessions (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL DEFAULT 'New Chat',
                document_id TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL
                    CHECK(role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                document_id TEXT,
                scope_label TEXT NOT NULL,
                sources_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,

                FOREIGN KEY (session_id)
                    REFERENCES chat_sessions(id)
                    ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS
                idx_chat_messages_session
            ON chat_messages(session_id, id);
            """
        )


def create_session(document_id=None):
    initialize_database()

    session_id = str(uuid4())
    timestamp = utc_now()

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO chat_sessions (
                id, title, document_id,
                created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                session_id,
                "New Chat",
                document_id,
                timestamp,
                timestamp,
            ),
        )

    return get_session(session_id)


def list_sessions():
    initialize_database()

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT
                s.*,
                (
                    SELECT COUNT(*)
                    FROM chat_messages m
                    WHERE m.session_id = s.id
                ) AS message_count
            FROM chat_sessions s
            ORDER BY s.updated_at DESC, s.id
            """
        ).fetchall()

        return [dict(row) for row in rows]


def get_session(session_id):
    initialize_database()

    with get_connection() as connection:
        session = connection.execute(
            """
            SELECT *
            FROM chat_sessions
            WHERE id = ?
            """,
            (session_id,),
        ).fetchone()

        if session is None:
            return None

        rows = connection.execute(
            """
            SELECT *
            FROM chat_messages
            WHERE session_id = ?
            ORDER BY id ASC
            """,
            (session_id,),
        ).fetchall()

        messages = []

        for row in rows:
            message = dict(row)

            message["sources"] = json.loads(
                message.pop("sources_json")
            )

            messages.append(message)

        result = dict(session)
        result["messages"] = messages

        return result


def build_title(query):
    title = " ".join(query.split())

    if len(title) > 60:
        return title[:57].rstrip() + "..."

    return title or "New Chat"


def save_exchange(
    session_id,
    query,
    answer,
    sources,
    document_id=None,
    scope_label="All Enterprise Knowledge",
):
    initialize_database()

    timestamp = utc_now()

    with get_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")

        session = connection.execute(
            """
            SELECT id
            FROM chat_sessions
            WHERE id = ?
            """,
            (session_id,),
        ).fetchone()

        if session is None:
            raise KeyError("Chat session not found.")

        message_count = connection.execute(
            """
            SELECT COUNT(*)
            FROM chat_messages
            WHERE session_id = ?
            """,
            (session_id,),
        ).fetchone()[0]

        connection.executemany(
            """
            INSERT INTO chat_messages (
                session_id,
                role,
                content,
                document_id,
                scope_label,
                sources_json,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    session_id,
                    "user",
                    query,
                    document_id,
                    scope_label,
                    "[]",
                    timestamp,
                ),
                (
                    session_id,
                    "assistant",
                    answer,
                    document_id,
                    scope_label,
                    json.dumps(
                        sources,
                        ensure_ascii=False,
                    ),
                    timestamp,
                ),
            ],
        )

        if message_count == 0:
            connection.execute(
                """
                UPDATE chat_sessions
                SET title = ?
                WHERE id = ?
                """,
                (build_title(query), session_id),
            )

        connection.execute(
            """
            UPDATE chat_sessions
            SET updated_at = ?,
                document_id = ?
            WHERE id = ?
            """,
            (
                timestamp,
                document_id,
                session_id,
            ),
        )


def delete_session(session_id):
    initialize_database()

    with get_connection() as connection:
        cursor = connection.execute(
            """
            DELETE FROM chat_sessions
            WHERE id = ?
            """,
            (session_id,),
        )

        return cursor.rowcount > 0
