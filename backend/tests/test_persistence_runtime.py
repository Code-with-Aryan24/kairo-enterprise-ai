"""Offline persistence tests; no PostgreSQL server or live data required."""
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import Mock, patch

from app.database import persistence_runtime as runtime
from app.services import analytics_service, chat_service, telemetry_service


class PersistenceRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.config = {}
        self.enterContext(patch.object(runtime, "settings", return_value=self.config))
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.chat_path = Path(temp) / "chat.db"
        self.telemetry_path = Path(temp) / "telemetry.db"
        self.enterContext(patch.object(chat_service, "DB_PATH", self.chat_path))
        self.enterContext(patch.object(telemetry_service, "DB_PATH", self.telemetry_path))
        self.enterContext(patch.object(analytics_service, "BASELINE_START", ""))

    def postgres(self, kind, connection, *, read_only=None):
        self.config[f"{kind.upper()}_DB_BACKEND"] = "postgresql"

        @contextmanager
        def connect(actual_kind, *, read_only=False):
            self.assertEqual(actual_kind, kind)
            if expected_read_only is not None:
                self.assertEqual(read_only, expected_read_only)
            yield connection

        expected_read_only = read_only
        self.enterContext(patch.object(runtime, "postgres_connection", connect))
        self.enterContext(patch.object(runtime, "jsonb", side_effect=lambda value: value))

    def test_backend_selection_defaults_and_independence(self):
        self.assertEqual(runtime.selected_backend("chat"), "sqlite")
        self.assertEqual(runtime.selected_backend("telemetry"), "sqlite")
        self.config["CHAT_DB_BACKEND"] = " PostgreSQL "
        self.assertEqual(runtime.selected_backend("chat"), "postgresql")
        self.assertEqual(runtime.selected_backend("telemetry"), "sqlite")

    def test_invalid_backend_fails_closed(self):
        self.config["TELEMETRY_DB_BACKEND"] = "postgres"
        with self.assertRaises(runtime.PersistenceDatabaseError):
            runtime.selected_backend("telemetry")

    def test_connection_uses_dedicated_roles(self):
        self.config.update(POSTGRES_CHAT_PASSWORD="example-chat",
                           POSTGRES_TELEMETRY_PASSWORD="example-telemetry",
                           POSTGRES_PASSWORD="unused-admin")
        chat = runtime.connection_options("chat")
        telemetry = runtime.connection_options("telemetry")
        self.assertEqual(chat["user"], "kairo_chat_writer")
        self.assertEqual(telemetry["user"], "kairo_telemetry_writer")
        self.assertEqual(chat["password"], "example-chat")
        self.assertEqual(telemetry["password"], "example-telemetry")
        self.assertEqual(chat["port"], 5433)

    def test_reject_admin_or_other_writer(self):
        self.config.update(POSTGRES_CHAT_PASSWORD="example-chat")
        for role in ("kairo_admin", "kairo_telemetry_writer"):
            self.config["POSTGRES_CHAT_USER"] = role
            with self.assertRaises(runtime.PersistenceDatabaseError):
                runtime.connection_options("chat")

    def test_missing_password_and_invalid_port(self):
        with self.assertRaises(runtime.PersistenceDatabaseError):
            runtime.connection_options("chat")
        self.config["POSTGRES_CHAT_PASSWORD"] = "example"
        for port in ("wrong", "0", "65536"):
            self.config["POSTGRES_PORT"] = port
            with self.assertRaises(runtime.PersistenceDatabaseError):
                runtime.connection_options("chat")

    def test_sqlite_chat_exchange_contract(self):
        session = chat_service.create_session()
        session_id = session["id"]
        chat_service.save_exchange(
            session_id, "First question", "Answer", [{"page_number": 2}],
            execution_mode="multi_agent", orchestration={"selected_agents": ["sap"]},
        )
        chat_service.save_exchange(session_id, "Second question", "Answer 2", [])
        restored = chat_service.get_session(session_id)
        self.assertEqual(restored["title"], "First question")
        self.assertEqual(len(restored["messages"]), 4)
        self.assertEqual(restored["messages"][1]["sources"], [{"page_number": 2}])
        self.assertEqual(restored["messages"][1]["orchestration"], {"selected_agents": ["sap"]})
        self.assertEqual(chat_service.list_sessions()[0]["message_count"], 4)
        self.assertTrue(chat_service.delete_session(session_id))
        self.assertIsNone(chat_service.get_session(session_id))

    def test_postgres_create_returns_session_shape(self):
        connection = Mock()
        connection.execute.return_value.fetchone.return_value = {
            "id": "session", "title": "New Chat", "document_id": None,
            "created_at": "timestamp", "updated_at": "timestamp",
        }
        self.postgres("chat", connection, read_only=False)
        result = chat_service.create_session()
        self.assertEqual(result["messages"], [])
        self.assertIn("INSERT INTO chat.chat_sessions", connection.execute.call_args.args[0])
        self.assertFalse(self.chat_path.exists())

    def test_postgres_list_uses_count_query(self):
        connection = Mock()
        connection.execute.return_value.fetchall.return_value = [
            {"id": "session", "message_count": 2},
        ]
        self.postgres("chat", connection, read_only=True)
        self.assertEqual(chat_service.list_sessions(), [{"id": "session", "message_count": 2}])
        self.assertIn("COUNT(*)", connection.execute.call_args.args[0])
        self.assertFalse(self.chat_path.exists())

    def test_postgres_jsonb_already_decoded(self):
        connection = Mock()
        connection.execute.return_value.fetchone.return_value = {"id": "session"}
        connection.execute.return_value.fetchall.return_value = [
            {"id": 1, "sources_json": [], "orchestration_json": None},
            {"id": 2, "sources_json": [{"page_number": 2}],
             "orchestration_json": {"selected_agents": ["sap"]}},
        ]
        self.postgres("chat", connection, read_only=True)
        result = chat_service.get_session("session")
        self.assertEqual(result["messages"][1]["sources"], [{"page_number": 2}])
        self.assertEqual(result["messages"][1]["orchestration"], {"selected_agents": ["sap"]})
        self.assertIsNone(result["messages"][0]["orchestration"])
        self.assertNotIn("sources_json", result["messages"][1])
        self.assertFalse(self.chat_path.exists())

    def test_postgres_save_locks_session_and_writes_both_roles(self):
        connection = Mock()
        connection.execute.return_value.fetchone.side_effect = [{"id": "session"}, {"count": 0}]
        self.postgres("chat", connection, read_only=False)
        chat_service.save_exchange(
            "session", "First question", "Answer", [{"page_number": 2}],
            execution_mode="multi_agent", orchestration={"selected_agents": ["sap"]},
        )
        calls = connection.execute.call_args_list
        self.assertIn("FOR UPDATE", calls[0].args[0])
        self.assertEqual(calls[2].args[1][1], "user")
        self.assertEqual(calls[3].args[1][1], "assistant")
        self.assertEqual(calls[3].args[1][5], [{"page_number": 2}])
        self.assertEqual(calls[3].args[1][8], {"selected_agents": ["sap"]})
        self.assertIn("SET title", calls[4].args[0])
        self.assertIn("SET updated_at", calls[5].args[0])
        self.assertFalse(self.chat_path.exists())

    def test_postgres_missing_session_does_not_insert_messages(self):
        connection = Mock()
        connection.execute.return_value.fetchone.return_value = None
        self.postgres("chat", connection, read_only=False)
        with self.assertRaises(KeyError):
            chat_service.save_exchange("missing", "Query", "Answer", [])
        self.assertEqual(connection.execute.call_count, 1)

    def test_postgres_delete_delegates_to_cascade(self):
        connection = Mock()
        connection.execute.return_value.rowcount = 1
        self.postgres("chat", connection, read_only=False)
        self.assertTrue(chat_service.delete_session("session"))
        self.assertIn("DELETE FROM chat.chat_sessions", connection.execute.call_args.args[0])
        self.assertEqual(connection.execute.call_count, 1)

    def test_postgres_unavailable_no_sqlite_fallback(self):
        self.config["CHAT_DB_BACKEND"] = "postgresql"
        with patch.object(runtime, "postgres_connection",
                          side_effect=runtime.PersistenceDatabaseError("Unavailable")):
            with self.assertRaises(runtime.PersistenceDatabaseError):
                chat_service.create_session()
        self.assertFalse(self.chat_path.exists())

    def test_postgres_trace_jsonb_insert(self):
        connection = Mock()
        self.postgres("telemetry", connection, read_only=False)
        trace = telemetry_service.ExecutionTrace("test-id", "timestamp", "global", 3,
                                                timings={"retrieval": 1.23456},
                                                counters={"retrieval_calls": 1})
        telemetry_service.save_trace(trace)
        statement, values = connection.execute.call_args.args
        self.assertIn("INSERT INTO telemetry.execution_traces", statement)
        self.assertEqual(values[6], {"retrieval": 1.235})
        self.assertEqual(values[7], {"retrieval_calls": 1})
        self.assertFalse(self.telemetry_path.exists())

    def test_postgres_telemetry_failure_does_not_break_chat(self):
        self.config["TELEMETRY_DB_BACKEND"] = "postgresql"
        with patch.object(runtime, "postgres_connection",
                          side_effect=runtime.PersistenceDatabaseError("Unavailable")):
            with telemetry_service.execution_trace():
                telemetry_service.increment_counter("retrieval_calls")
                telemetry_service.set_outcome("grounded_answer")
        self.assertIsNone(telemetry_service.get_current_trace())
        self.assertFalse(self.telemetry_path.exists())

    def test_postgres_analytics_preserves_summary_contract(self):
        connection = Mock()
        connection.execute.return_value.fetchall.return_value = [{
            "trace_id": "test-id", "created_at": "2026-12-24T12:00:00+00:00",
            "scope": "global", "top_k": 3, "outcome": "grounded_answer",
            "total_latency_ms": 3.0,
            "timings_json": {"retrieval": 2.5},
            "counters_json": {"retrieval_calls": 1},
            "error_type": None,
        }]
        self.postgres("telemetry", connection, read_only=True)
        summary = analytics_service.get_analytics_summary()
        self.assertEqual(summary["total_executions"], 1)
        self.assertEqual(summary["grounded_answers"], 1)
        self.assertEqual(summary["retrieval_calls"], 1)
        self.assertEqual(summary["stage_metrics"]["retrieval"]["average_ms"], 2.5)
        self.assertIn("WHERE created_at >= %s", connection.execute.call_args.args[0])
        self.assertFalse(self.telemetry_path.exists())
