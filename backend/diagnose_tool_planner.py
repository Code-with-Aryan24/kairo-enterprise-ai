
from app.services.tool_planning_service import (
    plan_business_tools,
)


cases = [
    (
        "What is the annual leave policy?",
        None,
        "knowledge",
        [],
    ),
    (
        "Show employee profile EMP-1001",
        None,
        "business",
        ["get_employee_profile"],
    ),
    (
        "How many leaves does EMP-1001 have remaining?",
        None,
        "business",
        ["get_leave_balance"],
    ),
    (
        "Show leave balance for EMP-1001 in 2026",
        None,
        "business",
        ["get_leave_balance"],
    ),
    (
        "What is the status of EXP-1003?",
        None,
        "business",
        ["get_expense_claim"],
    ),
    (
        "Show total expenses for EMP-1003",
        None,
        "business",
        ["get_employee_expense_summary"],
    ),
    (
        "Check INC-1003",
        None,
        "business",
        ["get_support_ticket"],
    ),
    (
        "What is the status of PO-1002?",
        None,
        "business",
        ["get_purchase_order"],
    ),
    (
        "Show department overview",
        None,
        "business",
        ["get_department_overview"],
    ),
    (
        "What is the status of EXP-1003 and "
        "how long does reimbursement normally take?",
        None,
        "mixed",
        ["get_expense_claim"],
    ),
    (
        "Show leave balance and expenses for EMP-1003",
        None,
        "business",
        [
            "get_leave_balance",
            "get_employee_expense_summary",
        ],
    ),
    (
        "Compare EXP-1001 and EXP-1003",
        None,
        "business",
        [
            "get_expense_claim",
            "get_expense_claim",
        ],
    ),
    (
        "Show EXP-1003",
        "selected-document",
        "knowledge",
        [],
    ),
    (
        "Approve EXP-1003",
        None,
        "unsupported",
        [],
    ),
    (
        "Show EXP-1001 EXP-1002 EXP-1003 "
        "EXP-1004 EXP-1005",
        None,
        "clarification",
        [],
    ),
    (
        "Show exp-1003 and EXP-1003",
        None,
        "business",
        ["get_expense_claim"],
    ),
    (
        "Show leave balance for EMP-1001 "
        "in 2025 and 2026",
        None,
        "clarification",
        [],
    ),
]


print("=" * 65)
print("KAIRO - BUSINESS TOOL PLANNING DIAGNOSTIC")
print("=" * 65)

passed = 0

for query, document_id, expected_mode, expected_tools in cases:

    plan = plan_business_tools(
        query,
        document_id=document_id,
    )

    actual_tools = [
        call.tool_name
        for call in plan.calls
    ]

    success = (
        plan.mode == expected_mode
        and actual_tools == expected_tools
    )

    passed += int(success)

    print(f"\n{'PASS' if success else 'FAIL'} | {query}")
    print(f"Mode: {plan.mode}")

    for call in plan.calls:

        print(
            f"  {call.agent_id} -> "
            f"{call.tool_name} -> "
            f"{call.parameters}"
        )

    if not success:
        print(f"Expected mode: {expected_mode}")
        print(f"Expected tools: {expected_tools}")

print("\n" + "=" * 65)
print(f"Passed: {passed}/{len(cases)}")

raise SystemExit(
    0 if passed == len(cases) else 1
)
