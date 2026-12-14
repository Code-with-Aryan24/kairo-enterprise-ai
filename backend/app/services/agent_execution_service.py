
from dataclasses import dataclass

from app.agents import AgentPlan
from app.api.documents import load_registry, describe
from app.services.retrieval_service import retrieve


@dataclass
class AgentExecutionResult:
    agent_id: str
    contexts: list[dict]
    document_ids: tuple[str, ...] | None
    fallback_used: bool = False
    fallback_reason: str | None = None


def resolve_domain_documents(
    domains: tuple[str, ...],
) -> tuple[str, ...] | None:
    """Resolve indexed documents matching agent domains."""

    if not domains:
        return None

    requested_domains = set(domains)
    matching_ids = []

    for document in load_registry():

        metadata = describe(document)

        if not metadata.get("indexed"):
            continue

        document_domains = set(
            metadata.get("domains") or []
        )

        if requested_domains.intersection(document_domains):
            matching_ids.append(metadata["document_id"])

    return tuple(dict.fromkeys(matching_ids))


def execute_agent(
    plan: AgentPlan,
) -> AgentExecutionResult:
    """Execute an agent's retrieval plan."""

    # Explicit document scope always takes precedence.
    if plan.document_id is not None:

        contexts = retrieve(
            plan.query,
            top_k=plan.top_k,
            document_id=plan.document_id,
        )

        return AgentExecutionResult(
            agent_id=plan.agent_id,
            contexts=contexts,
            document_ids=(plan.document_id,),
        )

    document_ids = resolve_domain_documents(
        plan.domains
    )

    # General agent: unrestricted retrieval.
    if document_ids is None:

        contexts = retrieve(
            plan.query,
            top_k=plan.top_k,
        )

        return AgentExecutionResult(
            agent_id=plan.agent_id,
            contexts=contexts,
            document_ids=None,
        )

    # Specialized knowledge is not available.
    if not document_ids:

        return AgentExecutionResult(
            agent_id=plan.agent_id,
            contexts=retrieve(
                plan.query,
                top_k=plan.top_k,
            ),
            document_ids=None,
            fallback_used=True,
            fallback_reason="No indexed domain documents.",
        )

    # Department-specific retrieval.
    contexts = retrieve(
        plan.query,
        top_k=plan.top_k,
        document_ids=document_ids,
    )

    if contexts:

        return AgentExecutionResult(
            agent_id=plan.agent_id,
            contexts=contexts,
            document_ids=document_ids,
        )

    # Recover when domain documents yield no evidence.
    return AgentExecutionResult(
        agent_id=plan.agent_id,
        contexts=retrieve(
            plan.query,
            top_k=plan.top_k,
        ),
        document_ids=None,
        fallback_used=True,
        fallback_reason="No relevant domain evidence.",
    )
