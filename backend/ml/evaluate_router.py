
import json
import time
from collections import Counter
from datetime import datetime, timezone

import numpy as np

from ml.train_router import (
    DOMAINS,
    ARTIFACT_DIR,
    load_dataset,
    evaluate,
)

from app.services.routing_service import route_query

from app.services.ml_routing_service import (
    load_routing_model,
    predict_domains,
)

from app.services.hybrid_routing_service import (
    route_hybrid,
)


ROUTERS = {
    "deterministic": route_query,
    "ml": predict_domains,
    "hybrid": route_hybrid,
}

ROUTER_NAMES = {
    "deterministic": "Deterministic Keyword Routing",
    "ml": "ML Semantic Routing",
    "hybrid": "Hybrid Routing",
}


def encode_domains(domains):

    return [
        int(domain in domains)
        for domain in DOMAINS
    ]


def decode_domains(values):

    return [
        domain
        for domain, value in zip(DOMAINS, values)
        if value
    ] or ["general"]


def collect_errors(queries, labels, predictions):

    errors = []

    for query, expected, predicted in zip(
        queries, labels, predictions
    ):

        if np.array_equal(expected, predicted):
            continue

        errors.append({
            "query": query,
            "expected": decode_domains(expected),
            "predicted": decode_domains(predicted),
        })

    return errors


def warm_up():

    print("\nWarming up routing services...")

    load_routing_model()

    query = "What is the employee leave policy?"

    for router in ROUTERS.values():
        router(query)

    print("Warm-up completed.")


def main():

    print("=" * 65)
    print("KAIRO - Comparative Routing Evaluation")
    print("=" * 65)

    dataset = load_dataset()

    records = [
        item
        for item in dataset
        if item["split"] == "test"
    ]

    if not records:
        raise ValueError("Test dataset is empty.")

    queries = [
        item["query"]
        for item in records
    ]

    labels = np.asarray([
        encode_domains(item["domains"])
        for item in records
    ])

    print("Dataset size:", len(dataset))
    print("Test samples:", len(records))
    print(
        "Cross-domain samples:",
        int((labels.sum(axis=1) > 1).sum()),
    )
    print(
        "General samples:",
        int((labels.sum(axis=1) == 0).sum()),
    )

    model = load_routing_model()

    print("ML threshold:", model["threshold"])
    print(
        "Maximum specialized agents:",
        model["max_selected_agents"],
    )

    warm_up()

    predictions = {
        name: []
        for name in ROUTERS
    }

    latencies = {
        name: []
        for name in ROUTERS
    }

    decision_sources = Counter()

    fallback_count = 0

    started = time.perf_counter()

    # Rotate execution order to reduce systematic
    # timing advantages for any particular router.

    router_keys = list(ROUTERS)

    for index, query in enumerate(queries):

        offset = index % len(router_keys)

        execution_order = (
            router_keys[offset:]
            + router_keys[:offset]
        )

        for name in execution_order:

            start = time.perf_counter()

            decision = ROUTERS[name](query)

            elapsed_ms = (
                time.perf_counter() - start
            ) * 1000

            latencies[name].append(elapsed_ms)

            predictions[name].append(
                encode_domains(decision.agent_ids)
            )

            if name == "hybrid":

                decision_sources[
                    decision.decision_source
                ] += 1

                fallback_count += int(
                    decision.fallback_used
                )

        if (
            (index + 1) % 10 == 0
            or index + 1 == len(queries)
        ):
            print(
                f"Evaluated {index + 1}/{len(queries)} queries"
            )

    results = {
        "evaluated_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "dataset_size": len(dataset),
        "test_samples": len(records),
        "ml_threshold": model["threshold"],
        "evaluation_type": (
            "Exploratory comparison on existing test split"
        ),
        "routers": {},
    }

    for name in ROUTERS:

        matrix = np.asarray(predictions[name])

        metrics = evaluate(
            labels,
            matrix,
            ROUTER_NAMES[name],
        )

        errors = collect_errors(
            queries,
            labels,
            matrix,
        )

        timing = np.asarray(latencies[name])

        metrics.update({
            "correct_predictions": (
                len(queries) - len(errors)
            ),
            "incorrect_predictions": len(errors),
            "average_latency_ms": float(
                timing.mean()
            ),
            "median_latency_ms": float(
                np.median(timing)
            ),
            "p95_latency_ms": float(
                np.percentile(timing, 95)
            ),
            "errors": errors,
        })

        results["routers"][name] = metrics

        print(
            f"Correct predictions: "
            f"{metrics['correct_predictions']}/{len(queries)}"
        )

        print(
            f"Average latency: "
            f"{metrics['average_latency_ms']:.3f} ms"
        )

        print(
            f"Median latency: "
            f"{metrics['median_latency_ms']:.3f} ms"
        )

        print(
            f"P95 latency: "
            f"{metrics['p95_latency_ms']:.3f} ms"
        )

    results["hybrid_decision_sources"] = dict(
        decision_sources
    )

    results["hybrid_fallback_count"] = fallback_count

    # Compare hybrid and ML predictions query by query.

    ml_correct = np.all(
        np.asarray(predictions["ml"]) == labels,
        axis=1,
    )

    hybrid_correct = np.all(
        np.asarray(predictions["hybrid"]) == labels,
        axis=1,
    )

    rescued = int(
        (~ml_correct & hybrid_correct).sum()
    )

    regressed = int(
        (ml_correct & ~hybrid_correct).sum()
    )

    results["hybrid_vs_ml"] = {
        "ml_errors_corrected_by_hybrid": rescued,
        "ml_correct_predictions_lost": regressed,
        "net_correct_prediction_change": (
            rescued - regressed
        ),
    }

    print("\n" + "=" * 65)
    print("COMPARATIVE SUMMARY")
    print("=" * 65)

    print(
        f"{'Metric':<26}"
        f"{'Keyword':>12}"
        f"{'ML':>12}"
        f"{'Hybrid':>12}"
    )

    print("-" * 62)

    comparison_metrics = [
        ("Exact accuracy", "exact_match_accuracy"),
        ("Micro F1", "micro_f1"),
        ("Macro F1", "macro_f1"),
        ("Cross-domain accuracy", "cross_domain_accuracy"),
        ("General accuracy", "general_accuracy"),
        ("Average latency (ms)", "average_latency_ms"),
        ("Median latency (ms)", "median_latency_ms"),
        ("P95 latency (ms)", "p95_latency_ms"),
        ("Incorrect predictions", "incorrect_predictions"),
    ]

    for label, key in comparison_metrics:

        values = [
            results["routers"][name][key]
            for name in ROUTERS
        ]

        formatted = [
            f"{value:.4f}"
            if value is not None
            else "N/A"
            for value in values
        ]

        print(
            f"{label:<26}"
            + "".join(
                f"{value:>12}"
                for value in formatted
            )
        )

    print("\nHybrid decision sources:")

    for source, count in sorted(
        decision_sources.items()
    ):
        print(f"{source}: {count}")

    print("\nHybrid routing fallbacks:", fallback_count)

    print("\nHybrid vs ML:")

    print("ML errors corrected:", rescued)
    print("ML correct predictions lost:", regressed)
    print("Net improvement:", rescued - regressed)

    print("\n--- Hybrid Routing Errors ---")

    for error in results["routers"]["hybrid"]["errors"]:

        print("\nQuery:", error["query"])
        print("Expected:", error["expected"])
        print("Predicted:", error["predicted"])

    results["elapsed_seconds"] = round(
        time.perf_counter() - started,
        3,
    )

    ARTIFACT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    output_path = (
        ARTIFACT_DIR
        / "comparative_evaluation.json"
    )

    output_path.write_text(
        json.dumps(results, indent=2),
        encoding="utf-8",
    )

    print("\nResults saved:", output_path)

    print(
        "Total evaluation time:",
        results["elapsed_seconds"],
        "seconds",
    )

    print("\nComparative evaluation completed.")


if __name__ == "__main__":
    main()
