
from app.services.tool_planning_service import (
    plan_business_tools,
)

from app.services.tool_execution_service import (
    execute_tool,
)

from app.services.business_response_service import (
    build_business_response,
    combine_enterprise_responses,
)


cases = [
    (
        "Show employee profile EMP-1001",
        ["Aditi Sharma", "Human Resources"],
        1,
    ),
    (
        "Show leave balance for EMP-1001",
        ["16 days remaining", "9 days remaining"],
        1,
    ),
    (
        "What is the status of EXP-1003?",
        ["₹4,500.00", "pending approval"],
        1,
    ),
    (
        "Show total expenses for EMP-1003",
        ["Total claims: 1", "₹4,500.00"],
        1,
    ),
    (
        "Check INC-1003",
        ["critical", "in progress"],
        1,
    ),
    (
        "What is the status of PO-1002?",
        ["₹350,000.00", "ordered"],
        1,
    ),
    (
        "Show department overview",
        ["Total departments: 4", "Total employees: 6"],
        1,
    ),
    (
        "Show leave balance and expenses for EMP-1003",
        ["18 days remaining", "₹4,500.00"],
        2,
    ),
    (
        "Check EXP-9999",
        ["No matching business records"],
        0,
    ),
    (
        "Compare EXP-1003 and EXP-9999",
        ["₹4,500.00", "No matching business records"],
        1,
    ),
]


print("=" * 65)
print("KAIRO - BUSINESS RESPONSE DIAGNOSTIC")
print("=" * 65)

passed = 0

for query, expected_text, expected_sources in cases:

    plan = plan_business_tools(query)

    results = [
        execute_tool(
            call.agent_id,
            call.tool_name,
            call.parameters,
        )
        for call in plan.calls
    ]

    response = build_business_response(results)

    success = (
        all(
            text.lower() in response["answer"].lower()
            for text in expected_text
        )
        and len(response["business_sources"])
        == expected_sources
    )

    passed += int(success)

    print(
        f"\n{'PASS' if success else 'FAIL'} | {query}"
    )

    print(response["answer"])

    print(
        "Business sources:",
        len(response["business_sources"]),
    )

    print("-" * 65)


# Mixed response assembly test.
# This is a simulated document response, not live RAG.


plan = plan_business_tools(
    "What is the status of EXP-1003 and "
    "how long does reimbursement normally take?"
)

results = [
    execute_tool(
        call.agent_id,
        call.tool_name,
        call.parameters,
    )
    for call in plan.calls
]

business_response = build_business_response(results)

document_response = {
    "answer": (
        "Reimbursement processing takes 15 working days."
    ),
    "sources": [
        {
            "document_id": "diagnostic-document",
            "chunk_id": 0,
            "page_numbers": [1],
            "supporting_text": [
                "Reimbursement processing takes "
                "15 working days."
            ],
            "score": 0.9,
        }
    ],
}

combined = combine_enterprise_responses(
    business_response,
    document_response,
)

success = (
    plan.mode == "mixed"
    and "₹4,500.00" in combined["answer"]
    and "15 working days" in combined["answer"]
    and len(combined["business_sources"]) == 1
    and combined["sources"] == document_response["sources"]
)

passed += int(success)

print(
    f"\n{'PASS' if success else 'FAIL'} "
    "| Mixed response assembly (simulated document)"
)

print(combined["answer"])

print("\n" + "=" * 65)
print(f"Passed: {passed}/{len(cases) + 1}")

raise SystemExit(
    0 if passed == len(cases) + 1 else 1
)
