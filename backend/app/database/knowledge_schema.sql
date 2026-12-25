-- New schema only, created by the staged migration. PostgreSQL 17 / pgvector.
CREATE TABLE knowledge.documents (
    document_id TEXT PRIMARY KEY,
    registry_position INTEGER NOT NULL UNIQUE CHECK (registry_position >= 0),
    filename TEXT NOT NULL,
    indexed BOOLEAN NOT NULL,
    indexed_chunk_count INTEGER NOT NULL CHECK (indexed_chunk_count >= 0),
    source_chunk_filename TEXT UNIQUE,
    retrieval_position INTEGER UNIQUE CHECK (retrieval_position >= 0),
    metadata JSONB NOT NULL CHECK (jsonb_typeof(metadata) = 'object'),
    chunk_file_metadata JSONB,
    CHECK (indexed = (indexed_chunk_count > 0)),
    CHECK ((source_chunk_filename IS NULL) = (retrieval_position IS NULL)),
    CHECK ((source_chunk_filename IS NULL) = (chunk_file_metadata IS NULL)),
    CHECK (NOT indexed OR source_chunk_filename IS NOT NULL)
);

CREATE TABLE knowledge.chunks (
    document_id TEXT NOT NULL REFERENCES knowledge.documents(document_id) ON DELETE CASCADE,
    chunk_id INTEGER NOT NULL CHECK (chunk_id >= 0),
    chunk_position INTEGER NOT NULL CHECK (chunk_position >= 0),
    text TEXT NOT NULL CHECK (length(btrim(text)) > 0),
    page_numbers INTEGER[] NOT NULL,
    page_segments JSONB NOT NULL CHECK (jsonb_typeof(page_segments) = 'array'),
    embedding public.vector(384) NOT NULL,
    extra_metadata JSONB NOT NULL CHECK (jsonb_typeof(extra_metadata) = 'object'),
    PRIMARY KEY (document_id, chunk_id),
    UNIQUE (document_id, chunk_position)
);

-- Primary/unique constraints provide indexes for document-scoped access.
-- HNSW will be considered with retrieval parity and benchmarking in Sprint 11.4.
