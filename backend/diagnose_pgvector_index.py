from app.database.knowledge_runtime import postgres_reader


TOP_K = 5

QUERY = """
    SELECT document_id, chunk_id
    FROM knowledge.chunks
    ORDER BY embedding OPERATOR(public.<=>) %s::public.vector
    LIMIT 5
"""


def main():

    print("=" * 60)
    print("KAIRO - PGVECTOR INDEX EVALUATION")
    print("=" * 60)

    recalls = []

    with postgres_reader() as conn:

        samples = conn.execute("""
            SELECT embedding::text AS vector
            FROM knowledge.chunks
            WHERE (embedding OPERATOR(public.<=>) embedding) < 1
            ORDER BY document_id, chunk_id
            LIMIT 5
        """).fetchall()

        if not samples:
            raise RuntimeError("No usable embeddings found.")

        for number, sample in enumerate(samples, 1):

            vector = sample["vector"]

            # Exact nearest-neighbor search
            conn.execute("SET LOCAL enable_seqscan = on")
            conn.execute("SET LOCAL enable_indexscan = off")
            conn.execute("SET LOCAL enable_bitmapscan = off")

            exact = conn.execute(
                QUERY, (vector,)
            ).fetchall()

            # HNSW approximate search
            conn.execute("SET LOCAL enable_seqscan = off")
            conn.execute("SET LOCAL enable_indexscan = on")

            approximate = conn.execute(
                QUERY, (vector,)
            ).fetchall()

            exact_ids = {
                (row["document_id"], row["chunk_id"])
                for row in exact
            }

            approximate_ids = {
                (row["document_id"], row["chunk_id"])
                for row in approximate
            }

            recall = (
                len(exact_ids & approximate_ids)
                / len(exact_ids)
            )

            recalls.append(recall)

            print(f"Sample {number} | Recall@{TOP_K}: {recall:.2%}")

        print("\nHNSW QUERY EXECUTION PLAN")

        plan = conn.execute(
            "EXPLAIN (ANALYZE, BUFFERS) " + QUERY,
            (samples[0]["vector"],),
        ).fetchall()

        plan_lines = [
            row["QUERY PLAN"] for row in plan
        ]

        for line in plan_lines:
            print(line)

        index_used = any(
            "idx_chunks_embedding_hnsw" in line
            for line in plan_lines
        )

        print("\n" + "=" * 60)
        print(f"Queries evaluated: {len(recalls)}")
        print(f"Average Recall@{TOP_K}: {sum(recalls)/len(recalls):.2%}")
        print(f"HNSW index used: {index_used}")
        print("=" * 60)

        if not index_used:
            raise RuntimeError("HNSW index scan not confirmed.")


if __name__ == "__main__":
    main()