"""PostgreSQL-authoritative document metadata and vector lifecycle."""
import json
import math
import struct
from contextlib import contextmanager

from app.database import knowledge_runtime as runtime

KnowledgeDatabaseError = runtime.KnowledgeDatabaseError
MODEL = "sentence-transformers/all-MiniLM-L6-v2"
WRITE_LOCK = 11042026


class DuplicateDocument(RuntimeError):
    pass


def writer_options():
    config = runtime.settings()
    password = config.get("POSTGRES_KNOWLEDGE_WRITER_PASSWORD")
    user = config.get("POSTGRES_KNOWLEDGE_WRITER_USER", "kairo_knowledge_writer")
    if not password or user != "kairo_knowledge_writer" or user == config.get("POSTGRES_USER", "kairo_admin"):
        raise KnowledgeDatabaseError("Dedicated knowledge writer credentials are required.")
    try:
        port = int(config.get("POSTGRES_PORT", "5433"))
        if not 1 <= port <= 65535:
            raise ValueError
    except (TypeError, ValueError):
        raise KnowledgeDatabaseError("Invalid PostgreSQL port.") from None
    return dict(host=config.get("POSTGRES_HOST", "127.0.0.1"), port=port,
                dbname=config.get("POSTGRES_DB", "kairo"), user=user,
                password=password, connect_timeout=5,
                application_name="kairo_knowledge_writer")


@contextmanager
def postgres_writer():
    import psycopg
    from psycopg.rows import dict_row
    try:
        with psycopg.connect(**writer_options(), row_factory=dict_row) as conn:
            conn.execute("SET LOCAL statement_timeout TO '15s'")
            conn.execute("SET LOCAL lock_timeout TO '5s'")
            # Serialize application writes, including allocation of ordering fields.
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (WRITE_LOCK,))
            yield conn
    except psycopg.Error:
        raise KnowledgeDatabaseError("PostgreSQL document operation failed.") from None


def document_record(row):
    if row is None:
        return None
    result = dict(row["metadata"])
    result["indexed"] = bool(row["indexed"])
    return result


def load_registry():
    with runtime.postgres_reader() as conn:
        rows = conn.execute("""
            SELECT metadata, indexed FROM knowledge.documents
            ORDER BY registry_position
        """).fetchall()
    return [document_record(row) for row in rows]


def validate_chunks(document, chunk_data):
    items = chunk_data.get("chunks")
    if (chunk_data.get("document_id") != document.get("document_id") or
            chunk_data.get("embedding_model") != MODEL or
            chunk_data.get("embedding_dimensions") != 384 or
            not isinstance(items, list) or not items or len(items) != document.get("chunk_count")):
        raise ValueError("Incompatible document chunk payload.")
    seen = set()
    rows = []
    for position, item in enumerate(items):
        key = item["chunk_id"]
        text = item["text"]
        pages = item["page_numbers"]
        segments = item["page_segments"]
        vector = item["embedding"]
        if type(key) is not int or key < 0 or key in seen or not isinstance(text, str) or not text.strip():
            raise ValueError("Invalid chunk identity or text.")
        seen.add(key)
        if not isinstance(pages, list) or not all(type(p) is int and p > 0 for p in pages):
            raise ValueError("Invalid page numbers.")
        if not isinstance(segments, list) or not all(
            isinstance(seg, dict) and type(seg.get("page_number")) is int
            and seg["page_number"] > 0 and isinstance(seg.get("text"), str)
            for seg in segments
        ):
            raise ValueError("Invalid page segments.")
        if pages and segments and set(pages) != {seg["page_number"] for seg in segments}:
            raise ValueError("Page attribution mismatch.")
        parameter = runtime.vector_parameter(vector)
        if not any(float(x) for x in vector):
            raise ValueError("Zero embedding.")
        rows.append((key, position, text, pages, segments, parameter))
    return rows


def insert_document(document, chunk_data):
    """One SQL transaction for the document row and all of its chunks."""
    from psycopg.types.json import Jsonb
    rows = validate_chunks(document, chunk_data)
    header = {k: v for k, v in chunk_data.items() if k != "chunks"}
    with postgres_writer() as conn:
        duplicate = conn.execute("""
            SELECT 1 FROM knowledge.documents WHERE metadata->>'content_hash' = %s LIMIT 1
        """, (document["content_hash"],)).fetchone()
        if duplicate:
            raise DuplicateDocument("Identical PDF already registered.")
        positions = conn.execute("""
            SELECT COALESCE(MAX(registry_position), -1) + 1 AS registry_position,
                   COALESCE(MAX(retrieval_position), -1) + 1 AS retrieval_position
            FROM knowledge.documents
        """).fetchone()
        conn.execute("""
            INSERT INTO knowledge.documents (
                document_id, registry_position, filename, indexed, indexed_chunk_count,
                source_chunk_filename, retrieval_position, metadata, chunk_file_metadata
            ) VALUES (%s, %s, %s, TRUE, %s, %s, %s, %s, %s)
        """, (document["document_id"], positions["registry_position"], document["filename"],
              len(rows), document["chunk_filename"], positions["retrieval_position"],
              Jsonb(document), Jsonb(header)))
        with conn.cursor() as cursor:
            cursor.executemany("""
                INSERT INTO knowledge.chunks (
                    document_id, chunk_id, chunk_position, text, page_numbers, page_segments,
                    embedding, extra_metadata
                ) VALUES (%s,%s,%s,%s,%s,%s,%s::public.vector,%s)
            """, [(document["document_id"], key, pos, text, pages, Jsonb(segments), vector, Jsonb({}))
                  for key, pos, text, pages, segments, vector in rows])
    return {**document, "indexed": True}


def update_metadata(document_id, key, value):
    from psycopg.types.json import Jsonb
    if key not in ("domains", "classification"):
        raise ValueError("Unsupported document metadata field.")
    with postgres_writer() as conn:
        row = conn.execute("""
            UPDATE knowledge.documents
            SET metadata = jsonb_set(metadata, %s::text[], %s, true)
            WHERE document_id = %s
            RETURNING metadata, indexed
        """, ([key], Jsonb(value), document_id)).fetchone()
    return document_record(row)


def load_embeddings(document_id):
    """Read typed vectors without depending on pgvector adapter return object."""
    with runtime.postgres_reader() as conn:
        rows = conn.execute("""
            SELECT c.embedding::text AS embedding_text
            FROM knowledge.chunks c JOIN knowledge.documents d USING (document_id)
            WHERE c.document_id=%s AND d.indexed ORDER BY c.chunk_position
        """, (document_id,)).fetchall()
    # PostgreSQL's vector text round-trips to float32, not necessarily float64.
    vectors = []
    for row in rows:
        values = json.loads(row["embedding_text"])
        values = [struct.unpack("!f", struct.pack("!f", x))[0] for x in values]
        if len(values) != 384 or not all(math.isfinite(x) for x in values):
            raise KnowledgeDatabaseError("Invalid stored embedding.")
        vectors.append(values)
    return vectors


def delete_document(document_id):
    """Commit deletion and the ON DELETE CASCADE before disk cleanup."""
    with postgres_writer() as conn:
        row = conn.execute("""
            DELETE FROM knowledge.documents WHERE document_id=%s RETURNING document_id
        """, (document_id,)).fetchone()
    return row is not None
