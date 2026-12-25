"""Exercise the real PostgreSQL knowledge lifecycle with one synthetic PDF.

Run with backend stopped, both knowledge modes PostgreSQL. The diagnostic only
deletes its own synthetic document. Existing JSON snapshots must not change.
"""
import hashlib
from uuid import uuid4

import pymupdf
from fastapi import HTTPException

from app.api import documents
from app.database import knowledge_runtime as runtime, knowledge_store as store
from app.services import retrieval_service as retrieval


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def source_hashes():
    paths = [documents.REGISTRY_FILE, *documents.CHUNKS_DIR.glob("*.json")]
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def counts():
    with runtime.postgres_reader() as conn:
        row = conn.execute("""
            SELECT (SELECT COUNT(*) FROM knowledge.documents) AS documents,
                   (SELECT COUNT(*) FROM knowledge.chunks) AS chunks
        """).fetchone()
    return dict(row)


def verify_writer_role():
    with store.postgres_writer() as conn:
        row = conn.execute("""
            SELECT current_user AS username, rolsuper, rolcreatedb, rolcreaterole,
                   rolreplication, rolbypassrls,
                   has_schema_privilege(current_user,'knowledge','CREATE') AS can_create,
                   has_table_privilege(current_user,'knowledge.documents','INSERT') AS can_insert,
                   has_table_privilege(current_user,'knowledge.documents','UPDATE') AS can_update,
                   has_table_privilege(current_user,'knowledge.documents','DELETE') AS can_delete,
                   has_table_privilege(current_user,'knowledge.chunks','INSERT') AS can_insert_chunks,
                   has_table_privilege(current_user, (SELECT c.oid FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='enterprise' AND c.relname='employees'), 'SELECT') AS can_read_enterprise
            FROM pg_roles WHERE rolname=current_user
        """).fetchone()
        require(row['username'] == 'kairo_knowledge_writer', 'Unexpected writer role.')
        require(not any(row[k] for k in ('rolsuper','rolcreatedb','rolcreaterole',
                                        'rolreplication','rolbypassrls','can_create','can_read_enterprise')),
                'Unexpected elevated writer privileges.')
        require(all(row[k] for k in ('can_insert','can_update','can_delete','can_insert_chunks')),
                'Required knowledge writer privileges missing.')
    print("PASS | Restricted writer privileges")


def main():
    require(runtime.storage_backend() == "postgresql" and runtime.selected_backend() == "postgresql",
            "Both knowledge modes must be PostgreSQL.")
    verify_writer_role()
    before = counts()
    hashes = source_hashes()
    marker = uuid4().hex
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((72, 72), "Synthetic lifecycle test. Annual leave policy: 27 days.")
        page.insert_text((72, 100), f"Diagnostic identifier: {marker}")
        payload = pdf.tobytes()
    doc_id = None
    original_paths = []
    try:
        doc = documents.ingest(f"kairo-diagnostic-{marker}.pdf", payload)
        doc_id = doc["document_id"]
        original_paths = documents.document_paths(doc)[1:]
        require(doc["indexed"] and doc["chunk_count"] > 0, "Document not indexed.")
        require(counts() == {"documents": before["documents"] + 1,
                             "chunks": before["chunks"] + doc["chunk_count"]},
                "Unexpected database row counts after upload.")
        print("PASS | PDF upload, metadata and vectors committed")
        require(documents.get_document(doc_id)["indexed"], "Document metadata lookup failed.")
        require(any(d["document_id"] == doc_id for d in documents.list_documents()["documents"]),
                "Document list missing upload.")
        print("PASS | PostgreSQL document detail and list")
        try:
            documents.ingest(f"duplicate-{marker}.pdf", payload)
        except HTTPException as exc:
            require(exc.status_code == 409, "Unexpected duplicate rejection status.")
        else:
            raise RuntimeError("Duplicate upload was accepted.")
        print("PASS | Duplicate upload rejected")
        updated = documents.update_document_domains(doc_id, documents.DocumentDomainsRequest(domains=["hr"]))
        require(updated["domains"] == ["hr"], "Domain update not persisted.")
        print("PASS | Department tag persisted")
        updated = documents.classify_existing_document(doc_id)
        require(updated["classification"]["status"] == "completed" and updated["domains"] == ["hr"],
                "Classification or assigned tag mismatch.")
        print("PASS | Classification from PostgreSQL vectors")
        results = retrieval.retrieve("What is the annual leave policy?", min_score=0, document_id=doc_id)
        require(bool(results) and all(c["document_id"] == doc_id for c in results)
                and any("27 days" in c["text"] for c in results), "Scoped pgvector retrieval failed.")
        print("PASS | Scoped retrieval with page evidence")
    finally:
        if doc_id is not None:
            result = documents.delete_document(doc_id)
            require(result["deleted"] and not result["cleanup_pending"], "Diagnostic deletion cleanup pending.")
            require(all(not p.exists() for p in original_paths), "Diagnostic PDF or extracted text remains.")
    require(counts() == before, "Cascading deletion did not restore counts.")
    require(source_hashes() == hashes, "Legacy JSON snapshot was modified.")
    print("PASS | Cascade deletion restored original row counts")
    print("PASS | Legacy JSON files unchanged")
    print("POSTGRESQL KNOWLEDGE LIFECYCLE PASSED")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"FAILED | {type(exc).__name__}")
        if isinstance(exc, (RuntimeError, runtime.KnowledgeDatabaseError)):
            print(str(exc))
        print("Inspect document list and original counts before retrying.")
        raise SystemExit(1) from None
