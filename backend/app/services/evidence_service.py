
from dataclasses import dataclass

from app.services.agent_execution_service import (
    AgentExecutionResult,
)


@dataclass
class ConsolidatedEvidence:
    contexts: list[dict]
    retrieved_count: int
    unique_count: int
    duplicates_removed: int
    agent_contributions: dict[str, int]


def consolidate_evidence(
    results: list[AgentExecutionResult],
    max_contexts: int = 6,
) -> ConsolidatedEvidence:

    if max_contexts < 1:
        raise ValueError(
            "max_contexts must be positive."
        )

    unique_contexts = {}
    agent_contributions = {}
    retrieved_count = 0

    for result in results:

        agent_contributions[result.agent_id] = len(
            result.contexts
        )

        for context in result.contexts:

            retrieved_count += 1

            key = (
                context["document_id"],
                context["chunk_id"],
            )

            if key not in unique_contexts:

                unique_contexts[key] = {
                    **context,
                    "contributing_agents": [
                        result.agent_id
                    ],
                }

            else:

                existing = unique_contexts[key]

                agents = list(
                    existing["contributing_agents"]
                )

                if result.agent_id not in agents:
                    agents.append(result.agent_id)

                if context["score"] > existing["score"]:
                    unique_contexts[key] = {
                        **context,
                        "contributing_agents": agents,
                    }
                else:
                    existing["contributing_agents"] = agents

    # Round-robin selection preserves evidence
    # coverage across participating agents.
    selected = []
    seen = set()

    max_rank = max(
        (len(result.contexts) for result in results),
        default=0,
    )

    for rank in range(max_rank):

        for result in results:

            if rank >= len(result.contexts):
                continue

            context = result.contexts[rank]

            key = (
                context["document_id"],
                context["chunk_id"],
            )

            if key in seen:
                continue

            selected.append(unique_contexts[key])
            seen.add(key)

            if len(selected) >= max_contexts:
                break

        if len(selected) >= max_contexts:
            break

    return ConsolidatedEvidence(
        contexts=selected,
        retrieved_count=retrieved_count,
        unique_count=len(unique_contexts),
        duplicates_removed=(
            retrieved_count - len(unique_contexts)
        ),
        agent_contributions=agent_contributions,
    )
