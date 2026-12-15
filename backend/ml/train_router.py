
import json
import time
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
)

from app.services.embedding_service import (
    MODEL_NAME,
    embed_chunks,
)
from app.services.routing_service import route_query


BASE_DIR = Path(__file__).resolve().parent
DATASET_PATH = BASE_DIR / "routing_dataset.json"
ARTIFACT_DIR = BASE_DIR / "artifacts"

DOMAINS = ["hr", "finance", "it", "sap"]
RANDOM_STATE = 42

THRESHOLDS = np.arange(0.30, 0.76, 0.05)


def load_dataset():
    return json.loads(
        DATASET_PATH.read_text(encoding="utf-8")
    )


def prepare_split(data, split):
    records = [
        item for item in data
        if item["split"] == split
    ]

    queries = [item["query"] for item in records]

    labels = np.array([
        [
            int(domain in item["domains"])
            for domain in DOMAINS
        ]
        for item in records
    ])

    print(f"\nEmbedding {split}: {len(queries)} queries")

    embeddings = np.asarray(
        embed_chunks(queries),
        dtype=np.float32,
    )

    print("Feature matrix:", embeddings.shape)
    print("Label matrix:", labels.shape)

    return queries, embeddings, labels


def train_classifiers(X, y):
    classifiers = {}

    for index, domain in enumerate(DOMAINS):
        classifier = LogisticRegression(
            C=1.0,
            max_iter=1000,
            class_weight="balanced",
            random_state=RANDOM_STATE,
        )

        classifier.fit(X, y[:, index])
        classifiers[domain] = classifier

        print(f"Trained classifier: {domain}")

    return classifiers


def predict_probabilities(classifiers, X):
    return np.column_stack([
        classifiers[domain].predict_proba(X)[:, 1]
        for domain in DOMAINS
    ])


def apply_threshold(probabilities, threshold):
    predictions = (
        probabilities >= threshold
    ).astype(int)

    # Preserve the existing maximum of two
    # specialized agents per query.
    too_many = predictions.sum(axis=1) > 2

    # Queries spanning too many domains
    # are routed to the General Agent.
    predictions[too_many] = 0

    return predictions


def select_threshold(probabilities, labels):
    best_threshold = 0.50
    best_score = -1.0

    print("\nValidation threshold evaluation:")

    for threshold in THRESHOLDS:
        predictions = apply_threshold(
            probabilities, threshold
        )

        score = f1_score(
            labels,
            predictions,
            average="macro",
            zero_division=0,
        )

        print(
            f"Threshold {threshold:.2f} "
            f"| Macro-F1: {score:.4f}"
        )

        if score > best_score:
            best_score = score
            best_threshold = float(threshold)

    return round(best_threshold, 2)


def deterministic_predictions(queries):
    predictions = []

    for query in queries:
        decision = route_query(query)

        predictions.append([
            int(domain in decision.agent_ids)
            for domain in DOMAINS
        ])

    return np.asarray(predictions)


def evaluate(labels, predictions, name):
    metrics = {
        "exact_match_accuracy": float(
            accuracy_score(labels, predictions)
        ),
        "micro_precision": float(
            precision_score(
                labels,
                predictions,
                average="micro",
                zero_division=0,
            )
        ),
        "micro_recall": float(
            recall_score(
                labels,
                predictions,
                average="micro",
                zero_division=0,
            )
        ),
        "micro_f1": float(
            f1_score(
                labels,
                predictions,
                average="micro",
                zero_division=0,
            )
        ),
        "macro_f1": float(
            f1_score(
                labels,
                predictions,
                average="macro",
                zero_division=0,
            )
        ),
    }

    cross_domain = labels.sum(axis=1) > 1
    general = labels.sum(axis=1) == 0

    for key, mask in [
        ("cross_domain_accuracy", cross_domain),
        ("general_accuracy", general),
    ]:
        metrics[key] = (
            float(
                accuracy_score(
                    labels[mask],
                    predictions[mask],
                )
            )
            if mask.any()
            else None
        )

    print(f"\n--- {name} ---")

    for key, value in metrics.items():
        if value is not None:
            print(f"{key}: {value:.4f}")

    print("\nPer-domain F1:")

    scores = f1_score(
        labels,
        predictions,
        average=None,
        zero_division=0,
    )

    metrics["per_domain_f1"] = {}

    for domain, score in zip(DOMAINS, scores):
        print(f"{domain}: {score:.4f}")
        metrics["per_domain_f1"][domain] = float(score)

    return metrics


def show_errors(queries, labels, predictions):
    print("\n--- ML Routing Errors ---")

    errors = []

    for query, expected, predicted in zip(
        queries, labels, predictions
    ):
        if np.array_equal(expected, predicted):
            continue

        expected_domains = [
            domain
            for domain, value in zip(DOMAINS, expected)
            if value
        ]

        predicted_domains = [
            domain
            for domain, value in zip(DOMAINS, predicted)
            if value
        ]

        error = {
            "query": query,
            "expected": expected_domains or ["general"],
            "predicted": predicted_domains or ["general"],
        }

        errors.append(error)

        print(f"\nQuery: {query}")
        print("Expected:", error["expected"])
        print("Predicted:", error["predicted"])

    print(f"\nTotal incorrect predictions: {len(errors)}")

    return errors


def save_artifacts(
    classifiers,
    threshold,
    results,
    embedding_dimension,
):
    ARTIFACT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    # Store learned parameters as JSON instead of
    # executable pickle-based model artifacts.
    artifact = {
        "version": 1,
        "embedding_model": MODEL_NAME,
        "embedding_dimension": embedding_dimension,
        "normalized_embeddings": True,
        "domains": DOMAINS,
        "threshold": threshold,
        "max_selected_agents": 2,
        "classifiers": {
            domain: {
                "weights": (
                    classifier.coef_[0].tolist()
                ),
                "bias": float(
                    classifier.intercept_[0]
                ),
            }
            for domain, classifier
            in classifiers.items()
        },
    }

    model_path = ARTIFACT_DIR / "routing_model.json"
    results_path = ARTIFACT_DIR / "evaluation_results.json"

    model_path.write_text(
        json.dumps(artifact, indent=2),
        encoding="utf-8",
    )

    results_path.write_text(
        json.dumps(results, indent=2),
        encoding="utf-8",
    )

    print("\nArtifacts saved:")
    print(model_path)
    print(results_path)


def main():
    started = time.perf_counter()

    data = load_dataset()

    print("KAIRO — ML Routing Training")
    print("Dataset size:", len(data))
    print("Embedding model:", MODEL_NAME)

    _, X_train, y_train = prepare_split(
        data, "train"
    )

    _, X_val, y_val = prepare_split(
        data, "validation"
    )

    test_queries, X_test, y_test = prepare_split(
        data, "test"
    )

    print("\n--- Training ---")

    classifiers = train_classifiers(
        X_train, y_train
    )

    validation_probabilities = predict_probabilities(
        classifiers, X_val
    )

    threshold = select_threshold(
        validation_probabilities,
        y_val,
    )

    print(f"\nSelected threshold: {threshold:.2f}")

    test_probabilities = predict_probabilities(
        classifiers, X_test
    )

    ml_predictions = apply_threshold(
        test_probabilities,
        threshold,
    )

    keyword_predictions = deterministic_predictions(
        test_queries
    )

    keyword_metrics = evaluate(
        y_test,
        keyword_predictions,
        "Deterministic Routing",
    )

    ml_metrics = evaluate(
        y_test,
        ml_predictions,
        "ML Semantic Routing",
    )

    errors = show_errors(
        test_queries,
        y_test,
        ml_predictions,
    )

    results = {
        "dataset_size": len(data),
        "training_samples": len(X_train),
        "validation_samples": len(X_val),
        "test_samples": len(X_test),
        "selected_threshold": threshold,
        "deterministic": keyword_metrics,
        "ml": ml_metrics,
        "ml_errors": errors,
        "elapsed_seconds": round(
            time.perf_counter() - started, 3
        ),
    }

    save_artifacts(
        classifiers,
        threshold,
        results,
        X_train.shape[1],
    )

    print("\nTotal execution time:")
    print(f"{results['elapsed_seconds']:.2f} seconds")

    print("\nTraining and evaluation completed.")


if __name__ == "__main__":
    main()
