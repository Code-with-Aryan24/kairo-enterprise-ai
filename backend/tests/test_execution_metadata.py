import json
import sqlite3
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import chat as chat_api
from app.services import chat_service


ORCHESTRATION = {
    'strategy': 'weighted_keyword',
    'reason': 'Multiple domains matched.',
    'routing_scores': {'hr': 3, 'finance': 3},
    'selected_agents': ['hr', 'finance'],
    'agents': [
        {'agent_id': agent, 'retrieved_chunks': 2,
         'eligible_document_count': 1, 'fallback_used': False,
         'fallback_reason': None}
        for agent in ('hr', 'finance')
    ],
    'evidence': {'retrieved_count': 4, 'unique_count': 2,
                 'duplicates_removed': 2, 'final_context_count': 2},
    'context_budget': 3,
}
SOURCES = [{'document_id': 'doc-001', 'chunk_id': 0,
            'page_numbers': [1], 'score': 0.85,
            'supporting_text': ['Annual leave is 24 days.']}]


@pytest.fixture(autouse=True)
def isolated_database(tmp_path, monkeypatch):
    path = tmp_path / 'metadata_test.db'
    monkeypatch.setattr(chat_service, 'DB_PATH', path)
    return path


def test_legacy_database_migration(isolated_database):
    # Recreate the pre-metadata schema, not the current schema.
    with sqlite3.connect(isolated_database) as conn:
        conn.executescript('''
            CREATE TABLE chat_sessions (
                id TEXT PRIMARY KEY, title TEXT NOT NULL,
                document_id TEXT, created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL, role TEXT NOT NULL,
                content TEXT NOT NULL, document_id TEXT,
                scope_label TEXT, sources_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(session_id) REFERENCES chat_sessions(id)
                    ON DELETE CASCADE
            );
        ''')
        stamp = '2026-12-01T00:00:00+00:00'
        conn.execute('INSERT INTO chat_sessions VALUES (?, ?, ?, ?, ?)',
                     ('legacy', 'Old question', 'doc-001', stamp, stamp))
        for role, content, sources in [('user', 'Old question', []),
                                       ('assistant', 'Old answer', SOURCES)]:
            conn.execute('''INSERT INTO chat_messages
                (session_id, role, content, document_id, scope_label,
                 sources_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)''',
                ('legacy', role, content, 'doc-001', 'Policy.pdf',
                 json.dumps(sources), stamp))
    chat_service.initialize_database()
    restored = chat_service.get_session('legacy')
    assert restored['title'] == 'Old question'
    assert len(restored['messages']) == 2
    assert restored['messages'][1]['content'] == 'Old answer'
    assert restored['messages'][1]['sources'] == SOURCES
    for message in restored['messages']:
        assert message['execution_mode'] is None
        assert message['orchestration'] is None
    chat_service.save_exchange(session_id='legacy', query='New question',
                               answer='New answer', sources=SOURCES,
                               execution_mode='multi_agent',
                               orchestration=ORCHESTRATION)
    assert len(chat_service.get_session('legacy')['messages']) == 4


def test_migration_is_idempotent(isolated_database):
    chat_service.initialize_database()
    chat_service.initialize_database()
    with sqlite3.connect(isolated_database) as conn:
        columns = [row[1] for row in conn.execute('PRAGMA table_info(chat_messages)')]
    assert columns.count('execution_mode') == 1
    assert columns.count('orchestration_json') == 1


def test_multi_agent_metadata_round_trip():
    session = chat_service.create_session()
    chat_service.save_exchange(session_id=session['id'], query='Leave and expenses',
                               answer='Policy answer', sources=SOURCES,
                               execution_mode='multi_agent', orchestration=ORCHESTRATION)
    chat_service.initialize_database()
    user, assistant = chat_service.get_session(session['id'])['messages']
    assert user['execution_mode'] is None
    assert user['orchestration'] is None
    assert assistant['execution_mode'] == 'multi_agent'
    assert assistant['orchestration'] == ORCHESTRATION
    assert assistant['sources'] == SOURCES


def test_mixed_execution_modes():
    session = chat_service.create_session()
    for mode, metadata in [('multi_agent', ORCHESTRATION), ('standard', None)]:
        chat_service.save_exchange(session_id=session['id'], query=mode,
                                   answer='Policy answer', sources=SOURCES,
                                   execution_mode=mode, orchestration=metadata)
    messages = chat_service.get_session(session['id'])['messages']
    assert len(messages) == 4
    assert [m['execution_mode'] for m in messages] == [None, 'multi_agent', None, 'standard']
    assert [m['orchestration'] for m in messages] == [None, ORCHESTRATION, None, None]


def test_metadata_exchange_rollback():
    session = chat_service.create_session()
    with pytest.raises(sqlite3.IntegrityError):
        chat_service.save_exchange(session_id=session['id'], query='Failed question',
                                   answer=None, sources=SOURCES,
                                   execution_mode='multi_agent', orchestration=ORCHESTRATION)
    restored = chat_service.get_session(session['id'])
    assert restored['messages'] == []
    assert restored['title'] == 'New Chat'


def test_api_metadata_round_trip(monkeypatch):
    multi = Mock(return_value={'answer': 'Policy answer', 'sources': SOURCES,
                              'orchestration': ORCHESTRATION})
    standard = Mock(return_value={'answer': 'Standard answer', 'sources': SOURCES})
    monkeypatch.setattr(chat_api, 'execute_multi_agent', multi)
    monkeypatch.setattr(chat_api, 'generate_rag_answer', standard)
    app = FastAPI()
    app.include_router(chat_api.router)
    with TestClient(app) as client:
        created = client.post('/api/chat/sessions', json={'document_id': None})
        assert created.status_code == 201
        session_id = created.json()['id']
        for mode, metadata in [('multi_agent', ORCHESTRATION), ('standard', None)]:
            response = client.post('/api/chat', json={
                'query': 'Policy question', 'session_id': session_id,
                'execution_mode': mode})
            assert response.status_code == 200
            assert response.json()['execution_mode'] == mode
            assert response.json()['orchestration'] == metadata
            restored = client.get(f'/api/chat/sessions/{session_id}')
            assert restored.status_code == 200
            message = restored.json()['messages'][-1]
            assert message['execution_mode'] == mode
            assert message['orchestration'] == metadata
            assert message['sources'] == response.json()['sources']
            assert message['content'] == response.json()['answer']
        assert len(restored.json()['messages']) == 4
        assert restored.json()['messages'][1]['orchestration'] == ORCHESTRATION
    multi.assert_called_once()
    standard.assert_called_once()
