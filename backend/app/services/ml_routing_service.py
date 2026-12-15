
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from app.services.embedding_service import (
    MODEL_NAME,
    embed_text,
)


MODEL_PATH = (
    Path(__file__).resolve().parents[2]
    / "ml"
    / "artifacts"
    / "routing_model.json"
)

EXPECTED_DOMAINS = ("hr", "finance", "it", "sap")
EXPECTED_DIMENSION = 384


@dataclass(frozen=True)
class MLRoutingPrediction:
    agent_ids: tuple[str, ...]
    probabilities: dict[str, float]
    threshold: float
    reason: str


@lru_cache(maxsize=1)
def load_routing_model():
    artifact = json.loads(
        MODEL_PATH.read_text(encoding="utf-8")
    )

    if artifact["version"] != 1:
        raise ValueError("Unsupported routing model version.")

    if artifact["embedding_model"] != MODEL_NAME:
        raise ValueError("Embedding model mismatch.")

    if artifact["embedding_dimension"] != EXPECTED_DIMENSION:
        raise ValueError("Embedding dimension mismatch.")

    if artifact["normalized_embeddings"] is not True:
        raise ValueError("Embedding normalization mismatch.")

    if tuple(artifact["domains"]) != EXPECTED_DOMAINS:
        raise ValueError("Invalid routing domains.")

    threshold = float(artifact["threshold"])

    if not 0 < threshold < 1:
        raise ValueError("Invalid classification threshold.")

    if artifact["max_selected_agents"] != 2:
        raise ValueError("Invalid agent selection limit.")

    weights = []
    biases = []

    for domain in EXPECTED_DOMAINS:
        classifier = artifact["classifiers"][domain]

        weight = np.asarray(
            classifier["weights"],
            dtype=np.float64,
        )

        bias = float(classifier["bias"])

        if weight.shape != (EXPECTED_DIMENSION,):
            raise ValueError(
                f"Invalid weights for {domain}."
            )

        if not np.isfinite(weight).all():
            raise ValueError(
                f"Non-finite weights for {domain}."
            )

        if not np.isfinite(bias):
            raise ValueError(
                f"Invalid bias for {domain}."
            )

        weights.append(weight)
        biases.append(bias)

    return {
        "weights": np.asarray(weights),
        "biases": np.asarray(biases),
        "threshold": threshold,
        "max_selected_agents": 2,
    }


def predict_domains(query: str) -> MLRoutingPrediction:

    if not query.strip():
        raise ValueError("Query cannot be empty.")

    model = load_routing_model()

    embedding = np.asarray(
        embed_text(query),
        dtype=np.float64,
    )

    if embedding.shape != (EXPECTED_DIMENSION,):
        raise ValueError("Invalid query embedding dimension.")

    if not np.isfinite(embedding).all():
        raise ValueError("Invalid query embedding values.")

    # Logistic Regression inference
    logits = (
        model["weights"] @ embedding
        + model["biases"]
    )

    # Numerically stable sigmoid
    probabilities = 1.0 / (
        1.0 + np.exp(-np.clip(logits, -500, 500))
    )

    scores = {
        domain: float(probability)
        for domain, probability in zip(
            EXPECTED_DOMAINS,
            probabilities,
        )
    }

    ranked = sorted(
        scores.items(),
        key=lambda item: item[1],
        reverse=True,
    )

    threshold = model["threshold"]

    selected = tuple(
        domain
        for domain, score in ranked
        if score >= threshold
    )

    if not selected:
        selected = ("general",)
        reason = "No domain reached the ML threshold."

    elif len(selected) > model["max_selected_agents"]:
        selected = ("general",)
        reason = "Too many domains reached the ML threshold."

    elif len(selected) == 1:
        reason = "Single semantic domain matched."

    else:
        reason = "Multiple semantic domains matched."

    return MLRoutingPrediction(
        agent_ids=selected,
        probabilities=scores,
        threshold=threshold,
        reason=reason,
    )
