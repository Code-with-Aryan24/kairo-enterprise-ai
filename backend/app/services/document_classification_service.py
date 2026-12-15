
import numpy as np

from app.services.ml_routing_service import (
    load_routing_model,
    EXPECTED_DOMAINS,
    EXPECTED_DIMENSION,
)


# Conservative experimental threshold for
# document suggestions, not query routing.
DOCUMENT_THRESHOLD = 0.70


def suggest_document_domains(embeddings):

    if len(embeddings) == 0:
        return {
            "suggested_domains": [],
            "domain_scores": {},
            "supporting_chunks": {},
            "threshold": DOCUMENT_THRESHOLD,
            "analysed_chunks": 0,
        }

    model = load_routing_model()

    matrix = np.asarray(
        embeddings,
        dtype=np.float64,
    )

    if (
        matrix.ndim != 2
        or matrix.shape[1] != EXPECTED_DIMENSION
    ):
        raise ValueError(
            "Invalid document embedding dimensions."
        )

    if not np.isfinite(matrix).all():
        raise ValueError(
            "Invalid document embedding values."
        )

    # Apply the trained classifiers to all
    # document chunks in a single operation.
    logits = (
        matrix @ model["weights"].T
        + model["biases"]
    )

    probabilities = 1.0 / (
        1.0 + np.exp(-np.clip(logits, -500, 500))
    )

    # Retain the strongest relevance score
    # observed for each domain.
    max_scores = probabilities.max(axis=0)

    support_counts = (
        probabilities >= DOCUMENT_THRESHOLD
    ).sum(axis=0)

    domain_scores = {
        domain: float(score)
        for domain, score in zip(
            EXPECTED_DOMAINS,
            max_scores,
        )
    }

    supporting_chunks = {
        domain: int(count)
        for domain, count in zip(
            EXPECTED_DOMAINS,
            support_counts,
        )
    }

    ranked = sorted(
        domain_scores.items(),
        key=lambda item: item[1],
        reverse=True,
    )

    suggested_domains = [
        domain
        for domain, score in ranked
        if score >= DOCUMENT_THRESHOLD
    ]

    return {
        "suggested_domains": suggested_domains,
        "domain_scores": domain_scores,
        "supporting_chunks": supporting_chunks,
        "threshold": DOCUMENT_THRESHOLD,
        "analysed_chunks": len(matrix),
    }
