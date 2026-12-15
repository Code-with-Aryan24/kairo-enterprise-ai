
import json

import numpy as np
import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.services import document_classification_service as service
from app.api import documents as api


# --------------------------------------------------
# Controlled ML model
# --------------------------------------------------

@pytest.fixture
def mock_model(monkeypatch):

    model = {
        "weights": np.zeros((4, 384)),
        "biases": np.zeros(4),
        "threshold": 0.55,
        "max_selected_agents": 2,
    }

    monkeypatch.setattr(
        service,
        "load_routing_model",
        lambda: model,
    )

    return model


def embedding():
    vector = [0.0] * 384
    vector[0] = 1.0
    return vector


# --------------------------------------------------
# Classification service tests
# --------------------------------------------------

def test_single_domain(mock_model):

    mock_model["biases"][0] = 3.0

    result = service.suggest_document_domains(
        [embedding()]
    )

    assert result["suggested_domains"] == ["hr"]
    assert result["analysed_chunks"] == 1
    assert result["supporting_chunks"]["hr"] == 1


def test_multiple_domains(mock_model):

    mock_model["biases"][0] = 3.0
    mock_model["biases"][2] = 4.0

    result = service.suggest_document_domains(
        [embedding(), embedding()]
    )

    assert result["suggested_domains"] == ["it", "hr"]
    assert result["supporting_chunks"]["hr"] == 2
    assert result["supporting_chunks"]["it"] == 2


def test_low_scores(mock_model):

    result = service.suggest_document_domains(
        [embedding()]
    )

    assert result["suggested_domains"] == []
    assert all(
        score == 0.5
        for score in result["domain_scores"].values()
    )


def test_empty_embeddings():

    result = service.suggest_document_domains([])

    assert result["suggested_domains"] == []
    assert result["analysed_chunks"] == 0


def test_invalid_dimensions(mock_model):

    with pytest.raises(ValueError):

        service.suggest_document_domains(
            [[0.1, 0.2]]
        )


@pytest.mark.parametrize(
    "invalid_value",
    [float("nan"), float("inf"), float("-inf")],
)
def test_non_finite_embeddings(
    mock_model,
    invalid_value,
):

    vector = embedding()
    vector[0] = invalid_value

    with pytest.raises(ValueError):

        service.suggest_document_domains(
            [vector]
        )


def test_classification_failure_is_safe(monkeypatch):

    def unavailable(_):
        raise FileNotFoundError("Model unavailable")

    monkeypatch.setattr(
        api,
        "suggest_document_domains",
        unavailable,
    )

    result = api.classify_document_safely(
        [embedding()]
    )

    assert result["status"] == "unavailable"
    assert result["suggested_domains"] == []


# --------------------------------------------------
# Isolated API environment
# --------------------------------------------------

@pytest.fixture
def client(tmp_path, monkeypatch, mock_model):

    storage = tmp_path / "documents"
    processed = tmp_path / "processed"
    chunks = tmp_path / "chunks"
    registry = tmp_path / "registry.json"

    for directory in (storage, processed, chunks):
        directory.mkdir()

    monkeypatch.setattr(api, "STORAGE_DIR", storage)
    monkeypatch.setattr(api, "PROCESSED_DIR", processed)
    monkeypatch.setattr(api, "CHUNKS_DIR", chunks)
    monkeypatch.setattr(api, "REGISTRY_FILE", registry)

    document = {
        "document_id": "test-document",
        "filename": "test.pdf",
        "chunk_count": 1,
        "chunk_filename": "test-document.json",
        "domains": ["finance"],
    }

    registry.write_text(
        json.dumps([document]),
        encoding="utf-8",
    )

    chunk_data = {
        "document_id": "test-document",
        "embedding_model": (
            "sentence-transformers/all-MiniLM-L6-v2"
        ),
        "embedding_dimensions": 384,
        "chunks": [
            {
                "chunk_id": 0,
                "embedding": embedding(),
            }
        ],
    }

    (chunks / "test-document.json").write_text(
        json.dumps(chunk_data),
        encoding="utf-8",
    )

    mock_model["biases"][0] = 3.0

    app = FastAPI()
    app.include_router(api.router)

    with TestClient(app) as test_client:
        yield test_client


# --------------------------------------------------
# API integration tests
# --------------------------------------------------

def test_classification_preserves_manual_tags(client):

    response = client.post(
        "/api/documents/test-document/classify"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["domains"] == ["finance"]
    assert data["classification"]["suggested_domains"] == [
        "hr"
    ]
    assert data["classification"]["status"] == "completed"


def test_classification_persistence(client):

    response = client.post(
        "/api/documents/test-document/classify"
    )

    assert response.status_code == 200

    details = client.get(
        "/api/documents/test-document"
    )

    assert details.status_code == 200

    assert details.json()["classification"] == (
        response.json()["classification"]
    )

    registry = json.loads(
        api.REGISTRY_FILE.read_text(encoding="utf-8")
    )

    assert registry[0]["classification"] == (
        response.json()["classification"]
    )


def test_legacy_document_without_classification(client):

    response = client.get(
        "/api/documents/test-document"
    )

    assert response.status_code == 200
    assert response.json()["classification"] is None


def test_unknown_document(client):

    response = client.post(
        "/api/documents/unknown/classify"
    )

    assert response.status_code == 404


def test_non_indexed_document(client):

    chunk_file = (
        api.CHUNKS_DIR / "test-document.json"
    )

    chunk_file.unlink()

    response = client.post(
        "/api/documents/test-document/classify"
    )

    assert response.status_code == 409


def test_incompatible_embedding_model(client):

    chunk_file = (
        api.CHUNKS_DIR / "test-document.json"
    )

    data = json.loads(
        chunk_file.read_text(encoding="utf-8")
    )

    data["embedding_model"] = "incompatible-model"

    chunk_file.write_text(
        json.dumps(data),
        encoding="utf-8",
    )

    response = client.post(
        "/api/documents/test-document/classify"
    )

    assert response.status_code == 500


def test_classification_unavailable(client, monkeypatch):

    def unavailable(_):
        raise FileNotFoundError("Model unavailable")

    monkeypatch.setattr(
        api,
        "suggest_document_domains",
        unavailable,
    )

    response = client.post(
        "/api/documents/test-document/classify"
    )

    assert response.status_code == 503

    details = client.get(
        "/api/documents/test-document"
    ).json()

    assert details["domains"] == ["finance"]
    assert details["classification"] is None


def test_accept_suggestions(client):

    response = client.post(
        "/api/documents/test-document/classify"
    )

    assert response.status_code == 200

    data = response.json()

    approved_domains = (
        data["domains"]
        + data["classification"]["suggested_domains"]
    )

    updated = client.patch(
        "/api/documents/test-document/domains",
        json={"domains": approved_domains},
    )

    assert updated.status_code == 200

    assert updated.json()["domains"] == [
        "finance",
        "hr",
    ]

    assert updated.json()["classification"] == (
        data["classification"]
    )
