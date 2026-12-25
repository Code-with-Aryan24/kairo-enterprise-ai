"""Offline safety tests: no PostgreSQL connection and no embedding model."""
import json
from copy import deepcopy

import pytest

from migrate_knowledge_postgres import (
    MODEL, MigrationError, backup_files, fingerprint, normalize_vector,
    prepare_snapshot, same_chunks, same_documents, source_files,
)


def corpus():
    docs = [
        {"document_id": "doc-1", "filename": "Policy.pdf", "chunk_count": 1,
         "chunk_filename": "doc-1.json", "domains": ["hr"], "classification": {"status": "completed"}},
        {"document_id": "old", "filename": "Old.pdf", "chunk_count": 3},
    ]
    package = {
        "document_id": "doc-1", "embedding_model": MODEL, "embedding_dimensions": 384,
        "chunks": [{"chunk_id": 7, "text": "Page evidence", "page_numbers": [2],
                    "page_segments": [{"page_number": 2, "text": "Page evidence"}],
                    "embedding": [0.1] * 384, "custom": "keep"}],
    }
    return docs, package


def files(docs=None, package=None):
    default_docs, default_package = corpus()
    if docs is None:
        docs = default_docs
    if package is None:
        package = default_package
    return {
        "registry.json": json.dumps(docs).encode(),
        "chunks/doc-1.json": json.dumps(package).encode(),
        "chunks/old.backup.json": b"not active",
    }


def test_preserve_documents_and_unindexed():
    docs, chunks, _ = prepare_snapshot(files())
    assert len(docs) == 2 and len(chunks) == 1
    assert docs[0][3:5] == (True, 1)
    assert docs[1][3:5] == (False, 0)
    assert docs[1][7]["chunk_count"] == 3
    assert docs[0][7]["domains"] == ["hr"]


def test_preserve_page_evidence_and_id():
    _, chunks, _ = prepare_snapshot(files())
    assert chunks[0][:6] == ("doc-1", 7, 0, "Page evidence", [2],
                            [{"page_number": 2, "text": "Page evidence"}])
    assert chunks[0][7] == {"custom": "keep"}


def test_float32_roundtrip_expected():
    converted, error = normalize_vector([0.1] * 384)
    assert len(converted) == 384 and 0 < error < 1e-7


@pytest.mark.parametrize("bad", [[0.1] * 383, [0.0] * 384, [float("nan")] * 384,
                                  ["0.1"] * 384])
def test_invalid_vectors_rejected(bad):
    with pytest.raises(MigrationError):
        normalize_vector(bad)


def test_orphan_rejected():
    data = files()
    data["chunks/orphan.json"] = b"{}"
    with pytest.raises(MigrationError, match="Orphan"):
        prepare_snapshot(data)


def test_count_mismatch_rejected():
    docs, package = corpus()
    docs[0]["chunk_count"] = 2
    with pytest.raises(MigrationError, match="count mismatch"):
        prepare_snapshot(files(docs, package))


def test_model_mismatch_rejected():
    docs, package = corpus()
    package["embedding_model"] = "wrong"
    with pytest.raises(MigrationError, match="model"):
        prepare_snapshot(files(docs, package))


def test_duplicate_chunk_rejected():
    docs, package = corpus()
    package["chunks"].append(deepcopy(package["chunks"][0]))
    docs[0]["chunk_count"] = 2
    with pytest.raises(MigrationError, match="duplicate chunk"):
        prepare_snapshot(files(docs, package))


def test_invalid_page_mapping_rejected():
    docs, package = corpus()
    package["chunks"][0]["page_segments"][0]["page_number"] = 3
    with pytest.raises(MigrationError, match="Page attribution"):
        prepare_snapshot(files(docs, package))


def test_metadata_change_rejected():
    docs, _, _ = prepare_snapshot(files())
    modified = deepcopy(docs)
    modified[0][7]["domains"] = ["it"]
    with pytest.raises(MigrationError, match="metadata"):
        same_documents(docs, modified)


def test_vector_change_rejected():
    _, chunks, _ = prepare_snapshot(files())
    modified = deepcopy(chunks)
    modified[0][6][0] = 0.3
    with pytest.raises(MigrationError, match="vector"):
        same_chunks(chunks, modified)


def test_backup_verified(tmp_path):
    source = files()
    storage = tmp_path / "storage"
    (storage / "chunks").mkdir(parents=True)
    for name, raw in source.items():
        (storage / name).write_bytes(raw)
    captured = source_files(storage)
    assert fingerprint(captured) == fingerprint(source)
    archive = backup_files(captured, tmp_path / "backups")
    assert archive.is_file()
    assert fingerprint(source_files(storage)) == fingerprint(source)
