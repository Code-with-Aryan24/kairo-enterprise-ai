"""Stage the existing JSON knowledge base in PostgreSQL without switching retrieval."""
import argparse
import hashlib
import json
import math
import struct
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile, ZIP_DEFLATED

from app.database.postgres_db import get_admin_connection

BACKEND_DIR = Path(__file__).resolve().parent
STORAGE = BACKEND_DIR / "storage"
SCHEMA = BACKEND_DIR / "app" / "database" / "knowledge_schema.sql"
MODEL = "sentence-transformers/all-MiniLM-L6-v2"
DIMENSION = 384
CHUNK_KEYS = {"chunk_id", "text", "page_numbers", "page_segments", "embedding"}


class MigrationError(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise MigrationError(message)


def decode_json(raw, location):
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, f"Duplicate JSON key in {location}.")
            result[key] = value
        return result

    def invalid_constant(_):
        raise MigrationError(f"Nonfinite JSON value in {location}.")

    try:
        return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=pairs,
                          parse_constant=invalid_constant)
    except (ValueError, UnicodeError):
        raise MigrationError(f"Invalid JSON in {location}.") from None


def source_files(storage):
    """Capture registry and every chunk-directory file while the app is stopped."""
    storage = Path(storage)
    registry = storage / "registry.json"
    require(registry.is_file() and not registry.is_symlink(), "Registry missing or unsafe.")
    directory = storage / "chunks"
    require(directory.is_dir() and not directory.is_symlink(), "Chunks directory missing or unsafe.")
    files = {"registry.json": registry.read_bytes()}
    for path in directory.iterdir():
        if path.is_file():
            require(not path.is_symlink(), "Unsafe symlink in chunk storage.")
            files[f"chunks/{path.name}"] = path.read_bytes()
    return files


def fingerprint(files):
    return {name: hashlib.sha256(raw).hexdigest() for name, raw in files.items()}


def backup_files(files, directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = directory / f"knowledge_pre_postgres_{stamp}_{uuid4().hex[:8]}.zip"
    with ZipFile(path, "x", ZIP_DEFLATED) as archive:
        for name, raw in files.items():
            archive.writestr(name, raw)
        archive.writestr("sha256_manifest.json", json.dumps(fingerprint(files), indent=2))
    with ZipFile(path) as archive:
        require(archive.testzip() is None, "Backup ZIP integrity check failed.")
        require(fingerprint({name: archive.read(name) for name in files}) == fingerprint(files),
                "Backup byte verification failed.")
    return path


def float32(value):
    return struct.unpack("!f", struct.pack("!f", value))[0]


def normalize_vector(value):
    require(isinstance(value, list) and len(value) == DIMENSION, "Embedding dimension is not 384.")
    require(all(type(item) in (int, float) and math.isfinite(item) for item in value),
            "Embedding contains invalid numbers.")
    try:
        converted = [float32(item) for item in value]
    except (OverflowError, struct.error):
        raise MigrationError("Embedding is out of float32 range.") from None
    require(all(math.isfinite(item) for item in converted) and any(converted),
            "Embedding is nonfinite or zero.")
    error = max(abs(a - b) for a, b in zip(value, converted))
    return converted, error


def prepare_snapshot(files):
    registry = decode_json(files["registry.json"], "registry")
    require(isinstance(registry, list), "Registry is not a list.")
    active = [name for name in files if name.startswith("chunks/") and
              name.endswith(".json") and not name.endswith(".backup.json")]
    active_order = {name: i for i, name in enumerate(active)}
    consumed, ids = set(), set()
    documents, chunks = [], []
    max_error = 0.0
    for position, doc in enumerate(registry):
        require(isinstance(doc, dict), "Invalid registry document.")
        doc_id = doc.get("document_id")
        filename = doc.get("filename")
        require(isinstance(doc_id, str) and bool(doc_id.strip()) and doc_id not in ids,
                f"Missing or duplicate document ID at registry position {position}.")
        require(isinstance(filename, str) and bool(filename.strip()), f"Missing filename at position {position}.")
        ids.add(doc_id)
        chunk_filename = doc.get("chunk_filename") or f"{doc_id}.json"
        require(isinstance(chunk_filename, str) and "/" not in chunk_filename and
                "\\" not in chunk_filename and chunk_filename not in (".", ".."),
                f"Unsafe chunk filename at registry position {position}.")
        name = "chunks/" + chunk_filename
        count = doc.get("chunk_count", 0) or 0
        require(type(count) is int and count >= 0, f"Invalid chunk count at position {position}.")
        chunk_meta = None
        source_name = None
        retrieval_position = None
        actual_count = 0

        if name in files:
            require(name in active_order, f"Registry refers to an excluded chunk file at position {position}.")
            require(name not in consumed, "Multiple documents reference the same chunk file.")
            consumed.add(name)
            source_name = chunk_filename
            retrieval_position = active_order[name]
            package = decode_json(files[name], f"chunk file at registry position {position}")
            require(isinstance(package, dict) and package.get("document_id") == doc_id,
                    f"Chunk document ID mismatch at position {position}.")
            items = package.get("chunks")
            require(isinstance(items, list), f"Invalid chunk list at position {position}.")
            actual_count = len(items)
            require(actual_count == count, f"Registry/chunk count mismatch at position {position}.")
            chunk_meta = {key: value for key, value in package.items() if key != "chunks"}
            if items:
                # Accept declarations in either file or registry, but reject contradictions.
                models = [obj.get("embedding_model") for obj in (doc, package) if obj.get("embedding_model") is not None]
                dims = [obj.get("embedding_dimensions") for obj in (doc, package) if obj.get("embedding_dimensions") is not None]
                require(bool(models) and all(m == MODEL for m in models),
                        f"Unknown or incompatible embedding model at position {position}.")
                require(all(type(d) is int and d == DIMENSION for d in dims),
                        f"Incompatible embedding dimensions at position {position}.")
            chunk_ids = set()
            for chunk_position, item in enumerate(items):
                require(isinstance(item, dict), "Invalid chunk record.")
                chunk_id = item.get("chunk_id")
                text = item.get("text")
                require(type(chunk_id) is int and chunk_id >= 0 and chunk_id not in chunk_ids,
                        f"Invalid or duplicate chunk ID at registry position {position}.")
                chunk_ids.add(chunk_id)
                require(isinstance(text, str) and bool(text.strip()), "Empty chunk text.")
                pages = item.get("page_numbers") or []
                segments = item.get("page_segments") or []
                require(isinstance(pages, list) and all(type(p) is int and p >= 1 for p in pages),
                        "Invalid page numbers.")
                require(isinstance(segments, list) and all(
                    isinstance(s, dict) and type(s.get("page_number")) is int and
                    s["page_number"] >= 1 and isinstance(s.get("text"), str)
                    for s in segments), "Invalid page segments.")
                if pages and segments:
                    require(set(pages) == {s["page_number"] for s in segments}, "Page attribution mismatch.")
                vector, error = normalize_vector(item.get("embedding"))
                max_error = max(max_error, error)
                extra = {k: v for k, v in item.items() if k not in CHUNK_KEYS}
                chunks.append((doc_id, chunk_id, chunk_position, text, pages, segments, vector, extra))
        documents.append((doc_id, position, filename, bool(actual_count), actual_count,
                          source_name, retrieval_position, doc, chunk_meta))
    require(consumed == set(active),
            f"Orphan active chunk files: {len(set(active) - consumed)}. Review before importing.")
    return documents, chunks, max_error


def same_documents(expected, actual):
    require(expected == actual, "Document metadata or order mismatch.")


def same_chunks(expected, actual):
    def ordered(rows):
        return sorted(rows, key=lambda row: (row[0], row[2]))
    require(ordered(expected) == ordered(actual), "Chunk metadata, page attribution or float32 vector mismatch.")


def verify_target(conn, snapshot):
    docs, chunks, _ = snapshot
    target_docs = conn.execute(
        "SELECT document_id,registry_position,filename,indexed,indexed_chunk_count,"
        "source_chunk_filename,retrieval_position,metadata,chunk_file_metadata "
        "FROM knowledge.documents ORDER BY registry_position"
    ).fetchall()
    target_chunks = conn.execute(
        "SELECT document_id,chunk_id,chunk_position,text,page_numbers,page_segments,embedding,extra_metadata "
        "FROM knowledge.chunks"
    ).fetchall()
    normalized = []
    for row in target_chunks:
        # pgvector 0.5.1 returns a Vector with to_list().
        # Older adapters may return a NumPy array with tolist().
        value = row[6]
        if callable(getattr(value, "to_list", None)):
            vector = value.to_list()
        elif callable(getattr(value, "tolist", None)):
            vector = value.tolist()
        elif isinstance(value, (list, tuple)):
            vector = list(value)
        else:
            raise MigrationError("Unexpected pgvector return type.")
        normalized.append((*row[:6], vector, row[7]))
    same_documents(docs, target_docs)
    same_chunks(chunks, normalized)
    print(f"PASS | {len(docs)} document records | metadata and order match")
    print(f"PASS | {len(chunks)} chunks | IDs, text, pages, segments, float32 vectors match")
    if chunks:
        # Nonzero vectors were validated; self distance must be approximately zero.
        distance = conn.execute(
            "SELECT embedding OPERATOR(public.<=>) embedding FROM knowledge.chunks LIMIT 1"
        ).fetchone()[0]
        require(abs(distance) <= 1e-6, "Vector self-similarity check failed.")
        print("PASS | pgvector cosine-distance self-check")


def migrate(snapshot, files, verify_only=False):
    from pgvector import Vector
    from pgvector.psycopg import register_vector
    from psycopg.types.json import Jsonb

    with get_admin_connection() as conn:
        if verify_only:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        else:
            conn.execute("SET LOCAL lock_timeout = '5s'")
        extension = conn.execute(
            "SELECT n.nspname FROM pg_extension e JOIN pg_namespace n ON e.extnamespace=n.oid "
            "WHERE e.extname='vector'"
        ).fetchone()
        require(extension == ("public",), "Expected pgvector extension in public schema.")
        conn.execute("SET LOCAL search_path TO pg_catalog, public")
        register_vector(conn)
        exists = conn.execute(
            "SELECT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname='knowledge')"
        ).fetchone()[0]
        if verify_only:
            require(exists, "Knowledge schema does not exist.")
        else:
            require(not exists, "Knowledge schema already exists. Use --verify-only; no overwrite.")
            conn.execute("CREATE SCHEMA knowledge")
            conn.execute(SCHEMA.read_text(encoding="utf-8"))
            docs, chunks, _ = snapshot
            with conn.cursor() as cursor:
                cursor.executemany(
                    "INSERT INTO knowledge.documents (document_id,registry_position,filename,indexed,"
                    "indexed_chunk_count,source_chunk_filename,retrieval_position,metadata,chunk_file_metadata) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    [(*d[:7], Jsonb(d[7]), Jsonb(d[8]) if d[8] is not None else None) for d in docs])
                cursor.executemany(
                    "INSERT INTO knowledge.chunks (document_id,chunk_id,chunk_position,text,page_numbers,"
                    "page_segments,embedding,extra_metadata) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    [(*c[:5], Jsonb(c[5]), Vector(c[6]), Jsonb(c[7])) for c in chunks])
        verify_target(conn, snapshot)
        require(fingerprint(files) == fingerprint(source_files(STORAGE)),
                "JSON files changed during migration. Stop backend and retry.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--audit-only", action="store_true")
    group.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    try:
        files = source_files(STORAGE)
        snapshot = prepare_snapshot(files)
        docs, chunks, error = snapshot
        print(f"Registered documents: {len(docs)}")
        print(f"Indexed documents: {sum(d[3] for d in docs)}")
        print(f"Unindexed documents preserved: {sum(not d[3] for d in docs)}")
        print(f"Active chunks: {len(chunks)}")
        print(f"Excluded backup JSON files: {sum(n.endswith('.backup.json') for n in files)}")
        print(f"Maximum float32 coordinate difference: {error:.3g}")
        if args.audit_only:
            print("SOURCE AUDIT PASSED")
            return 0
        if not args.verify_only:
            path = backup_files(files, STORAGE / "migration_backups")
            print(f"Verified JSON backup: {path}")
        migrate(snapshot, files, args.verify_only)
        print("VERIFICATION PASSED" if args.verify_only else "KNOWLEDGE MIGRATION COMMITTED SUCCESSFULLY")
        print("Live document management and retrieval still use JSON.")
        return 0
    except Exception as exc:
        print(f"FAILED | {type(exc).__name__}")
        if isinstance(exc, MigrationError):
            print(str(exc))
        print("No cutover performed. Original JSON remains authoritative.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
