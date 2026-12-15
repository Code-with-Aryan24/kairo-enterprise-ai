
from dataclasses import dataclass

from app.agents import (
    AgentRegistry,
    AgentRequest,
    AgentPlan,
    create_default_registry,
)

from app.services.routing_service import (
    RoutingDecision,
)

from app.services.hybrid_routing_service import (
    HybridRoutingDecision,
    route_hybrid,
)


@dataclass(frozen=True)
class OrchestrationPlan:
    routing: RoutingDecision | HybridRoutingDecision
    agent_plans: tuple[AgentPlan, ...]


class Orchestrator:

    def __init__(
        self,
        registry: AgentRegistry | None = None,
    ):
        self.registry = (
            registry
            if registry is not None
            else create_default_registry()
        )

    def plan(
        self,
        request: AgentRequest,
    ) -> OrchestrationPlan:

        if not request.query.strip():
            raise ValueError("Query cannot be empty.")

        if not 1 <= request.top_k <= 10:
            raise ValueError(
                "top_k must be between 1 and 10."
            )

        # Explicit document selection overrides
        # both keyword and ML routing.
        if request.document_id is not None:
            routing = RoutingDecision(
                agent_ids=("general",),
                scores={},
                reason="Explicit document scope selected.",
                strategy="document_scope",
            )

        else:
            routing = route_hybrid(request.query)

        plans = tuple(
            self.registry.get(agent_id).plan(request)
            for agent_id in routing.agent_ids
        )

        return OrchestrationPlan(
            routing=routing,
            agent_plans=plans,
        )


def execute_multi_agent(
    query: str,
    top_k: int = 3,
    document_id: str | None = None,
):
    from app.services.agent_execution_service import (
        execute_agent,
    )

    from app.services.evidence_service import (
        consolidate_evidence,
    )

    from app.services.generation_service import (
        generate_from_contexts,
    )

    from app.services.telemetry_service import (
        increment_counter,
        measure_stage,
    )

    # Stage 1: Intelligent agent selection
    with measure_stage("orchestration"):

        request = AgentRequest(
            query=query,
            top_k=top_k,
            document_id=document_id,
        )

        plan = Orchestrator().plan(request)

    increment_counter(
        "selected_agents",
        len(plan.agent_plans),
    )

    # Stage 2: Execute selected agents
    results = [
        execute_agent(agent_plan)
        for agent_plan in plan.agent_plans
    ]

    # Stage 3: Consolidate retrieved evidence
    with measure_stage("evidence_consolidation"):

        evidence = consolidate_evidence(
            results,
            max_contexts=top_k,
        )

    # Stage 4: Record execution telemetry
    increment_counter(
        "executed_agents",
        len(results),
    )

    increment_counter(
        "agent_fallbacks",
        sum(result.fallback_used for result in results),
    )

    increment_counter(
        "duplicate_chunks_removed",
        evidence.duplicates_removed,
    )

    increment_counter(
        "consolidated_chunks",
        len(evidence.contexts),
    )

    # Stage 5: Generate grounded answer
    response = generate_from_contexts(
        query,
        evidence.contexts,
    )

    # Stage 6: Build execution metadata
    orchestration = {
        "strategy": plan.routing.strategy,
        "reason": plan.routing.reason,
        "routing_scores": plan.routing.scores,

        "selected_agents": list(
            plan.routing.agent_ids
        ),

        "agents": [
            {
                "agent_id": result.agent_id,

                "retrieved_chunks": len(
                    result.contexts
                ),

                "eligible_document_count": (
                    len(result.document_ids)
                    if result.document_ids is not None
                    else None
                ),

                "fallback_used": result.fallback_used,

                "fallback_reason": result.fallback_reason,
            }
            for result in results
        ],

        "evidence": {
            "retrieved_count": evidence.retrieved_count,

            "unique_count": evidence.unique_count,

            "duplicates_removed": evidence.duplicates_removed,

            "final_context_count": len(
                evidence.contexts
            ),
        },

        "context_budget": top_k,
    }

    # Stage 7: Add hybrid routing transparency
    # Only applicable to hybrid routing decisions.
    # Explicit document-scoped requests retain
    # their original metadata structure.

    if isinstance(
        plan.routing,
        HybridRoutingDecision,
    ):

        orchestration.update({
            "ml_probabilities": (
                plan.routing.ml_probabilities
            ),

            "ml_threshold": (
                plan.routing.ml_threshold
            ),

            "keyword_agents": list(
                plan.routing.keyword_agents
            ),

            "ml_agents": list(
                plan.routing.ml_agents
            ),

            "decision_source": (
                plan.routing.decision_source
            ),

            "routing_fallback_used": (
                plan.routing.fallback_used
            ),
        })

    response["orchestration"] = orchestration

    return response
