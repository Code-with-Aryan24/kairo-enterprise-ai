import hashlib
import json
import logging
import os

from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from uuid import uuid4

import pymupdf

from fastapi import APIRouter, File, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, field_validator

from app.services.document_service import process_document
from app.database.knowledge_runtime import (selected_backend as knowledge_backend, storage_backend, KnowledgeDatabaseError)
from app.database import knowledge_store

from app.services.document_classification_service import (
    suggest_document_domains,
)


router = APIRouter(
    prefix="/api/documents",
    tags=["Documents"],
)

STORAGE_DIR = Path("storage/documents")
PROCESSED_DIR = Path("storage/processed")
CHUNKS_DIR = Path("storage/chunks")
REGISTRY_FILE = Path("storage/registry.json")

LOCK = RLock()

MAX_BYTES = 20 * 1024 * 1024

ALLOWED_DOMAINS = {"hr", "finance", "it", "sap"}

logger = logging.getLogger(__name__)


for directory in (
    STORAGE_DIR,
    PROCESSED_DIR,
    CHUNKS_DIR,
):
    directory.mkdir(
        parents=True,
        exist_ok=True,
    )


# --------------------------------------------------
# Registry management
# --------------------------------------------------

def require_mutable_knowledge():
    """Prevent JSON changes while PostgreSQL is the retrieval snapshot."""
    if knowledge_backend() == "postgresql" and storage_backend() != "postgresql":
        raise HTTPException(
            status_code=409,
            detail="Document changes are paused during PostgreSQL knowledge cutover.",
        )


def load_registry():

    if storage_backend() == "postgresql":
        knowledge_backend()  # fail closed if retrieval mode is incompatible
        return knowledge_store.load_registry()

    if not REGISTRY_FILE.exists():
        return []

    try:
        documents = json.loads(
            REGISTRY_FILE.read_text(
                encoding="utf-8"
            )
        )

        if not isinstance(documents, list) or any(
            not isinstance(d, dict)
            or not isinstance(d.get("document_id"), str)
            for d in documents
        ):
            raise ValueError(
                "Invalid registry structure"
            )

        return documents

    except (ValueError, OSError) as exc:

        raise HTTPException(
            status_code=500,
            detail="Document registry cannot be read safely.",
        ) from exc


def save_registry(documents):

    if storage_backend() == "postgresql":
        raise KnowledgeDatabaseError("JSON registry is read-only after PostgreSQL cutover.")

    REGISTRY_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temp = REGISTRY_FILE.with_name(
        f".registry-{uuid4()}.tmp"
    )

    try:
        temp.write_text(
            json.dumps(documents, indent=2),
            encoding="utf-8",
        )

        os.replace(temp, REGISTRY_FILE)

    finally:
        temp.unlink(missing_ok=True)


# --------------------------------------------------
# Safe document storage paths
# --------------------------------------------------

def safe_path(directory, filename):

    if (
        not isinstance(filename, str)
        or not filename
        or "/" in filename
        or "\\" in filename
        or filename in (".", "..")
    ):
        raise HTTPException(
            status_code=500,
            detail="Invalid stored document filename.",
        )

    path = directory / filename

    if path.resolve().parent != directory.resolve():

        raise HTTPException(
            status_code=500,
            detail="Invalid stored document path.",
        )

    return path


def document_paths(doc):

    doc_id = doc["document_id"]

    paths = [
        safe_path(
            CHUNKS_DIR,
            doc.get("chunk_filename")
            or f"{doc_id}.json",
        ),
        safe_path(
            PROCESSED_DIR,
            doc.get("processed_filename")
            or f"{doc_id}.txt",
        ),
    ]

    if doc.get("stored_filename"):

        paths.append(
            safe_path(
                STORAGE_DIR,
                doc["stored_filename"],
            )
        )

    return paths


# --------------------------------------------------
# AI-assisted document classification
# --------------------------------------------------

def classify_document_safely(embeddings):

    try:
        result = suggest_document_domains(
            embeddings
        )

        return {
            **result,
            "status": "completed",
        }

    except Exception as exc:

        logger.warning(
            "Document classification unavailable: %s",
            type(exc).__name__,
        )

        return {
            "suggested_domains": [],
            "domain_scores": {},
            "supporting_chunks": {},
            "threshold": None,
            "analysed_chunks": 0,
            "status": "unavailable",
        }


# --------------------------------------------------
# Document metadata
# --------------------------------------------------

def describe(doc):

    result = dict(doc)

    if storage_backend() == "postgresql":
        result["indexed"] = bool(doc.get("indexed", False))
    else:
        result["indexed"] = (
            document_paths(doc)[0].is_file()
            and bool(doc.get("chunk_count", 0))
        )

    result.setdefault("page_count", None)
    result.setdefault("uploaded_at", None)
    result.setdefault("domains", [])
    result.setdefault("classification", None)

    return result


# --------------------------------------------------
# Document ingestion
# --------------------------------------------------

def ingest(filename, contents):

    digest = hashlib.sha256(
        contents
    ).hexdigest()

    with LOCK:
        require_mutable_knowledge()

        pg_mode = storage_backend() == "postgresql"
        documents = load_registry()

        # Prevent duplicate PDF uploads.
        for doc in documents:

            if not doc.get("stored_filename"):
                continue

            original = safe_path(
                STORAGE_DIR,
                doc["stored_filename"],
            )

            if not original.is_file():
                continue

            existing_digest = hashlib.sha256(
                original.read_bytes()
            ).hexdigest()

            if existing_digest == digest:

                raise HTTPException(
                    status_code=409,
                    detail=(
                        "An identical PDF is already registered. "
                        "Delete the existing record first if "
                        "you want to upload it again."
                    ),
                )

        document_id = str(uuid4())

        safe_filename = (
            filename
            .replace("\\", "/")
            .split("/")[-1]
        )

        if (
            not safe_filename
            or safe_filename in (".", "..")
        ):
            raise HTTPException(
                status_code=400,
                detail="Invalid filename.",
            )

        # Store using UUID-based filenames.
        stored_filename = f"{document_id}.pdf"
        processed_filename = f"{document_id}.txt"
        chunk_filename = f"{document_id}.json"

        original = STORAGE_DIR / stored_filename
        processed = PROCESSED_DIR / processed_filename
        chunk_file = CHUNKS_DIR / chunk_filename

        temp_chunk = (
            CHUNKS_DIR / f".{document_id}.tmp"
        )

        pg_write_attempted = False
        try:

            # Stage 1: Store original PDF.
            original.write_bytes(contents)

            # Stage 2: Extract, chunk and embed.
            data = process_document(original)

            text = data["text"]
            chunks = data["chunks"]
            embeddings = data["embeddings"]

            if not text.strip() or not chunks:

                raise ValueError(
                    "PDF has no extractable text."
                )

            if len(chunks) != len(embeddings):

                raise RuntimeError(
                    "Embedding count mismatch"
                )

            # Stage 3: Store extracted text.
            processed.write_text(
                text,
                encoding="utf-8",
            )

            # Stage 4: Prepare chunk storage.
            chunk_data = {
                "document_id": document_id,
                "chunk_size": 1000,
                "overlap": 200,
                "embedding_model": (
                    "sentence-transformers/all-MiniLM-L6-v2"
                ),
                "embedding_dimensions": 384,
                "chunks": [
                    {
                        "chunk_id": i,
                        "text": chunk["text"],
                        "page_numbers": chunk["page_numbers"],
                        "page_segments": chunk.get(
                            "page_segments",
                            [],
                        ),
                        "embedding": embeddings[i],
                    }
                    for i, chunk in enumerate(chunks)
                ],
            }

            if not pg_mode:
                temp_chunk.write_text(
                    json.dumps(chunk_data, indent=2),
                    encoding="utf-8",
                )

            # Stage 5: Prepare document metadata.
            document = {
                "document_id": document_id,
                "filename": safe_filename,
                "content_type": "application/pdf",
                "size_bytes": len(contents),
                "status": "processed",
                "stored_filename": stored_filename,
                "processed_filename": processed_filename,
                "text_length": len(text),
                "chunk_count": len(chunks),
                "chunk_filename": chunk_filename,
                "embedding_model": (
                    "sentence-transformers/all-MiniLM-L6-v2"
                ),
                "embedding_dimensions": 384,
                "page_count": len(data["pages"]),
                "content_hash": digest,
                "uploaded_at": datetime.now(
                    timezone.utc
                ).isoformat(),
            }

            # Stage 6: Generate optional suggestions.
            # Never overwrite assigned department tags.
            document["classification"] = (
                classify_document_safely(embeddings)
            )

            if pg_mode:
                # SQL commits metadata and all vectors together. No JSON writes.
                pg_write_attempted = True
                document = knowledge_store.insert_document(document, chunk_data)
            else:
                os.replace(temp_chunk, chunk_file)
                save_registry(documents + [document])

        except Exception as exc:

            # A lost connection during COMMIT can leave the outcome uncertain.
            # Preserve the PDF and extracted text until reconciled in that case.
            if pg_write_attempted and not isinstance(exc, (knowledge_store.DuplicateDocument, ValueError)):
                logger.warning("PostgreSQL upload outcome requires verification: %s", document_id)
                raise KnowledgeDatabaseError(
                    "Document write failed; verify the document list before retrying."
                ) from None

            paths = (processed, original) if pg_mode else (temp_chunk, chunk_file, processed, original)
            for path in paths:
                try:
                    path.unlink(missing_ok=True)

                except OSError:

                    logger.error(
                        "Upload cleanup failed for document %s",
                        document_id,
                    )

            if isinstance(exc, knowledge_store.DuplicateDocument):
                raise HTTPException(status_code=409, detail="An identical PDF is already registered.") from None

            if isinstance(
                exc,
                (
                    ValueError,
                    pymupdf.FileDataError,
                    pymupdf.EmptyFileError,
                ),
            ):
                raise HTTPException(
                    status_code=422,
                    detail=(
                        "PDF is unreadable or has "
                        "no extractable text."
                    ),
                ) from exc

            logger.error(
                "Document ingestion failed: %s",
                type(exc).__name__,
            )

            raise HTTPException(
                status_code=500,
                detail="Document processing failed.",
            ) from exc

        return describe(document)


# --------------------------------------------------
# Upload endpoint
# --------------------------------------------------

@router.post("/upload")
async def upload_document(
    file: UploadFile = File(...),
):

    try:

        if (
            not file.filename
            or file.content_type != "application/pdf"
        ):
            raise HTTPException(
                status_code=400,
                detail="Only PDF documents are supported.",
            )

        contents = await file.read(
            MAX_BYTES + 1
        )

        if not contents:

            raise HTTPException(
                status_code=400,
                detail="Empty PDF.",
            )

        if len(contents) > MAX_BYTES:

            raise HTTPException(
                status_code=413,
                detail="PDF exceeds the 20 MiB upload limit.",
            )

        return await run_in_threadpool(
            ingest,
            file.filename,
            contents,
        )

    finally:
        await file.close()


# --------------------------------------------------
# List documents
# --------------------------------------------------

@router.get("")
def list_documents():

    with LOCK:

        documents = [
            describe(doc)
            for doc in load_registry()
        ]

        return {
            "documents": documents,
            "total": len(documents),
        }


# --------------------------------------------------
# Retrieve document details
# --------------------------------------------------

@router.get("/{document_id}")
def get_document(document_id: str):

    with LOCK:

        for doc in load_registry():

            if doc["document_id"] == document_id:

                return describe(doc)

        raise HTTPException(
            status_code=404,
            detail="Document not found.",
        )


# --------------------------------------------------
# Delete document
# --------------------------------------------------

@router.delete("/{document_id}")
def delete_document(document_id: str):

    with LOCK:
        require_mutable_knowledge()

        documents = load_registry()

        doc = next(
            (
                d for d in documents
                if d["document_id"] == document_id
            ),
            None,
        )

        if doc is None:

            raise HTTPException(
                status_code=404,
                detail="Document not found.",
            )

        paths = document_paths(doc)

        other_paths = {
            path.resolve()
            for other_doc in documents
            if other_doc is not doc
            for path in document_paths(other_doc)
        }

        if any(
            path.resolve() in other_paths
            for path in paths
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "Document storage is shared "
                    "with another record."
                ),
            )

        if storage_backend() == "postgresql":
            # Never remove original files until authoritative SQL deletion commits.
            if not knowledge_store.delete_document(document_id):
                raise HTTPException(status_code=404, detail="Document not found.")
            cleanup_pending = False
            # Preserve legacy JSON chunks as a migration snapshot. PDF/text are live files.
            for path in paths[1:]:
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    cleanup_pending = True
                    logger.error("PostgreSQL deletion cleanup pending for %s", document_id)
            return {"document_id": document_id, "deleted": True, "cleanup_pending": cleanup_pending}

        moved = []

        try:

            # Hide chunks from retrieval before deletion.
            for path in paths:

                if path.exists():

                    temp = path.with_name(
                        f".delete-{uuid4()}.tmp"
                    )

                    os.replace(path, temp)

                    moved.append(
                        (path, temp)
                    )

            save_registry([
                d for d in documents
                if d is not doc
            ])

        except Exception as exc:

            # Restore files if registry update fails.
            for path, temp in reversed(moved):

                try:
                    os.replace(temp, path)

                except OSError:

                    logger.error(
                        "Deletion rollback failed for document %s",
                        document_id,
                    )

            raise HTTPException(
                status_code=500,
                detail="Document deletion failed.",
            ) from exc

        cleanup_pending = False

        for _, temp in moved:

            try:
                temp.unlink()

            except OSError:

                cleanup_pending = True

                logger.error(
                    "Deletion cleanup failed for document %s",
                    document_id,
                )

        return {
            "document_id": document_id,
            "deleted": True,
            "cleanup_pending": cleanup_pending,
        }


# --------------------------------------------------
# Manual department classification
# --------------------------------------------------

class DocumentDomainsRequest(BaseModel):

    domains: list[str]

    @field_validator("domains")
    @classmethod
    def validate_domains(cls, values):

        normalized = []

        for value in values:

            domain = value.strip().lower()

            if domain not in ALLOWED_DOMAINS:

                raise ValueError(
                    f"Unsupported domain: {domain}"
                )

            if domain not in normalized:

                normalized.append(domain)

        return normalized


@router.patch("/{document_id}/domains")
def update_document_domains(
    document_id: str,
    request: DocumentDomainsRequest,
):

    with LOCK:
        require_mutable_knowledge()

        documents = load_registry()

        for document in documents:

            if document["document_id"] == document_id:

                # Only explicitly approved tags are
                # used for domain-aware retrieval.
                document["domains"] = request.domains

                if storage_backend() == "postgresql":
                    updated = knowledge_store.update_metadata(document_id, "domains", request.domains)
                    if updated is None:
                        raise HTTPException(status_code=404, detail="Document not found.")
                    return describe(updated)
                save_registry(documents)
                return describe(document)

        raise HTTPException(
            status_code=404,
            detail="Document not found.",
        )


# --------------------------------------------------
# On-demand AI-assisted classification
# --------------------------------------------------

@router.post("/{document_id}/classify")
def classify_existing_document(
    document_id: str,
):

    with LOCK:
        require_mutable_knowledge()

        documents = load_registry()

        document = next(
            (
                doc for doc in documents
                if doc["document_id"] == document_id
            ),
            None,
        )

        if document is None:

            raise HTTPException(
                status_code=404,
                detail="Document not found.",
            )

        if storage_backend() == "postgresql":
            if not document.get("indexed"):
                raise HTTPException(status_code=409, detail="Document is not indexed.")
            embeddings = knowledge_store.load_embeddings(document_id)
            if not embeddings:
                raise HTTPException(status_code=409, detail="Document is not indexed.")
            classification = classify_document_safely(embeddings)
            if classification["status"] != "completed":
                raise HTTPException(status_code=503, detail="Document classification unavailable.")
            updated = knowledge_store.update_metadata(document_id, "classification", classification)
            if updated is None:
                raise HTTPException(status_code=404, detail="Document not found.")
            return describe(updated)

        chunk_path = document_paths(document)[0]

        if (
            not chunk_path.is_file()
            or not document.get("chunk_count", 0)
        ):
            raise HTTPException(
                status_code=409,
                detail="Document is not indexed.",
            )

        try:

            chunk_data = json.loads(
                chunk_path.read_text(
                    encoding="utf-8"
                )
            )

            if (
                chunk_data.get("embedding_model")
                != "sentence-transformers/all-MiniLM-L6-v2"
                or chunk_data.get("embedding_dimensions")
                != 384
            ):
                raise ValueError(
                    "Incompatible document embeddings."
                )

            embeddings = [
                chunk["embedding"]
                for chunk in chunk_data["chunks"]
            ]

        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
        ) as exc:

            logger.warning(
                "Classification input unavailable: %s",
                type(exc).__name__,
            )

            raise HTTPException(
                status_code=500,
                detail="Document embeddings cannot be read.",
            ) from exc

        classification = classify_document_safely(
            embeddings
        )

        if classification["status"] != "completed":

            raise HTTPException(
                status_code=503,
                detail="Document classification unavailable.",
            )

        # Store suggestions independently of assigned tags.
        document["classification"] = classification

        save_registry(documents)

        return describe(document)
