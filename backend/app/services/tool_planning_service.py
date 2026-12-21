
import re

from dataclasses import dataclass
from typing import Literal


MAX_TOOL_CALLS = 4


IDENTIFIER_PATTERN = re.compile(
    r"\b(?:EMP|EXP|INC|PO)-[0-9]{4}\b",
    re.IGNORECASE,
)

YEAR_PATTERN = re.compile(
    r"\b(?:20[0-9]{2}|2100)\b"
)

POLICY_PATTERN = re.compile(
    r"\b(?:policy|policies|rules|guidelines|"
    r"procedure|procedures|eligibility|"
    r"normally|usually|how long|"
    r"processing time|approval process|"
    r"entitlement|deadline)\b",
    re.IGNORECASE,
)

LEAVE_PATTERN = re.compile(
    r"\b(?:leave|leaves|vacation|"
    r"days off|time off)\b",
    re.IGNORECASE,
)

EXPENSE_PATTERN = re.compile(
    r"\b(?:expense|expenses|claims|"
    r"reimbursement|spending|expenditure)\b",
    re.IGNORECASE,
)

PROFILE_PATTERN = re.compile(
    r"\b(?:profile|details|designation|"
    r"department|name|who is|"
    r"employment status)\b",
    re.IGNORECASE,
)

DEPARTMENT_PATTERN = re.compile(
    r"\b(?:department overview|"
    r"department statistics|"
    r"department summary|"
    r"department headcount|"
    r"employees per department|"
    r"employees in each department)\b",
    re.IGNORECASE,
)

WRITE_INTENT_PATTERN = re.compile(
    r"^\s*(?:please\s+)?"
    r"(?:approve|reject|delete|update|"
    r"modify|cancel|create|submit|"
    r"revoke|change|close|resolve|"
    r"pay|process)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class PlannedToolCall:

    agent_id: str
    tool_name: str
    parameters: dict


@dataclass(frozen=True)
class BusinessToolPlan:

    mode: Literal[
        "knowledge",
        "business",
        "mixed",
        "clarification",
        "unsupported",
    ]

    calls: tuple[PlannedToolCall, ...] = ()

    reason: str = ""

    message: str | None = None


def plan_business_tools(
    query: str,
    document_id: str | None = None,
) -> BusinessToolPlan:

    if not query.strip():
        raise ValueError("Query cannot be empty.")

    # Explicit document scope must never
    # access the enterprise database.
    if document_id is not None:

        return BusinessToolPlan(
            mode="knowledge",
            reason="Explicit document scope selected.",
        )

    identifiers = tuple(dict.fromkeys(
        match.group(0).upper()
        for match in IDENTIFIER_PATTERN.finditer(query)
    ))

    policy_intent = bool(
        POLICY_PATTERN.search(query)
    )

    department_intent = bool(
        DEPARTMENT_PATTERN.search(query)
    )

    # Reject recognized write requests.
    # The execution registry remains read-only.
    if (
        WRITE_INTENT_PATTERN.search(query)
        and (identifiers or department_intent)
    ):

        return BusinessToolPlan(
            mode="unsupported",
            reason="Business modification requested.",
            message=(
                "KAIRO currently supports read-only "
                "enterprise business operations. "
                "It cannot modify business records."
            ),
        )

    calls = []

    def add_call(agent_id, tool_name, parameters):

        call = PlannedToolCall(
            agent_id=agent_id,
            tool_name=tool_name,
            parameters=parameters,
        )

        if call not in calls:
            calls.append(call)

    for identifier in identifiers:

        prefix = identifier.split("-")[0]

        if prefix == "EXP":

            add_call(
                "finance",
                "get_expense_claim",
                {"claim_id": identifier},
            )

        elif prefix == "INC":

            add_call(
                "it",
                "get_support_ticket",
                {"ticket_id": identifier},
            )

        elif prefix == "PO":

            add_call(
                "sap",
                "get_purchase_order",
                {"order_id": identifier},
            )

        elif prefix == "EMP":

            leave_intent = bool(
                LEAVE_PATTERN.search(query)
            )

            expense_intent = bool(
                EXPENSE_PATTERN.search(query)
            )

            profile_intent = bool(
                PROFILE_PATTERN.search(query)
            )

            if leave_intent:

                years = tuple(dict.fromkeys(
                    int(match.group(0))
                    for match in YEAR_PATTERN.finditer(query)
                ))

                if len(years) > 1:

                    return BusinessToolPlan(
                        mode="clarification",
                        reason="Multiple leave years detected.",
                        message=(
                            "Please specify one leave year "
                            "for this request."
                        ),
                    )

                parameters = {
                    "employee_id": identifier,
                }

                if years:
                    parameters["year"] = years[0]

                add_call(
                    "hr",
                    "get_leave_balance",
                    parameters,
                )

            if expense_intent:

                add_call(
                    "finance",
                    "get_employee_expense_summary",
                    {"employee_id": identifier},
                )

            if (
                profile_intent
                or not (leave_intent or expense_intent)
            ):

                add_call(
                    "hr",
                    "get_employee_profile",
                    {"employee_id": identifier},
                )

    if department_intent:

        add_call(
            "general",
            "get_department_overview",
            {},
        )

    # Bound the maximum number of business
    # operations per user request.
    if len(calls) > MAX_TOOL_CALLS:

        return BusinessToolPlan(
            mode="clarification",
            reason="Business tool call limit exceeded.",
            message=(
                "Please narrow your request to no more "
                "than four business operations at a time."
            ),
        )

    if not calls:

        return BusinessToolPlan(
            mode="knowledge",
            reason="No supported business lookup detected.",
        )

    return BusinessToolPlan(
        mode="mixed" if policy_intent else "business",
        calls=tuple(calls),
        reason=(
            "Business identifiers or reporting intent "
            "matched registered operations."
        ),
    )
