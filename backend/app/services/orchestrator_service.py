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


def execute_knowledge_pipeline(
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

def execute_multi_agent(
    query: str,
    top_k: int = 3,
    document_id: str | None = None,
):
    from app.services.tool_planning_service import (
        plan_business_tools,
    )

    from app.services.tool_execution_service import (
        execute_tool,
    )
    from app.tools.registry import get_tool

    from app.services.business_response_service import (
        build_business_response,
        combine_enterprise_responses,
    )

    from app.services.telemetry_service import (
        increment_counter,
        measure_stage,
        set_outcome,
        record_business_tool_execution,
    )

    # Validate request before selecting execution path.

    if not query.strip():
        raise ValueError("Query cannot be empty.")

    if not 1 <= top_k <= 10:
        raise ValueError(
            "top_k must be between 1 and 10."
        )

    # Stage 1: Identify business intent.

    with measure_stage("tool_planning"):

        business_plan = plan_business_tools(
            query,
            document_id=document_id,
        )

    # Stage 2: Preserve existing knowledge-only pipeline.

    if business_plan.mode == "knowledge":

        return execute_knowledge_pipeline(
            query,
            top_k=top_k,
            document_id=document_id,
        )

    # Stage 3: Handle unsupported or ambiguous requests.

    if business_plan.mode in (
        "clarification",
        "unsupported",
    ):

        increment_counter(
            "business_requests_rejected"
        )

        set_outcome("request_rejected")

        return {
            "answer": business_plan.message,
            "sources": [],
            "orchestration": {
                "strategy": "business_tool_planning",
                "reason": business_plan.reason,
                "routing_scores": {},
                "selected_agents": [],
                "agents": [],
                "evidence": {
                    "retrieved_count": 0,
                    "unique_count": 0,
                    "duplicates_removed": 0,
                    "final_context_count": 0,
                },
                "context_budget": top_k,
                "enterprise_mode": business_plan.mode,
                "business_agents": [],
                "tool_results": [],
                "business_sources": [],
                "successful_tools": 0,
                "failed_tools": 0,
            },
        }

    # Stage 4: Execute controlled business operations.

    increment_counter("business_requests")

    if business_plan.mode == "mixed":
        increment_counter("mixed_requests")

    increment_counter(
        "planned_tool_calls",
        len(business_plan.calls),
    )

    with measure_stage("tool_execution"):

        tool_results = [
            execute_tool(
                call.agent_id,
                call.tool_name,
                call.parameters,
            )
            for call in business_plan.calls
        ]

    # Classify each executed tool by the immutable registry, not agent ID.
    for result in tool_results:
        definition = get_tool(result["tool_name"])
        source_system = definition.source_system if definition is not None else None
        result["source_system"] = source_system
        record_business_tool_execution(
            source_system, result["status"], result.get("execution_time_ms")
        )

    business_agents = list(dict.fromkeys(
        call.agent_id
        for call in business_plan.calls
    ))

    increment_counter(
        "executed_tool_calls",
        len(tool_results),
    )

    # Stage 5: Assemble deterministic business response.

    with measure_stage("business_response"):

        business_response = build_business_response(
            tool_results
        )

    successful_tools = business_response[
        "successful_tools"
    ]

    failed_tools = business_response[
        "failed_tools"
    ]

    increment_counter(
        "successful_tool_calls",
        successful_tools,
    )

    increment_counter(
        "failed_tool_calls",
        failed_tools,
    )

    # Stage 6: Retrieve document knowledge when needed.

    document_response = None

    if business_plan.mode == "mixed":

        document_response = execute_knowledge_pipeline(
            query,
            top_k=top_k,
            document_id=None,
        )

        orchestration = dict(
            document_response["orchestration"]
        )

        document_agents = orchestration.get(
            "selected_agents", []
        )

        orchestration["document_agents"] = list(
            document_agents
        )

        orchestration["selected_agents"] = list(
            dict.fromkeys(
                business_agents + document_agents
            )
        )

    else:

        # Pure business queries do not execute
        # document retrieval or LLM generation.

        orchestration = {
            "strategy": "business_tool_planning",
            "reason": business_plan.reason,
            "routing_scores": {},
            "selected_agents": business_agents,
            "document_agents": [],
            "agents": [],
            "evidence": {
                "retrieved_count": 0,
                "unique_count": 0,
                "duplicates_removed": 0,
                "final_context_count": 0,
            },
            "context_budget": top_k,
        }

        increment_counter(
            "selected_agents",
            len(business_agents),
        )

        increment_counter(
            "executed_agents",
            len(business_agents),
        )

    # Stage 7: Combine independent evidence types.

    response = combine_enterprise_responses(
        business_response,
        document_response,
    )

    # Stage 8: Record enterprise execution metadata.

    orchestration.update({
        "enterprise_mode": business_plan.mode,

        "business_planning_reason": (
            business_plan.reason
        ),

        "business_agents": business_agents,

        "tool_results": [
            {
                "agent_id": result["agent_id"],
                "tool_name": result["tool_name"],
                **({"source_system": "sap_sandbox"} if result.get("source_system") == "sap_sandbox" else {}),
                "parameters": result["parameters"],
                "status": result["status"],
                "error": result["error"],
                "execution_time_ms": (
                    result["execution_time_ms"]
                ),
            }
            for result in tool_results
        ],

        "business_sources": (
            response.pop("business_sources")
        ),

        "successful_tools": successful_tools,

        "failed_tools": failed_tools,
    })

    # Stage 9: Record overall execution outcome.

    has_document_evidence = bool(
        response["sources"]
    )

    if business_plan.mode == "business":

        if successful_tools and not failed_tools:
            set_outcome("grounded_answer")

        elif successful_tools:
            set_outcome("partial_enterprise_answer")

        elif any(
            result["status"] in (
                "unavailable",
                "execution_error",
            )
            for result in tool_results
        ):
            set_outcome("business_unavailable")

        else:
            set_outcome("insufficient_evidence")

    elif successful_tools:

        if has_document_evidence and not failed_tools:
            set_outcome("grounded_answer")
        else:
            set_outcome("partial_enterprise_answer")

    elif has_document_evidence:

        set_outcome("partial_enterprise_answer")

    # When neither evidence type succeeds,
    # preserve the existing document pipeline outcome.

    response["orchestration"] = orchestration

    return response
