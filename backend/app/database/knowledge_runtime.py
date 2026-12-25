"""Read-only PostgreSQL retrieval adapter during staged knowledge cutover."""
import json
import math
import os
from contextlib import contextmanager

from dotenv import dotenv_values
from app.database.postgres_db import BACKEND_DIR


class KnowledgeDatabaseError(RuntimeError):
    """Sanitized knowledge backend failure."""


def settings():
    return {**dotenv_values(BACKEND_DIR / ".env"), **os.environ}


def storage_backend():
    mode = (settings().get("KNOWLEDGE_STORAGE_BACKEND") or "json").strip().lower()
    if mode not in {"json", "postgresql"}:
        raise KnowledgeDatabaseError("Invalid KNOWLEDGE_STORAGE_BACKEND.")
    return mode


def selected_backend():
    mode = (settings().get("KNOWLEDGE_RETRIEVAL_BACKEND") or "json").strip().lower()
    if mode not in {"json", "postgresql"}:
        raise KnowledgeDatabaseError("Invalid KNOWLEDGE_RETRIEVAL_BACKEND.")
    if storage_backend() == "postgresql" and mode != "postgresql":
        raise KnowledgeDatabaseError("PostgreSQL document storage requires PostgreSQL retrieval.")
    return mode


def reader_options():
    config = settings()
    password = config.get("POSTGRES_KNOWLEDGE_PASSWORD")
    if not password:
        raise KnowledgeDatabaseError("POSTGRES_KNOWLEDGE_PASSWORD is not configured.")
    user = config.get("POSTGRES_KNOWLEDGE_USER", "kairo_knowledge_reader")
    if user != "kairo_knowledge_reader" or user == config.get("POSTGRES_USER", "kairo_admin"):
        raise KnowledgeDatabaseError("A dedicated knowledge reader is required.")
    try:
        port = int(config.get("POSTGRES_PORT", "5433"))
        if not 1 <= port <= 65535:
            raise ValueError
    except (ValueError, TypeError):
        raise KnowledgeDatabaseError("Invalid PostgreSQL port.") from None
    return dict(host=config.get("POSTGRES_HOST", "127.0.0.1"), port=port,
                dbname=config.get("POSTGRES_DB", "kairo"), user=user,
                password=password, connect_timeout=5,
                application_name="kairo_knowledge_reader")


@contextmanager
def postgres_reader():
    import psycopg
    from psycopg.rows import dict_row
    try:
        with psycopg.connect(**reader_options(), row_factory=dict_row) as connection:
            connection.execute("SET TRANSACTION READ ONLY")
            connection.execute("SET LOCAL statement_timeout TO '10s'")
            yield connection
    except psycopg.Error:
        raise KnowledgeDatabaseError("PostgreSQL knowledge retrieval failed.") from None


def vector_parameter(query_vector):
    """Bind input as vector text, avoiding adapter-specific return types."""
    values = [float(x) for x in query_vector]
    if len(values) != 384 or not all(math.isfinite(x) for x in values):
        raise ValueError("PostgreSQL retrieval requires a finite 384-dimensional embedding.")
    return json.dumps(values, separators=(",", ":"), allow_nan=False)


def load_scored_chunks(query_vector, document_id=None, document_ids=None):
    """Read one consistent SQL result; global texts preserve corpus IDF.

    Only scoped rows receive cosine scores. No ANN prefilter, so downstream
    hybrid scoring and adjacent-chunk expansion retain their candidate set.
    Embeddings are never returned to Python.
    """
    if document_id is not None and document_ids is not None:
        raise ValueError("Use document_id or document_ids, not both.")
    scope = [document_id] if document_id is not None else (
        sorted(set(document_ids)) if document_ids is not None else None
    )
    vector = vector_parameter(query_vector)
    zero = not any(float(x) for x in query_vector)
    sql = """
        SELECT c.document_id, c.chunk_id, c.text, c.page_numbers, c.page_segments,
               CASE WHEN (%s::text[] IS NULL OR c.document_id = ANY(%s::text[]))
                    THEN CASE WHEN %s THEN 0.0
                              ELSE 1.0 - (c.embedding OPERATOR(public.<=>) %s::public.vector)
                         END
                    ELSE NULL END AS semantic_score
        FROM knowledge.chunks AS c
        JOIN knowledge.documents AS d ON d.document_id = c.document_id
        WHERE d.indexed
        ORDER BY d.retrieval_position, c.chunk_position
    """
    with postgres_reader() as connection:
        rows = connection.execute(sql, (scope, scope, zero, vector)).fetchall()
    for row in rows:
        value = row["semantic_score"]
        if value is not None:
            if not math.isfinite(value):
                raise KnowledgeDatabaseError("Invalid PostgreSQL cosine score.")
            row["semantic_score"] = float(value)
    return rows
