import json
import math
import os
import logging
from collections import Counter
import re
from pathlib import Path

import numpy as np

from app.services.embedding_service import embed_text
from app.database import knowledge_runtime
from app.services.telemetry_service import increment_counter, measure_stage


CHUNKS_DIR = Path("storage/chunks")
logger = logging.getLogger(__name__)


# Common words that add little value to keyword matching.
STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were",
    "what", "which", "who", "whom", "where", "when",
    "why", "how", "do", "does", "did", "for", "of",
    "in", "on", "at", "to", "from", "with", "and",
    "or", "my", "me", "i", "it", "this", "that",
    "be", "listed", "provided", "mentioned", "tell",
    "give", "please",
}


def cosine_similarity(vector_a, vector_b):
    """Calculate cosine similarity between two vectors."""
    vector_a = np.asarray(vector_a, dtype=float)
    vector_b = np.asarray(vector_b, dtype=float)

    if vector_a.shape != vector_b.shape:
        return 0.0

    if (
        not np.all(np.isfinite(vector_a))
        or not np.all(np.isfinite(vector_b))
    ):
        return 0.0

    denominator = (
        np.linalg.norm(vector_a)
        * np.linalg.norm(vector_b)
    )

    if denominator == 0:
        return 0.0

    return float(np.dot(vector_a, vector_b) / denominator)


def load_chunks():
    """Load valid chunks and skip those with invalid embeddings."""
    chunks = []

    if not CHUNKS_DIR.exists():
        print(f"Chunks directory not found: {CHUNKS_DIR}")
        return chunks

    for chunk_file in CHUNKS_DIR.glob("*.json"):
        # Do not load backup files as active document data.
        if chunk_file.name.endswith(".backup.json"):
            continue

        try:
            data = json.loads(
                chunk_file.read_text(encoding="utf-8")
            )
        except (json.JSONDecodeError, OSError) as exc:
            print(
                f"Skipping unreadable chunk file "
                f"{chunk_file}: {exc}"
            )
            continue

        document_id = data.get("document_id")

        if not document_id:
            print(
                f"Skipping {chunk_file.name}: "
                "document ID is missing."
            )
            continue

        for chunk in data.get("chunks", []):
            embedding = chunk.get("embedding")

            if not isinstance(embedding, list) or not embedding:
                print(
                    f"Skipping chunk {chunk.get('chunk_id')} "
                    f"in {chunk_file.name}: "
                    "missing or invalid embedding."
                )
                continue

            try:
                vector = np.asarray(embedding, dtype=float)
            except (TypeError, ValueError):
                print(
                    f"Skipping chunk {chunk.get('chunk_id')} "
                    f"in {chunk_file.name}: "
                    "embedding is not numeric."
                )
                continue

            if (
                vector.ndim != 1
                or not np.all(np.isfinite(vector))
            ):
                print(
                    f"Skipping chunk {chunk.get('chunk_id')} "
                    f"in {chunk_file.name}: "
                    "malformed embedding vector."
                )
                continue

            if (
                not isinstance(chunk.get("text"), str)
                or not chunk["text"].strip()
                or "chunk_id" not in chunk
            ):
                print(
                    f"Skipping malformed chunk "
                    f"in {chunk_file.name}."
                )
                continue

            chunks.append(
    {
        "document_id": document_id,
        "chunk_id": chunk["chunk_id"],
        "text": chunk["text"],
        "page_numbers": chunk.get("page_numbers") or [],
        "page_segments": chunk.get("page_segments") or [],
        "embedding": vector.tolist(),
    }
)

    print(f"Loaded {len(chunks)} valid chunks.")
    return chunks


def tokenize(text):
    """Normalize text and extract word tokens."""
    return re.findall(r"\b\w+\b", text.lower())


def meaningful_tokens(text):
    """Remove common words that add little search value."""
    return [
        token
        for token in tokenize(text)
        if token not in STOPWORDS
    ]



def build_idf_weights(chunks):
    """Calculate corpus-level keyword importance."""
    document_frequency = Counter()
    total_chunks = len(chunks)

    for chunk in chunks:
        tokens = set(meaningful_tokens(chunk["text"]))
        document_frequency.update(tokens)

    return {
        token: math.log((total_chunks + 1) / (frequency + 1)) + 1.0
        for token, frequency in document_frequency.items()
    }


def keyword_score(query, text, idf_weights=None):
    """Calculate IDF-weighted query-word overlap."""
    query_words = set(meaningful_tokens(query))
    text_words = set(meaningful_tokens(text))

    if not query_words:
        return 0.0

    if idf_weights is None:
        idf_weights = {}

    total_weight = sum(idf_weights.get(word, 1.0) for word in query_words)
    matched_weight = sum(
        idf_weights.get(word, 1.0)
        for word in query_words.intersection(text_words)
    )

    return matched_weight / total_weight


def field_match_bonus(query, text):
    """
    Prioritize chunks containing actual qualification details
    and down-rank chunks that only mention eligibility rules.
    """
    query_text = query.lower()
    document_text = text.lower()
    bonus = 0.0

    degree_query = any(       #used for specific phrases
        phrase in query_text
        for phrase in (
            "qualifying degree",
            "degree",
            "graduation",
            "educational qualification",
            "education qualification",
            "what degree",
        )
    )

    if degree_query:
        degree_patterns = (
            r"\bb\.?\s*tech\.?\b",
            r"\bbtech\b",
            r"\bbachelor\b",
            r"\bcomputer science\b",
            r"\bengineering\b",
            r"\bengg\b",
            r"\byear of graduation\b",
        )

        matched_patterns = sum(
            1
            for pattern in degree_patterns
            if re.search(pattern, document_text)
        )

        if matched_patterns >= 3:
            bonus += 0.30
        elif matched_patterns >= 1:
            bonus += 0.18

        eligibility_only = (
            "qualifying degree" in document_text
            and not any(
                re.search(pattern, document_text)
                for pattern in (
                    r"\bb\.?\s*tech\.?\b",
                    r"\bbtech\b",
                    r"\bbachelor\b",
                    r"\bdiploma\b",
                    r"\bcomputer science\b",
                    r"\byear of graduation\b",
                )
            )
        )

        if eligibility_only:
            bonus -= 0.20

    # GATE paper-code questions.
    code_query = (
        "paper code" in query_text
        or "gate code" in query_text
    )

    if code_query:
        if "paper code" in document_text:
            bonus += 0.15
        elif (
            "gate" in document_text
            and re.search(
                r"\b(?:cs|ec|ee|me|ce|da|ma|ph|ch)\b",
                document_text,
            )
        ):
            bonus += 0.08

    return bonus


# Month names used to recognize employment date ranges.
MONTH_PATTERN = (
    r"Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|"
    r"May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|"
    r"Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?"
)

DATE_RANGE_PATTERN = re.compile(
    rf"\b(?:{MONTH_PATTERN})\s+\d{{4}}\s*[-ÃƒÆ’Ã‚Â¢ÃƒÂ¢Ã¢â‚¬Å¡Ã‚Â¬ÃƒÂ¢Ã¢â€šÂ¬Ã…â€œ]\s*"
    rf"(?:(?:{MONTH_PATTERN})\s+\d{{4}}|Present|Current)\b",
    re.IGNORECASE,
)

EMPLOYMENT_TERMS = {
    "employment",
    "experience",
    "professional",
    "work",
    "job",
    "jobs",
    "role",
    "roles",
    "position",
    "positions",
    "internship",
    "internships",
    "career",
    "careers",
}

ROLE_EVIDENCE_PATTERN = re.compile(
    r"\b("
    r"intern|internship|manager|treasurer|"
    r"secretary|partner|analyst|engineer|"
    r"developer|consultant|associate|"
    r"coordinator|executive|director|"
    r"lead|assistant|videography|"
    r"content creation|"
    r")\b",
    re.IGNORECASE,
)




def is_employment_query(query):
    """Identify questions specifically about employment history."""

    tokens = set(tokenize(query))

    direct_employment_terms = {
        "employment",
        "job",
        "jobs",
        "role",
        "roles",
        "position",
        "positions",
        "internship",
        "internships",
        "career",
        "careers",
    }

    if tokens.intersection(direct_employment_terms):
        return True

    experience_terms = {
        "experience",
        "professional",
    }

    date_terms = {
        "date",
        "dates",
        "duration",
        "durations",
        "tenure",
        "timeline",
        "timelines",
    }

    return (
        bool(tokens.intersection(experience_terms))
        and bool(tokens.intersection(date_terms))
    )




def has_employment_evidence(text):
    """Check whether a chunk contains both a date range and role evidence."""
    has_dates = bool(DATE_RANGE_PATTERN.search(text))
    has_role = bool(ROLE_EVIDENCE_PATTERN.search(text))

    return has_dates and has_role




def _retrieve_single(
    query,
    top_k=3,
    min_score=0.20,
    document_id=None,
    document_ids=None,
):
    """
    Uses normal relevance filtering first. For employment-history
    questions, a conservative evidence-based fallback can recover
    chunks containing both employment date ranges and role evidence.
    """

    if not isinstance(query, str) or not query.strip():
        return []

    if top_k < 1:
        return []

    increment_counter("retrieval_calls")
    query_embedding = embed_text(query)
    query_vector = np.asarray(query_embedding, dtype=float)

    if (
        query_vector.ndim != 1
        or query_vector.size == 0
        or not np.all(np.isfinite(query_vector))
    ):
        raise ValueError("Query embedding is empty or invalid.")

    postgres_mode = knowledge_runtime.selected_backend() == "postgresql"
    if postgres_mode:
        chunks = knowledge_runtime.load_scored_chunks(
            query_vector, document_id=document_id, document_ids=document_ids
        )
    else:
        chunks = load_chunks()
    idf_weights = build_idf_weights(chunks)

    # Restrict candidates before scoring and evidence expansion.
    if document_id is not None:
        chunks = [c for c in chunks if c["document_id"] == document_id]
    elif document_ids is not None:
        allowed = set(document_ids)
        chunks = [c for c in chunks if c["document_id"] in allowed]

    scored_chunks = []

    for chunk in chunks:
        if postgres_mode:
            semantic_score = chunk["semantic_score"]
            if semantic_score is None:
                raise knowledge_runtime.KnowledgeDatabaseError("Missing scoped cosine score.")
        else:
            semantic_score = cosine_similarity(
                query_vector,
                chunk["embedding"],
            )

        lexical_score = keyword_score(
            query,
            chunk["text"],
            idf_weights,
        )

        field_bonus = field_match_bonus(
            query,
            chunk["text"],
        )

        combined_score = (
            0.7 * semantic_score
            + 0.3 * lexical_score
            + field_bonus
        )

        scored_chunks.append(
            {
                "document_id": chunk["document_id"],
                "chunk_id": chunk["chunk_id"],
                "text": chunk["text"],
                "page_numbers": chunk["page_numbers"],
                "page_segments": chunk["page_segments"],
                "score": combined_score,
                "semantic_score": semantic_score,
                "keyword_score": lexical_score,
                "field_bonus": field_bonus,
            }
        )

    scored_chunks.sort(
        key=lambda item: item["score"],
        reverse=True,
    )

    # Normal retrieval remains the primary strategy.
    filtered_chunks = [
        chunk
        for chunk in scored_chunks
        if chunk["score"] >= min_score
    ]

    results = filtered_chunks[:top_k]

    increment_counter("scored_candidates", len(scored_chunks))
    increment_counter("threshold_candidates", len(filtered_chunks))

    fallback_used = False

    # Employment-specific fallback:
    # Only activate when normal retrieval returns insufficient results.
    if (
        is_employment_query(query)
        and len(results) < top_k
    ):
        existing_ids = {
            (chunk["document_id"], chunk["chunk_id"])
            for chunk in results
        }

        fallback_candidates = [
            chunk
            for chunk in scored_chunks
            if (
                (chunk["document_id"], chunk["chunk_id"])
                not in existing_ids
                and chunk["semantic_score"] >= 0.15
                and has_employment_evidence(chunk["text"])
            )
        ]

        fallback_candidates.sort(
            key=lambda item: item["score"],
            reverse=True,
        )

        if fallback_candidates:
            fallback_used = True
            increment_counter("employment_fallbacks")
            results.extend(
                fallback_candidates[:top_k - len(results)]
            )

    results = expand_adjacent_chunk(
        query, results, scored_chunks, top_k
    )

    logger.debug(
        "Retrieval: scored=%d, above_threshold=%d, returned=%d, fallback=%s",
        len(scored_chunks), len(filtered_chunks), len(results), fallback_used,
    )

    if os.getenv("KAIRO_DEBUG_CONTENT", "false").lower() == "true":
        print("\n--- KAIRO RETRIEVAL DEBUG ---")
        print("Query:", query)
        print("Minimum score:", min_score)
        print("Scored candidates:", len(scored_chunks))
        print("Candidates above threshold:", len(filtered_chunks))
        print("Employment fallback used:", fallback_used)
        print("Chunks returned:", len(results))

        for chunk in results:
            print("Document ID:", chunk["document_id"])
            print("Chunk ID:", chunk["chunk_id"])
            print("Pages:", chunk["page_numbers"])
            print(f"Score: {chunk['score']:.4f}")
            print(f"Semantic score: {chunk['semantic_score']:.4f}")
            print(f"Keyword score: {chunk['keyword_score']:.4f}")
            print(f"Field bonus: {chunk['field_bonus']:.4f}")
            print("Content:", repr(chunk["text"]))
            print("-" * 20)

    return results

# Bounded, evidence-aware expansion. Stored text is never modified.
def _query_matches(query, text):
    words = set(meaningful_tokens(query))
    tokens = set(tokenize(text))
    return {word for word in words
            if word in tokens or word + word in tokens}


def expand_adjacent_chunk(query, results, scored_chunks, top_k):
    """Reserve at most one context slot for a useful adjacent chunk."""
    if not results or top_k < 2:
        return results
    anchor = results[0]
    if type(anchor["chunk_id"]) is not int:
        return results
    existing = {(c["document_id"], c["chunk_id"]) for c in results}
    covered = set()
    for chunk in results:
        if chunk["document_id"] == anchor["document_id"]:
            covered.update(_query_matches(query, chunk["text"]))
    candidates = []
    for chunk in scored_chunks:
        if chunk["document_id"] != anchor["document_id"]:
            continue
        if type(chunk["chunk_id"]) is not int:
            continue
        if abs(chunk["chunk_id"] - anchor["chunk_id"]) != 1:
            continue
        if (chunk["document_id"], chunk["chunk_id"]) in existing:
            continue
        new_terms = _query_matches(query, chunk["text"]) - covered
        if new_terms:
            candidates.append((len(new_terms), chunk["score"], chunk))
    if not candidates:
        return results
    neighbor = max(candidates, key=lambda item: item[:2])[2]
    increment_counter("adjacent_expansions")
    logger.debug("Adjacent evidence expansion used")
    return results[:top_k - 1] + [neighbor]


_COMPOUND_SEPARATOR = re.compile(
    r"\s*,?\s+and\s+(?=(?:what|when|where|who|why|how|which|is|are|was|were|has|have|did|does|do|can|could|should)\b)",
    re.IGNORECASE,
)


def split_query(query):
    """Split at most two explicitly phrased independent questions."""
    parts = _COMPOUND_SEPARATOR.split(query.strip(), maxsplit=1)
    if len(parts) != 2 or not all(meaningful_tokens(p) for p in parts):
        return [query]
    return [part.strip().rstrip("?, ") + "?" for part in parts]


def retrieve(query, top_k=3, min_score=0.20, document_id=None, *, document_ids=None):
    """Retrieve bounded contexts and record execution metrics."""
    with measure_stage("retrieval"):
        if not isinstance(query, str) or not query.strip() or top_k < 1:
            return []
        if document_id is not None and document_ids is not None:
            raise ValueError("Use document_id or document_ids, not both.")
        if document_ids is not None:
            if isinstance(document_ids, str):
                raise TypeError("document_ids must be a collection of IDs.")
            document_ids = frozenset(document_ids)
            if not document_ids:
                return []
        def retrieve_part(part):
            if document_ids is None:
                return _retrieve_single(part, top_k, min_score, document_id)
            return _retrieve_single(part, top_k, min_score, document_ids=document_ids)

        parts = split_query(query) if top_k >= 2 else [query]
        increment_counter("subqueries", len(parts))
        if len(parts) == 1:
            results = retrieve_part(query)
        else:
            ranked_lists = [
                retrieve_part(part)
                for part in parts
            ]
            results = []
            seen = set()
            for rank in range(max(map(len, ranked_lists), default=0)):
                for ranked in ranked_lists:
                    if rank >= len(ranked):
                        continue
                    chunk = ranked[rank]
                    key = (chunk["document_id"], chunk["chunk_id"])
                    if key not in seen:
                        seen.add(key)
                        results.append(chunk)
                        if len(results) == top_k:
                            break
                if len(results) == top_k:
                    break
        increment_counter("retrieved_chunks", len(results))
        return results
