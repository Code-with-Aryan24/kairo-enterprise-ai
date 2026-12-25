"""Live retrieval parity diagnostic; no Gemini calls or writes to knowledge."""
import os
from contextlib import contextmanager
from functools import lru_cache
from statistics import mean
from time import perf_counter
from unittest.mock import patch

from app.database import knowledge_runtime
from app.services import retrieval_service as retrieval


@contextmanager
def backend(mode):
    previous = os.environ.get("KNOWLEDGE_RETRIEVAL_BACKEND")
    os.environ["KNOWLEDGE_RETRIEVAL_BACKEND"] = mode
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("KNOWLEDGE_RETRIEVAL_BACKEND", None)
        else:
            os.environ["KNOWLEDGE_RETRIEVAL_BACKEND"] = previous


def verify_permissions():
    with knowledge_runtime.postgres_reader() as conn:
        role = conn.execute("""
            SELECT current_user AS username, rolsuper, rolcreatedb, rolcreaterole,
                   rolreplication, rolbypassrls, current_setting('transaction_read_only') AS read_only,
                   has_schema_privilege(current_user,'knowledge','CREATE') AS can_create
            FROM pg_roles WHERE rolname=current_user
        """).fetchone()
        assert role["username"] == "kairo_knowledge_reader"
        assert role["read_only"] == "on"
        assert not any(role[key] for key in (
            "rolsuper", "rolcreatedb", "rolcreaterole", "rolreplication", "rolbypassrls", "can_create"
        ))
        for table in ("knowledge.documents", "knowledge.chunks"):
            privileges = conn.execute("""
                SELECT has_table_privilege(current_user,%s,'SELECT') AS can_read,
                       has_table_privilege(current_user,%s,'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') AS can_modify
            """, (table, table)).fetchone()
            assert privileges["can_read"] and not privileges["can_modify"]
    print("PASS | Knowledge reader permissions")


def compare(left, right):
    # Exact identity, ordering and source payload; tolerance for cosine arithmetic.
    stable = ("document_id", "chunk_id", "text", "page_numbers", "page_segments")
    if [[c[k] for k in stable] for c in left] != [[c[k] for k in stable] for c in right]:
        return False, None
    error = max((abs(a[k] - b[k]) for a, b in zip(left, right) for k in (
        "score", "semantic_score", "keyword_score", "field_bonus"
    )), default=0.0)
    return error <= 1e-5, error


def main():
    verify_permissions()
    source = retrieval.load_chunks()
    if not source:
        raise RuntimeError("No active JSON chunks to compare.")
    ids = list(dict.fromkeys(c["document_id"] for c in source))
    queries = [
        "What is the annual leave entitlement?",
        "How much is the monthly internet reimbursement?",
        "What is the approved cloud provider?",
        "What is the application fee?",
        "What are the employment responsibilities?",
        "What technologies and certifications are mentioned?",
        "What is the annual leave and what is the reimbursement policy?",
        "Tell me about SAP BTP.",
        "What is the password security policy?",
        "What is the payment status?",
    ]
    cases = [(f"global-{i+1}", query, {}) for i, query in enumerate(queries)]
    for i, doc_id in enumerate(ids):
        # A local text fragment generates a scoped query; never print its content.
        text = next(c["text"] for c in source if c["document_id"] == doc_id)
        cases.append((f"single-document-{i+1}", text[:180], {"document_id": doc_id}))
    cases.extend([
        ("multi-document", "What are the policy details?", {"document_ids": ids[:2]}),
        ("unknown-document", "policy", {"document_id": "kairo-unknown-document"}),
        ("empty-document-scope", "policy", {"document_ids": []}),
        ("top-k-1", queries[0], {"top_k": 1}),
        ("threshold", queries[1], {"min_score": 0.95}),
    ])
    cached_embed = lru_cache(maxsize=256)(retrieval.embed_text)
    errors, timings = [], {"json": [], "postgresql": []}
    failed = 0
    with patch.object(retrieval, "embed_text", cached_embed):
        for label, query, kwargs in cases:
            # Precompute query embeddings so timed paths compare retrieval, not ML inference.
            top_k = kwargs.get("top_k", 3)
            for part in retrieval.split_query(query) if top_k >= 2 else [query]:
                cached_embed(part)
            outputs = {}
            for mode in ("json", "postgresql"):
                with backend(mode):
                    start = perf_counter()
                    outputs[mode] = retrieval.retrieve(query, **kwargs)
                    timings[mode].append((perf_counter() - start) * 1000)
            match, error = compare(outputs["json"], outputs["postgresql"])
            if error is not None:
                errors.append(error)
            failed += int(not match)
            print(f"{'PASS' if match else 'FAIL'} | {label} | JSON={len(outputs['json'])} | PostgreSQL={len(outputs['postgresql'])}")
    print(f"Parity: {len(cases)-failed}/{len(cases)}")
    print(f"Maximum comparable score difference: {max(errors, default=0.0):.3g}")
    print(f"Mean JSON retrieval latency (embedding cached): {mean(timings['json']):.3f} ms")
    print(f"Mean PostgreSQL retrieval latency (embedding cached): {mean(timings['postgresql']):.3f} ms")
    print("RETRIEVAL PARITY PASSED" if not failed else "RETRIEVAL PARITY FAILED; keep JSON active.")
    return 1 if failed else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"FAILED | {type(exc).__name__}")
        if isinstance(exc, knowledge_runtime.KnowledgeDatabaseError):
            print(str(exc))
        raise SystemExit(1) from None
