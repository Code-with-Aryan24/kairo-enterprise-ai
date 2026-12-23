import re

from dataclasses import dataclass
from typing import Literal


MAX_TOOL_CALLS = 4

IDENTIFIER_PATTERN = re.compile(
    r"\b(?:EMP|EXP|INC|PO)-[0-9]{4}\b", re.IGNORECASE,
)
YEAR_PATTERN = re.compile(r"\b(?:20[0-9]{2}|2100)\b")
POLICY_PATTERN = re.compile(
    r"\b(?:policy|policies|rules|guidelines|"
    r"procedure|procedures|eligibility|"
    r"normally|usually|how long|processing time|approval process|"
    r"entitlement|deadline)\b", re.IGNORECASE,
)
LEAVE_PATTERN = re.compile(
    r"\b(?:leave|leaves|vacation|days off|time off)\b", re.IGNORECASE,
)
EXPENSE_PATTERN = re.compile(
    r"\b(?:expense|expenses|claims|reimbursement|spending|expenditure)\b",
    re.IGNORECASE,
)
PROFILE_PATTERN = re.compile(
    r"\b(?:profile|details|designation|department|name|who is|"
    r"employment status)\b", re.IGNORECASE,
)
DEPARTMENT_PATTERN = re.compile(
    r"\b(?:department overview|department statistics|department summary|"
    r"department headcount|employees per department|employees in each department)\b",
    re.IGNORECASE,
)
WRITE_INTENT_PATTERN = re.compile(
    r"^\s*(?:please\s+)?"
    r"(?:approve|reject|delete|update|modify|cancel|create|submit|"
    r"revoke|change|close|resolve|pay|process)\b", re.IGNORECASE,
)

SAP_TARGET_PATTERN = re.compile(
    r"\bSAP\s+(?:business\s+)?partners?\b", re.IGNORECASE,
)
SAP_LOOKUP_PATTERN = re.compile(
    r"\bSAP\s+(?:business\s+)?partner\s+(?:ID\s*[:#]?\s*)?"
    r"([A-Za-z0-9]+)\b", re.IGNORECASE,
)
SAP_LIST_PATTERN = re.compile(
    r"^\s*(?:please\s+)?(?:list|show|retrieve|get|display)\s+"
    r"(?:the\s+)?(?:(\w+)\s+)?SAP\s+(?:business\s+)?partners\b",
    re.IGNORECASE,
)
SAP_NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19, "twenty": 20,
}


@dataclass(frozen=True)
class PlannedToolCall:
    agent_id: str
    tool_name: str
    parameters: dict


@dataclass(frozen=True)
class BusinessToolPlan:
    mode: Literal["knowledge", "business", "mixed", "clarification", "unsupported"]
    calls: tuple[PlannedToolCall, ...] = ()
    reason: str = ""
    message: str | None = None


def plan_business_tools(query: str, document_id: str | None = None) -> BusinessToolPlan:
    if not query.strip():
        raise ValueError("Query cannot be empty.")

    # Explicit document scope must never access business tools.
    if document_id is not None:
        return BusinessToolPlan(
            mode="knowledge",
            reason="Explicit document scope selected.",
        )

    identifiers = tuple(dict.fromkeys(
        match.group(0).upper() for match in IDENTIFIER_PATTERN.finditer(query)
    ))
    policy_intent = bool(POLICY_PATTERN.search(query))
    department_intent = bool(DEPARTMENT_PATTERN.search(query))

    if WRITE_INTENT_PATTERN.search(query) and (
        identifiers or department_intent or SAP_TARGET_PATTERN.search(query)
    ):
        return BusinessToolPlan(
            mode="unsupported",
            reason="Business modification requested.",
            message=(
                "KAIRO currently supports read-only enterprise business "
                "operations. It cannot modify business records."
            ),
        )

    calls = []

    def add_call(agent_id, tool_name, parameters):
        call = PlannedToolCall(agent_id, tool_name, parameters)
        if call not in calls:
            calls.append(call)

    # SAP business partner listing.
    sap_list_match = SAP_LIST_PATTERN.search(query)
    if sap_list_match:
        requested_limit = sap_list_match.group(1)
        if requested_limit is None:
            limit = 5
        elif re.fullmatch(r"[0-9]{1,2}", requested_limit):
            limit = int(requested_limit)
        else:
            limit = SAP_NUMBER_WORDS.get(requested_limit.lower())
        if limit is None or not 1 <= limit <= 20:
            return BusinessToolPlan(
                mode="clarification",
                reason="Invalid SAP listing limit.",
                message="Please request between 1 and 20 SAP business partners using digits.",
            )
        add_call("sap", "list_sap_business_partners", {"limit": limit})

    # SAP individual lookups: distinguish explicit IDs from ordinary words.
    for match in SAP_LOOKUP_PATTERN.finditer(query):
        partner_id = match.group(1).upper()
        if not any(character.isdigit() for character in partner_id):
            continue
        if len(partner_id) > 10:
            return BusinessToolPlan(
                mode="clarification",
                reason="Invalid SAP business partner ID.",
                message="Please provide a valid SAP business partner identifier.",
            )
        add_call("sap", "get_sap_business_partner", {"partner_id": partner_id})

    # Existing local enterprise tools.
    for identifier in identifiers:
        prefix = identifier.split("-")[0]
        if prefix == "EXP":
            add_call("finance", "get_expense_claim", {"claim_id": identifier})
        elif prefix == "INC":
            add_call("it", "get_support_ticket", {"ticket_id": identifier})
        elif prefix == "PO":
            add_call("sap", "get_purchase_order", {"order_id": identifier})
        elif prefix == "EMP":
            leave_intent = bool(LEAVE_PATTERN.search(query))
            expense_intent = bool(EXPENSE_PATTERN.search(query))
            profile_intent = bool(PROFILE_PATTERN.search(query))
            if leave_intent:
                years = tuple(dict.fromkeys(
                    int(match.group(0)) for match in YEAR_PATTERN.finditer(query)
                ))
                if len(years) > 1:
                    return BusinessToolPlan(
                        mode="clarification",
                        reason="Multiple leave years detected.",
                        message="Please specify one leave year for this request.",
                    )
                parameters = {"employee_id": identifier}
                if years:
                    parameters["year"] = years[0]
                add_call("hr", "get_leave_balance", parameters)
            if expense_intent:
                add_call("finance", "get_employee_expense_summary", {"employee_id": identifier})
            if profile_intent or not (leave_intent or expense_intent):
                add_call("hr", "get_employee_profile", {"employee_id": identifier})

    if department_intent:
        add_call("general", "get_department_overview", {})

    if len(calls) > MAX_TOOL_CALLS:
        return BusinessToolPlan(
            mode="clarification",
            reason="Business tool call limit exceeded.",
            message="Please narrow your request to no more than four business operations at a time.",
        )

    if not calls:
        return BusinessToolPlan(
            mode="knowledge",
            reason="No supported business lookup detected.",
        )

    return BusinessToolPlan(
        mode="mixed" if policy_intent else "business",
        calls=tuple(calls),
        reason="Business identifiers or reporting intent matched registered operations.",
    )
