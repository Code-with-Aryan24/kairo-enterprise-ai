
import logging
from dataclasses import dataclass, field

from app.services.routing_service import (
    route_query,
    MAX_SELECTED_AGENTS,
    MIN_DOMAIN_SCORE,
)

from app.services.ml_routing_service import (
    predict_domains,
)


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class HybridRoutingDecision:
    agent_ids: tuple[str, ...]
    scores: dict[str, int]
    reason: str
    strategy: str = "hybrid"

    ml_probabilities: dict[str, float] = field(
        default_factory=dict
    )

    ml_threshold: float | None = None

    keyword_agents: tuple[str, ...] = ()
    ml_agents: tuple[str, ...] = ()

    decision_source: str = ""
    fallback_used: bool = False


def specialized_agents(agent_ids):
    return tuple(
        agent_id
        for agent_id in agent_ids
        if agent_id != "general"
    )


def route_hybrid(query: str) -> HybridRoutingDecision:

    if not query.strip():
        raise ValueError("Query cannot be empty.")

    keyword = route_query(query)

    try:
        ml = predict_domains(query)

    except Exception as exc:
        logger.warning(
            "ML routing unavailable: %s",
            type(exc).__name__,
        )

        return HybridRoutingDecision(
            agent_ids=keyword.agent_ids,
            scores=keyword.scores,
            reason=(
                "ML routing unavailable. "
                "Deterministic fallback applied."
            ),
            keyword_agents=keyword.agent_ids,
            decision_source="keyword_fallback",
            fallback_used=True,
        )

    keyword_domains = specialized_agents(
        keyword.agent_ids
    )

    ml_domains = specialized_agents(
        ml.agent_ids
    )

    # Prevent either router from bypassing
    # the maximum specialized agent limit.
    keyword_limit_exceeded = sum(
        score >= MIN_DOMAIN_SCORE
        for score in keyword.scores.values()
    ) > MAX_SELECTED_AGENTS

    ml_limit_exceeded = sum(
        score >= ml.threshold
        for score in ml.probabilities.values()
    ) > MAX_SELECTED_AGENTS

    if keyword_limit_exceeded or ml_limit_exceeded:

        selected = ("general",)
        source = "domain_limit"
        reason = (
            "Routing evidence exceeds the "
            "specialized agent limit."
        )

    elif set(keyword_domains) == set(ml_domains):

        selected = keyword.agent_ids
        source = "agreement"
        reason = "Keyword and ML routing agree."

    elif not keyword_domains:

        selected = ml.agent_ids
        source = "ml"
        reason = (
            "Semantic intent identified beyond "
            "deterministic keyword matches."
        )

    elif not ml_domains:

        selected = keyword.agent_ids
        source = "keyword"
        reason = (
            "Explicit keyword evidence preserved "
            "despite no ML specialization."
        )

    else:

        combined = tuple(dict.fromkeys(
            keyword_domains + ml_domains
        ))

        if len(combined) > MAX_SELECTED_AGENTS:

            selected = ("general",)
            source = "domain_limit"
            reason = (
                "Combined routing exceeds the "
                "specialized agent limit."
            )

        else:

            selected = combined
            source = "combined"
            reason = (
                "Keyword and semantic domain "
                "evidence combined."
            )

    return HybridRoutingDecision(
        agent_ids=selected,
        scores=keyword.scores,
        reason=reason,
        ml_probabilities=ml.probabilities,
        ml_threshold=ml.threshold,
        keyword_agents=keyword.agent_ids,
        ml_agents=ml.agent_ids,
        decision_source=source,
    )
