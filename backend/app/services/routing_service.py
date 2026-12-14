
import re
from dataclasses import dataclass


DOMAIN_KEYWORDS = {
    "hr": {
        "annual leave": 3,
        "sick leave": 3,
        "paid leave": 3,
        "leave": 2,
        "onboarding": 2,
        "employee benefits": 3,
        "attendance": 2,
        "recruitment": 2,
        "salary": 2,
        "employee": 1,
    },
    "finance": {
        "reimbursement": 3,
        "expense": 2,
        "budget": 3,
        "invoice": 3,
        "payment": 2,
        "financial": 2,
        "accounting": 2,
        "tax": 2,
        "cost": 1,
    },
    "it": {
        "cybersecurity": 3,
        "cloud provider": 3,
        "technical support": 3,
        "data retention": 3,
        "password": 2,
        "network": 2,
        "infrastructure": 2,
        "security": 2,
        "azure": 2,
        "software": 1,
    },
    "sap": {
        "sap": 4,
        "btp": 3,
        "s/4hana": 4,
        "abap": 3,
        "sap hana": 3,
        "erp": 2,
        "successfactors": 3,
        "sap ai core": 3,
    },
}


MIN_DOMAIN_SCORE = 2
MAX_SELECTED_AGENTS = 2


@dataclass(frozen=True)
class RoutingDecision:
    agent_ids: tuple[str, ...]
    scores: dict[str, int]
    reason: str
    strategy: str = "weighted_keyword"


def score_domains(query: str) -> dict[str, int]:
    normalized = " ".join(query.casefold().split())

    scores = {}

    for domain, keywords in DOMAIN_KEYWORDS.items():
        score = 0

        # Prefer longer phrases and avoid counting
        # overlapping keyword matches twice.
        occupied = set()

        for keyword, weight in sorted(
            keywords.items(),
            key=lambda item: len(item[0]),
            reverse=True,
        ):
            pattern = (
                r"(?<!\w)"
                + re.escape(keyword)
                + r"(?!\w)"
            )

            for match in re.finditer(pattern, normalized):
                positions = set(
                    range(match.start(), match.end())
                )

                if positions & occupied:
                    continue

                score += weight
                occupied.update(positions)

                # Count each keyword only once.
                break

        scores[domain] = score

    return scores


def route_query(query: str) -> RoutingDecision:
    scores = score_domains(query)

    ranked = sorted(
        scores.items(),
        key=lambda item: item[1],
        reverse=True,
    )

    selected = tuple(
        domain
        for domain, score in ranked
        if score >= MIN_DOMAIN_SCORE
    )

    if not selected:
        return RoutingDecision(
            agent_ids=("general",),
            scores=scores,
            reason="No sufficiently strong domain match.",
        )

    if len(selected) > MAX_SELECTED_AGENTS:
        return RoutingDecision(
            agent_ids=("general",),
            scores=scores,
            reason="Query spans too many domains.",
        )

    if len(selected) == 1:
        reason = "Single domain matched."
    else:
        reason = "Multiple domains matched."

    return RoutingDecision(
        agent_ids=selected,
        scores=scores,
        reason=reason,
    )
