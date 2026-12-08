import json
import hashlib

import pymupdf
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.api import documents as api
from app.services import document_service as service


@pytest.fixture
def client(tmp_path, monkeypatch):
    for attr, name in [('STORAGE_DIR', 'documents'), ('PROCESSED_DIR', 'processed'), ('CHUNKS_DIR', 'chunks')]:
        directory = tmp_path / name
        directory.mkdir()
        monkeypatch.setattr(api, attr, directory)
    monkeypatch.setattr(api, 'REGISTRY_FILE', tmp_path / 'registry.json')
    monkeypatch.setattr(service, 'embed_chunks', lambda chunks: [[1.0] + [0.0]*383 for _ in chunks])
    app = FastAPI()
    app.include_router(api.router)
    with TestClient(app) as c:
        yield c


def pdf(text='Synthetic lifecycle test evidence.'):
    with pymupdf.open() as doc:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text)
        return doc.tobytes()


def upload(client, data, name='test.pdf', mime='application/pdf'):
    return client.post('/api/documents/upload', files={'file': (name, data, mime)})


def assert_empty():
    assert api.load_registry() == []
    for directory in (api.STORAGE_DIR, api.PROCESSED_DIR, api.CHUNKS_DIR):
        assert not list(directory.iterdir())


def test_upload_list_details_delete(client):
    data = pdf()
    response = upload(client, data)
    assert response.status_code == 200, response.text
    doc = response.json()
    assert doc['indexed'] is True
    assert doc['page_count'] == 1
    assert doc['chunk_count'] >= 1
    assert doc['content_hash'] == hashlib.sha256(data).hexdigest()
    assert doc['uploaded_at']
    paths = api.document_paths(doc)
    assert all(p.is_file() for p in paths)
    chunks = json.loads(paths[0].read_text(encoding='utf-8'))['chunks']
    assert chunks[0]['page_segments']
    assert len(chunks[0]['embedding']) == 384
    url = '/api/documents/' + doc['document_id']
    assert client.get(url).json() == doc
    assert client.get('/api/documents').json()['total'] == 1
    result = client.delete(url)
    assert result.status_code == 200
    assert result.json()['cleanup_pending'] is False
    assert client.get(url).status_code == 404
    assert_empty()
    assert upload(client, data).status_code == 200


def test_duplicate_different_filename(client):
    data = pdf()
    assert upload(client, data).status_code == 200
    assert upload(client, data, 'copy.pdf').status_code == 409
    assert len(api.load_registry()) == 1


def test_legacy_duplicate_and_delete(client):
    data = pdf()
    (api.STORAGE_DIR / 'legacy.pdf').write_bytes(data)
    api.save_registry([{'document_id': 'legacy', 'stored_filename': 'legacy.pdf', 'status': 'uploaded'}])
    assert client.get('/api/documents/legacy').json()['indexed'] is False
    assert upload(client, data).status_code == 409
    assert client.delete('/api/documents/legacy').status_code == 200
    assert_empty()


@pytest.mark.parametrize('data,mime,code', [(b'', 'application/pdf', 400), (b'not a PDF', 'application/pdf', 422), (b'abc', 'text/plain', 400)])
def test_invalid_upload(client, data, mime, code):
    assert upload(client, data, mime=mime).status_code == code
    assert_empty()


def test_blank_pdf(client):
    assert upload(client, pdf('')).status_code == 422
    assert_empty()
def test_size_limit(client, monkeypatch):
    monkeypatch.setattr(api, "MAX_BYTES", 10)

    assert upload(client, pdf()).status_code == 413
    assert_empty()


def test_missing_document(client):
    assert client.get(
        "/api/documents/missing"
    ).status_code == 404

    assert client.delete(
        "/api/documents/missing"
    ).status_code == 404


def test_embedding_failure_cleanup(client, monkeypatch):
    def fail(*args):
        raise RuntimeError("Synthetic embedding failure")

    monkeypatch.setattr(service, "embed_chunks", fail)

    assert upload(client, pdf()).status_code == 500
    assert_empty()


def test_corrupt_registry_preserved(client):
    api.REGISTRY_FILE.write_text(
        "{broken", encoding="utf-8"
    )

    assert client.get("/api/documents").status_code == 500
    assert upload(client, pdf()).status_code == 500

    assert api.REGISTRY_FILE.read_text(
        encoding="utf-8"
    ) == "{broken"

    assert not list(api.STORAGE_DIR.iterdir())


def test_delete_rollback(client, monkeypatch):
    response = upload(client, pdf())
    assert response.status_code == 200

    doc = response.json()

    def fail(*args):
        raise OSError("Synthetic registry failure")

    monkeypatch.setattr(api, "save_registry", fail)

    assert client.delete(
        "/api/documents/" + doc["document_id"]
    ).status_code == 500

    assert all(
        p.is_file() for p in api.document_paths(doc)
    )

    assert len(api.load_registry()) == 1


def test_upload_registry_failure_cleanup(client, monkeypatch):
    def fail(*args):
        raise OSError("Synthetic registry failure")

    monkeypatch.setattr(api, "save_registry", fail)

    assert upload(client, pdf()).status_code == 500
    assert_empty()