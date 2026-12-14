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
from app.services.document_service import process_document
from pydantic import BaseModel, field_validator

router = APIRouter(prefix='/api/documents', tags=['Documents'])
STORAGE_DIR = Path('storage/documents')
PROCESSED_DIR = Path('storage/processed')
CHUNKS_DIR = Path('storage/chunks')
REGISTRY_FILE = Path('storage/registry.json')
LOCK = RLock()
MAX_BYTES = 20 * 1024 * 1024
logger = logging.getLogger(__name__)
for directory in (STORAGE_DIR, PROCESSED_DIR, CHUNKS_DIR):
    directory.mkdir(parents=True, exist_ok=True)


def load_registry():
    if not REGISTRY_FILE.exists():
        return []
    try:
        documents = json.loads(REGISTRY_FILE.read_text(encoding='utf-8'))
        if not isinstance(documents, list) or any(not isinstance(d, dict) or not isinstance(d.get('document_id'), str) for d in documents):
            raise ValueError('Invalid registry structure')
        return documents
    except (ValueError, OSError) as exc:
        raise HTTPException(500, 'Document registry cannot be read safely.') from exc


def save_registry(documents):
    REGISTRY_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp = REGISTRY_FILE.with_name(f'.registry-{uuid4()}.tmp')
    try:
        temp.write_text(json.dumps(documents, indent=2), encoding='utf-8')
        os.replace(temp, REGISTRY_FILE)
    finally:
        temp.unlink(missing_ok=True)


def safe_path(directory, filename):
    if not isinstance(filename, str) or not filename or '/' in filename or '\\' in filename or filename in ('.', '..'):
        raise HTTPException(500, 'Invalid stored document filename.')
    path = directory / filename
    if path.resolve().parent != directory.resolve():
        raise HTTPException(500, 'Invalid stored document path.')
    return path


def document_paths(doc):
    doc_id = doc['document_id']
    paths = [safe_path(CHUNKS_DIR, doc.get('chunk_filename') or f'{doc_id}.json'),
             safe_path(PROCESSED_DIR, doc.get('processed_filename') or f'{doc_id}.txt')]
    if doc.get('stored_filename'):
        paths.append(safe_path(STORAGE_DIR, doc['stored_filename']))
    return paths


def describe(doc):
    result = dict(doc)
    result['indexed'] = document_paths(doc)[0].is_file() and bool(doc.get('chunk_count', 0))
    result.setdefault('page_count', None)
    result.setdefault('uploaded_at', None)
    result.setdefault('domains', [])
    return result


def ingest(filename, contents):
    digest = hashlib.sha256(contents).hexdigest()
    with LOCK:
        documents = load_registry()
        for doc in documents:
            if not doc.get('stored_filename'):
                continue
            original = safe_path(STORAGE_DIR, doc['stored_filename'])
            if not original.is_file():
                continue
            if hashlib.sha256(original.read_bytes()).hexdigest() == digest:
                raise HTTPException(409, 'An identical PDF is already registered. Delete the existing record first if you want to upload it again.')
        document_id = str(uuid4())
        safe_filename = filename.replace('\\', '/').split('/')[-1]
        if not safe_filename or safe_filename in ('.', '..'):
            raise HTTPException(400, 'Invalid filename.')
        # Store with a UUID-only filename; retain original name as metadata.
        stored_filename = f'{document_id}.pdf'
        processed_filename = f'{document_id}.txt'
        chunk_filename = f'{document_id}.json'
        original = STORAGE_DIR / stored_filename
        processed = PROCESSED_DIR / processed_filename
        chunk_file = CHUNKS_DIR / chunk_filename
        temp_chunk = CHUNKS_DIR / f'.{document_id}.tmp'
        try:
            original.write_bytes(contents)
            data = process_document(original)
            text, chunks, embeddings = data['text'], data['chunks'], data['embeddings']
            if not text.strip() or not chunks:
                raise ValueError('PDF has no extractable text.')
            if len(chunks) != len(embeddings):
                raise RuntimeError('Embedding count mismatch')
            processed.write_text(text, encoding='utf-8')
            chunk_data = {'document_id': document_id, 'chunk_size': 1000, 'overlap': 200,
                          'embedding_model': 'sentence-transformers/all-MiniLM-L6-v2', 'embedding_dimensions': 384,
                          'chunks': [{'chunk_id': i, 'text': c['text'], 'page_numbers': c['page_numbers'],
                                      'page_segments': c.get('page_segments', []), 'embedding': embeddings[i]} for i, c in enumerate(chunks)]}
            temp_chunk.write_text(json.dumps(chunk_data, indent=2), encoding='utf-8')
            document = {'document_id': document_id, 'filename': safe_filename, 'content_type': 'application/pdf',
                        'size_bytes': len(contents), 'status': 'processed', 'stored_filename': stored_filename,
                        'processed_filename': processed_filename, 'text_length': len(text), 'chunk_count': len(chunks),
                        'chunk_filename': chunk_filename, 'embedding_model': 'sentence-transformers/all-MiniLM-L6-v2',
                        'embedding_dimensions': 384, 'page_count': len(data['pages']), 'content_hash': digest,
                        'uploaded_at': datetime.now(timezone.utc).isoformat()}
            os.replace(temp_chunk, chunk_file)
            save_registry(documents + [document])
        except Exception as exc:
            for path in (temp_chunk, chunk_file, processed, original):
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    logger.error('Upload cleanup failed for document %s', document_id)
            if isinstance(exc, (ValueError, pymupdf.FileDataError, pymupdf.EmptyFileError)):
                raise HTTPException(422, 'PDF is unreadable or has no extractable text.') from exc
            logger.error('Document ingestion failed: %s', type(exc).__name__)
            raise HTTPException(500, 'Document processing failed.') from exc
        return describe(document)


@router.post('/upload')
async def upload_document(file: UploadFile = File(...)):
    try:
        if not file.filename or file.content_type != 'application/pdf':
            raise HTTPException(400, 'Only PDF documents are supported.')
        contents = await file.read(MAX_BYTES + 1)
        if not contents:
            raise HTTPException(400, 'Empty PDF.')
        if len(contents) > MAX_BYTES:
            raise HTTPException(413, 'PDF exceeds the 20 MiB upload limit.')
        return await run_in_threadpool(ingest, file.filename, contents)
    finally:
        await file.close()


@router.get('')
def list_documents():
    with LOCK:
        documents = [describe(d) for d in load_registry()]
        return {'documents': documents, 'total': len(documents)}


@router.get('/{document_id}')
def get_document(document_id: str):
    with LOCK:
        for doc in load_registry():
            if doc['document_id'] == document_id:
                return describe(doc)
        raise HTTPException(404, 'Document not found.')


@router.delete('/{document_id}')
def delete_document(document_id: str):
    with LOCK:
        documents = load_registry()
        doc = next((d for d in documents if d['document_id'] == document_id), None)
        if doc is None:
            raise HTTPException(404, 'Document not found.')
        paths = document_paths(doc)
        other_paths = {p.resolve() for d in documents if d is not doc for p in document_paths(d)}
        if any(p.resolve() in other_paths for p in paths):
            raise HTTPException(409, 'Document storage is shared with another record.')
        moved = []
        try:
            # Hide chunks from retrieval first; temporary files are not JSON.
            for path in paths:
                if path.exists():
                    temp = path.with_name(f'.delete-{uuid4()}.tmp')
                    os.replace(path, temp)
                    moved.append((path, temp))
            save_registry([d for d in documents if d is not doc])
        except Exception as exc:
            for path, temp in reversed(moved):
                try:
                    os.replace(temp, path)
                except OSError:
                    logger.error('Deletion rollback failed for document %s', document_id)
            raise HTTPException(500, 'Document deletion failed.') from exc
        cleanup_pending = False
        for _, temp in moved:
            try:
                temp.unlink()
            except OSError:
                cleanup_pending = True
                logger.error('Deletion cleanup failed for document %s', document_id)
        return {'document_id': document_id, 'deleted': True, 'cleanup_pending': cleanup_pending}

ALLOWED_DOMAINS = {"hr", "finance", "it", "sap"}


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
        documents = load_registry()

        for document in documents:
            if document["document_id"] == document_id:
                document["domains"] = request.domains

                save_registry(documents)

                return describe(document)

        raise HTTPException(
            status_code=404,
            detail="Document not found.",
        )
