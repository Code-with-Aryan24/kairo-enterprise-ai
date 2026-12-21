
import json

from app.tools.registry import list_tools
from app.services.tool_execution_service import execute_tool


cases = [
    (
        "Employee profile",
        "hr",
        "get_employee_profile",
        {"employee_id": "EMP-1001"},
        "success",
    ),
    (
        "Leave balance",
        "hr",
        "get_leave_balance",
        {"employee_id": "EMP-1001"},
        "success",
    ),
    (
        "Expense claim",
        "finance",
        "get_expense_claim",
        {"claim_id": "EXP-1003"},
        "success",
    ),
    (
        "Expense summary",
        "finance",
        "get_employee_expense_summary",
        {"employee_id": "EMP-1003"},
        "success",
    ),
    (
        "Support ticket",
        "it",
        "get_support_ticket",
        {"ticket_id": "INC-1003"},
        "success",
    ),
    (
        "Purchase order",
        "sap",
        "get_purchase_order",
        {"order_id": "PO-1002"},
        "success",
    ),
    (
        "Department overview",
        "general",
        "get_department_overview",
        {},
        "success",
    ),
    (
        "Unauthorized tool",
        "hr",
        "get_expense_claim",
        {"claim_id": "EXP-1003"},
        "forbidden",
    ),
    (
        "Invalid parameter",
        "finance",
        "get_expense_claim",
        {"claim_id": "1003"},
        "invalid_parameters",
    ),
    (
        "Unknown record",
        "finance",
        "get_expense_claim",
        {"claim_id": "EXP-9999"},
        "not_found",
    ),
    (
        "Unknown tool",
        "finance",
        "approve_expense",
        {"claim_id": "EXP-1003"},
        "unknown_tool",
    ),
    (
        "SQL injection attempt",
        "hr",
        "get_employee_profile",
        {"employee_id": "EMP-1001' OR 1=1 --"},
        "invalid_parameters",
    ),
    (
        "Unexpected parameter",
        "finance",
        "get_expense_claim",
        {
            "claim_id": "EXP-1003",
            "status": "APPROVED",
        },
        "invalid_parameters",
    ),
    (
        "Normalized identifier",
        "finance",
        "get_expense_claim",
        {"claim_id": " exp-1003 "},
        "success",
    ),
]


print("=" * 65)
print("KAIRO - CONTROLLED TOOL EXECUTION DIAGNOSTIC")
print("=" * 65)

print(f"Registered tools: {len(list_tools())}")

for agent in ("hr", "finance", "it", "sap", "general"):
    print(
        f"{agent.upper()}:",
        [tool["name"] for tool in list_tools(agent)],
    )

print("-" * 65)

passed = 0

for name, agent, tool, parameters, expected in cases:

    result = execute_tool(agent, tool, parameters)

    actual = result["status"]
    success = actual == expected
    passed += int(success)

    print(
        f"{'PASS' if success else 'FAIL'} | "
        f"{name} | {actual} | "
        f"{result['execution_time_ms']} ms"
    )

    if not success:
        print(f"Expected: {expected}")
        print(json.dumps(result, indent=2))

print("-" * 65)
print(f"Passed: {passed}/{len(cases)}")

print("\nSAMPLE STRUCTURED BUSINESS EVIDENCE:")

sample = execute_tool(
    "finance",
    "get_expense_claim",
    {"claim_id": "EXP-1003"},
)

print(json.dumps(sample, indent=2))

raise SystemExit(0 if passed == len(cases) else 1)
