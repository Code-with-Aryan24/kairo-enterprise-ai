"""Run once, with FastAPI stopped, BEFORE normal PostgreSQL writes.

Verifies exact API-level parity with the untouched SQLite snapshots. The only
committed diagnostic writes are a temporary chat session and its own messages;
the session is deleted afterwards. Telemetry insertion is rolled back.
Message identity sequences can advance even for rolled-back/deleted messages.
"""
import hashlib
import json
import os
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from unittest.mock import patch
from uuid import uuid4

from app.database import persistence_runtime as runtime
from app.services import analytics_service, chat_service, telemetry_service


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sqlite_readonly(path):
    return closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True))


def legacy_hashes():
    return {
        str(path): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (chat_service.DB_PATH, telemetry_service.DB_PATH)
    }


def verify_role(kind):
    schema = kind
    role = f"kairo_{kind}_writer"
    with runtime.postgres_connection(kind, read_only=True) as connection:
        info = connection.execute("""
            SELECT current_user::text AS username, rolsuper, rolcreatedb,
                   rolcreaterole, rolinherit, rolreplication, rolbypassrls,
                   EXISTS (SELECT 1 FROM pg_auth_members m WHERE m.member = r.oid)
                       AS has_membership
            FROM pg_roles r WHERE rolname = current_user
        """).fetchone()
        require(info["username"] == role, f"Unexpected {kind} role.")
        require(not any(info[k] for k in (
            "rolsuper", "rolcreatedb", "rolcreaterole", "rolinherit",
            "rolreplication", "rolbypassrls", "has_membership",
        )), f"Elevated {kind} role detected.")
        schemas = connection.execute("""
            SELECT nspname,
                   has_schema_privilege(current_user, oid, 'USAGE') AS can_use,
                   has_schema_privilege(current_user, oid, 'CREATE') AS can_create
            FROM pg_namespace
            WHERE nspname IN ('enterprise','knowledge','chat','telemetry','public')
        """).fetchall()
        for row in schemas:
            require(not row["can_create"], f"{kind} role has unexpected schema CREATE.")
            if row["nspname"] != "public":
                require(row["can_use"] == (row["nspname"] == schema),
                        f"{kind} role has incorrect schema access.")
        rows = connection.execute("""
            SELECT n.nspname AS schema_name, c.relname AS table_name,
                   has_table_privilege(current_user,c.oid,'SELECT') AS can_select,
                   has_table_privilege(current_user,c.oid,'INSERT') AS can_insert,
                   has_table_privilege(current_user,c.oid,'UPDATE') AS can_update,
                   has_table_privilege(current_user,c.oid,'DELETE') AS can_delete,
                   has_table_privilege(current_user,c.oid,'TRUNCATE') AS can_truncate,
                   has_table_privilege(current_user,c.oid,'REFERENCES') AS can_reference,
                   has_table_privilege(current_user,c.oid,'TRIGGER') AS can_trigger
            FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname IN ('enterprise','knowledge','chat','telemetry')
              AND c.relkind IN ('r','p')
        """).fetchall()
        expected = (
            {("chat", "chat_sessions"): {"can_select", "can_insert", "can_update", "can_delete"},
             ("chat", "chat_messages"): {"can_select", "can_insert"}}
            if kind == "chat"
            else {("telemetry", "execution_traces"): {"can_select", "can_insert"}}
        )
        found = set()
        for row in rows:
            key = (row["schema_name"], row["table_name"])
            actual = {name for name, value in row.items() if name.startswith("can_") and value}
            require(actual == expected.get(key, set()), f"Unexpected {kind} table permissions: {key}")
            found.add(key)
        require(set(expected) <= found, "Required persistence table missing.")
        if kind == "chat":
            can_use = connection.execute("""
                SELECT has_sequence_privilege(
                    current_user,
                    pg_get_serial_sequence('chat.chat_messages', 'id'),
                    'USAGE'
                ) AS allowed
            """).fetchone()["allowed"]
            require(can_use, "Chat identity sequence USAGE is missing.")
    print(f"PASS | Restricted {kind} role and isolated permissions")


def sqlite_chat_snapshot():
    with sqlite_readonly(chat_service.DB_PATH) as connection:
        connection.row_factory = sqlite3.Row
        sessions = [dict(row) for row in connection.execute("""
            SELECT s.*, (SELECT COUNT(*) FROM chat_messages m
                         WHERE m.session_id = s.id) AS message_count
            FROM chat_sessions s ORDER BY s.updated_at DESC, s.id
        """)]
        details = {}
        for row in sessions:
            session = {k: v for k, v in row.items() if k != "message_count"}
            messages = []
            for raw in connection.execute(
                "SELECT * FROM chat_messages WHERE session_id = ? ORDER BY id",
                (session["id"],),
            ):
                message = dict(raw)
                message["sources"] = json.loads(message.pop("sources_json"))
                orchestration = message.pop("orchestration_json", None)
                message["orchestration"] = json.loads(orchestration) if orchestration is not None else None
                messages.append(message)
            details[session["id"]] = {**session, "messages": messages}
        return sessions, details


def sqlite_trace_snapshot():
    with sqlite_readonly(telemetry_service.DB_PATH) as connection:
        connection.row_factory = sqlite3.Row
        traces = []
        for row in connection.execute("""
            SELECT * FROM execution_traces WHERE created_at >= ''
            ORDER BY created_at DESC, trace_id ASC
        """):
            trace = dict(row)
            trace["timings"] = json.loads(trace.pop("timings_json"))
            trace["counters"] = json.loads(trace.pop("counters_json"))
            traces.append(trace)
        return traces


def verify_history():
    sessions, details = sqlite_chat_snapshot()
    require(chat_service.list_sessions() == sessions, "Chat session list differs from SQLite.")
    for session_id, expected in details.items():
        require(chat_service.get_session(session_id) == expected,
                "Migrated chat messages differ from SQLite.")
    message_count = sum(len(s["messages"]) for s in details.values())
    print(f"PASS | Historical chat parity ({len(sessions)} sessions, {message_count} messages)")

    expected_traces = sqlite_trace_snapshot()
    with patch.object(analytics_service, "BASELINE_START", ""):
        require(analytics_service.get_execution_traces() == expected_traces,
                "Migrated traces differ from SQLite.")
    with patch.dict(os.environ, {"TELEMETRY_DB_BACKEND": "sqlite"}):
        sqlite_summary = analytics_service.get_analytics_summary()
    require(analytics_service.get_analytics_summary() == sqlite_summary,
            "Analytics summary differs between backends.")
    print(f"PASS | Historical telemetry and analytics parity ({len(expected_traces)} traces)")

    highest_id = max((m["id"] for s in details.values() for m in s["messages"]), default=0)
    return sessions, highest_id, sqlite_summary


def verify_chat_lifecycle(sessions, highest_id):
    session_id = None
    try:
        session = chat_service.create_session()
        session_id = session["id"]
        require(session["messages"] == [], "New session is not empty.")
        sources = [{"document_id": "diagnostic", "page_number": 2}]
        metadata = {"selected_agents": ["sap"], "synthetic": True, "unicode": "₹"}
        query = "KAIRO PostgreSQL persistence diagnostic"
        chat_service.save_exchange(
            session_id, query, "Synthetic test answer ₹", sources,
            execution_mode="multi_agent", orchestration=metadata,
        )
        restored = chat_service.get_session(session_id)
        messages = restored["messages"]
        require(len(messages) == 2 and messages[0]["role"] == "user"
                and messages[1]["role"] == "assistant", "Exchange was not saved in order.")
        require(messages[0]["id"] > highest_id and messages[1]["id"] > messages[0]["id"],
                "Identity sequence did not advance beyond migrated IDs.")
        require(restored["title"] == query and messages[1]["sources"] == sources
                and messages[1]["orchestration"] == metadata
                and messages[1]["execution_mode"] == "multi_agent",
                "Chat title, citation, execution mode or JSONB metadata mismatch.")
        print("PASS | Chat creation, atomic exchange, identity and JSONB round-trip")

        # The first INSERT succeeds, the second fails NOT NULL: the transaction
        # must roll back the first insert and leave the session unchanged.
        try:
            chat_service.save_exchange(session_id, "Must roll back", None, [])
        except runtime.PersistenceDatabaseError:
            pass
        else:
            raise RuntimeError("Invalid assistant message was accepted.")
        require(chat_service.get_session(session_id) == restored,
                "Failed exchange was partially committed.")
        print("PASS | Failed exchange rolls back without partial messages")
        chat_service.save_exchange(session_id, "Second question", "Second answer", [])
        updated = chat_service.get_session(session_id)
        require(len(updated["messages"]) == 4 and updated["title"] == query,
                "Second exchange or original title mismatch.")
        print("PASS | Existing session append and title preservation")
    finally:
        if session_id is not None:
            require(chat_service.delete_session(session_id), "Diagnostic session cleanup failed.")
    with runtime.postgres_connection("chat", read_only=True) as connection:
        row = connection.execute(
            "SELECT COUNT(*) AS count FROM chat.chat_messages WHERE session_id = %s",
            (session_id,),
        ).fetchone()
        require(row["count"] == 0, "Diagnostic messages were not cascade-deleted.")
    require(chat_service.get_session(session_id) is None, "Diagnostic session still exists.")
    require(chat_service.list_sessions() == sessions, "Historical session list changed.")
    print("PASS | Cascade deletion and original chat history restored")


class RollbackDiagnostic(Exception):
    pass


def verify_telemetry(summary):
    trace_id = f"kairo-diagnostic-{uuid4().hex}"
    trace = telemetry_service.ExecutionTrace(
        trace_id=trace_id,
        created_at=datetime.now(timezone.utc).isoformat(),
        scope="global", top_k=3,
        outcome="grounded_answer",
        timings={"retrieval": 2.5},
        counters={"retrieval_calls": 1},
    )
    # Use the real restricted writer and real save_trace SQL, but keep the
    # diagnostic in a single outer transaction that is intentionally rolled back.
    try:
        with runtime.postgres_connection("telemetry") as connection:
            @contextmanager
            def same_transaction(kind, *, read_only=False):
                require(kind == "telemetry" and not read_only, "Unexpected diagnostic connection.")
                yield connection

            with patch.object(runtime, "postgres_connection", same_transaction):
                telemetry_service.save_trace(trace)

            row = connection.execute("""
                SELECT * FROM telemetry.execution_traces WHERE trace_id = %s
            """, (trace_id,)).fetchone()
            require(row is not None and row["timings_json"] == trace.timings
                    and row["counters_json"] == trace.counters
                    and row["outcome"] == trace.outcome
                    and row["total_latency_ms"] >= 0,
                    "Telemetry insertion or JSONB round-trip failed.")
            raise RollbackDiagnostic
    except RollbackDiagnostic:
        pass
    with runtime.postgres_connection("telemetry", read_only=True) as connection:
        row = connection.execute(
            "SELECT COUNT(*) AS count FROM telemetry.execution_traces WHERE trace_id = %s",
            (trace_id,),
        ).fetchone()
    require(row["count"] == 0, "Synthetic telemetry trace was committed.")
    require(analytics_service.get_analytics_summary() == summary,
            "Analytics changed after the telemetry rollback.")
    print("PASS | Telemetry insert, JSONB and rollback; analytics unchanged")


def main():
    require(runtime.selected_backend("chat") == "postgresql"
            and runtime.selected_backend("telemetry") == "postgresql",
            "Set CHAT_DB_BACKEND and TELEMETRY_DB_BACKEND to postgresql.")
    hashes = legacy_hashes()
    verify_role("chat")
    verify_role("telemetry")
    sessions, highest_id, summary = verify_history()
    verify_chat_lifecycle(sessions, highest_id)
    verify_telemetry(summary)
    require(legacy_hashes() == hashes, "Original SQLite snapshots changed.")
    print("PASS | Original SQLite files unchanged")
    print("\nPOSTGRESQL PERSISTENCE DIAGNOSTIC PASSED")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"FAILED | {type(exc).__name__}")
        if isinstance(exc, (RuntimeError, runtime.PersistenceDatabaseError)):
            print(str(exc))
        print("Stop the backend; check counts and any diagnostic session before retrying.")
        raise SystemExit(1) from None
