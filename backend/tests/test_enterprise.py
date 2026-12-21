
import sqlite3

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.database import enterprise_db
from app.services import enterprise_service as service
from app.services import tool_execution_service as executor
from app.tools.registry import list_tools
from app.api.enterprise import router


# ISOLATED TEST DATABASE


@pytest.fixture(autouse=True)
def isolated_database(tmp_path, monkeypatch):

    test_db = tmp_path / "enterprise_test.db"

    monkeypatch.setattr(
        enterprise_db,
        "DB_PATH",
        test_db,
    )

    enterprise_db.initialize_database()

    return test_db


@pytest.fixture
def client():

    app = FastAPI()
    app.include_router(router)

    with TestClient(app) as test_client:
        yield test_client


# DATABASE TESTS


def test_database_record_counts():

    assert enterprise_db.get_database_summary() == {
        "departments": 4,
        "employees": 6,
        "leave_balances": 12,
        "expense_claims": 6,
        "support_tickets": 6,
        "purchase_orders": 5,
    }


def test_database_integrity():

    with enterprise_db.get_connection() as connection:

        integrity = connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        violations = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

    assert integrity == "ok"
    assert len(violations) == 0


def test_seed_idempotency():

    before = enterprise_db.get_database_summary()

    enterprise_db.initialize_database()

    after = enterprise_db.get_database_summary()

    assert before == after
    assert sum(after.values()) == 39


def test_seed_preserves_existing_records():

    with enterprise_db.get_connection() as connection:

        connection.execute(
            """
            UPDATE employees
            SET designation = ?
            WHERE employee_id = ?
            """,
            ("Updated Designation", "EMP-1001"),
        )

    enterprise_db.initialize_database()

    employee = service.get_employee_profile("EMP-1001")

    assert employee["designation"] == "Updated Designation"


def test_foreign_key_constraint():

    with pytest.raises(sqlite3.IntegrityError):

        with enterprise_db.get_connection() as connection:

            connection.execute(
                """
                UPDATE employees
                SET department_id = ?
                WHERE employee_id = ?
                """,
                ("DEP-INVALID", "EMP-1001"),
            )


def test_leave_balance_constraint():

    with pytest.raises(sqlite3.IntegrityError):

        with enterprise_db.get_connection() as connection:

            connection.execute(
                """
                UPDATE leave_balances
                SET used_days = 1000
                WHERE balance_id = 'LB-001'
                """
            )


def test_expense_amount_constraint():

    with pytest.raises(sqlite3.IntegrityError):

        with enterprise_db.get_connection() as connection:

            connection.execute(
                """
                UPDATE expense_claims
                SET amount_paise = -100
                WHERE claim_id = 'EXP-1003'
                """
            )


def test_transaction_rollback():

    original = service.get_employee_profile("EMP-1001")

    with pytest.raises(RuntimeError):

        with enterprise_db.get_connection() as connection:

            connection.execute(
                """
                UPDATE employees
                SET name = 'Temporary Name'
                WHERE employee_id = 'EMP-1001'
                """
            )

            raise RuntimeError("Simulated failure")

    current = service.get_employee_profile("EMP-1001")

    assert current == original


# BUSINESS SERVICE TESTS


def test_employee_profile():

    employee = service.get_employee_profile("EMP-1001")

    assert employee["name"] == "Aditi Sharma"
    assert employee["department"] == "Human Resources"
    assert employee["employment_status"] == "ACTIVE"


def test_employee_normalization():

    employee = service.get_employee_profile(" emp-1001 ")

    assert employee["employee_id"] == "EMP-1001"


def test_unknown_employee():

    assert service.get_employee_profile("EMP-9999") is None


def test_leave_balance():

    balances = service.get_leave_balance("EMP-1001", 2026)

    remaining = {
        row["leave_type"]: row["remaining_days"]
        for row in balances
    }

    assert remaining == {
        "ANNUAL": 16,
        "SICK": 9,
    }


def test_leave_balance_unknown_year():

    assert service.get_leave_balance("EMP-1001", 2025) == []


def test_expense_claim():

    claim = service.get_expense_claim("EXP-1003")

    assert claim["amount_paise"] == 450000
    assert claim["status"] == "PENDING_APPROVAL"
    assert claim["employee_name"] == "Neha Verma"


def test_expense_summary():

    summary = service.get_employee_expense_summary("EMP-1003")

    assert summary["total_claims"] == 1
    assert summary["total_amount_paise"] == 450000

    assert summary["status_breakdown"] == [
        {
            "status": "PENDING_APPROVAL",
            "claim_count": 1,
            "total_amount_paise": 450000,
        }
    ]


def test_support_ticket():

    ticket = service.get_support_ticket("INC-1003")

    assert ticket["priority"] == "CRITICAL"
    assert ticket["status"] == "IN_PROGRESS"


def test_purchase_order():

    order = service.get_purchase_order("PO-1002")

    assert order["amount_paise"] == 35000000
    assert order["status"] == "ORDERED"


def test_department_overview():

    departments = service.get_department_overview()

    assert len(departments) == 4

    assert sum(
        row["employee_count"]
        for row in departments
    ) == 6

    assert sum(
        row["active_employees"]
        for row in departments
    ) == 6


def test_department_without_employees():

    with enterprise_db.get_connection() as connection:

        connection.execute(
            """
            INSERT INTO departments (department_id, name)
            VALUES (?, ?)
            """,
            ("DEP-NEW", "New Department"),
        )

    departments = service.get_department_overview()

    new_department = next(
        row for row in departments
        if row["department_id"] == "DEP-NEW"
    )

    assert new_department["employee_count"] == 0
    assert new_department["active_employees"] == 0


def test_service_sql_injection():

    result = service.get_employee_profile(
        "EMP-1001' OR 1=1 --"
    )

    assert result is None

    assert enterprise_db.get_database_summary()["employees"] == 6


# REST API TESTS


@pytest.mark.parametrize(
    "path",
    [
        "/overview",
        "/employees/EMP-1001",
        "/employees/EMP-1001/leave",
        "/employees/EMP-1003/expenses",
        "/expenses/EXP-1003",
        "/tickets/INC-1003",
        "/purchase-orders/PO-1002",
    ],
)
def test_api_success(client, path):

    response = client.get("/api/enterprise" + path)

    assert response.status_code == 200


@pytest.mark.parametrize(
    "path",
    [
        "/employees/EMP-9999",
        "/employees/EMP-9999/leave",
        "/employees/EMP-9999/expenses",
        "/expenses/EXP-9999",
        "/tickets/INC-9999",
        "/purchase-orders/PO-9999",
    ],
)
def test_api_missing_records(client, path):

    response = client.get("/api/enterprise" + path)

    assert response.status_code == 404


def test_api_invalid_year(client):

    response = client.get(
        "/api/enterprise/employees/EMP-1001/leave",
        params={"year": 1900},
    )

    assert response.status_code == 422


def test_api_expense_response(client):

    response = client.get(
        "/api/enterprise/expenses/EXP-1003"
    )

    assert response.status_code == 200
    assert response.json()["amount_paise"] == 450000
    assert response.json()["status"] == "PENDING_APPROVAL"


# TOOL REGISTRY AND EXECUTION TESTS


def test_registered_tools():

    tools = list_tools()

    assert len(tools) == 7

    assert all(
        tool["read_only"]
        for tool in tools
    )


def test_agent_tool_permissions():

    expected = {
        "hr": 2,
        "finance": 2,
        "it": 1,
        "sap": 1,
        "general": 1,
        "unknown": 0,
    }

    for agent, count in expected.items():

        assert len(list_tools(agent)) == count


@pytest.mark.parametrize(
    "agent,tool,parameters",
    [
        (
            "hr",
            "get_employee_profile",
            {"employee_id": "EMP-1001"},
        ),
        (
            "hr",
            "get_leave_balance",
            {"employee_id": "EMP-1001"},
        ),
        (
            "finance",
            "get_expense_claim",
            {"claim_id": "EXP-1003"},
        ),
        (
            "finance",
            "get_employee_expense_summary",
            {"employee_id": "EMP-1003"},
        ),
        (
            "it",
            "get_support_ticket",
            {"ticket_id": "INC-1003"},
        ),
        (
            "sap",
            "get_purchase_order",
            {"order_id": "PO-1002"},
        ),
        (
            "general",
            "get_department_overview",
            {},
        ),
    ],
)
def test_successful_tool_execution(agent, tool, parameters):

    result = executor.execute_tool(
        agent, tool, parameters
    )

    assert result["status"] == "success"
    assert result["data"]
    assert result["error"] is None
    assert result["provenance"]["synthetic"] is True
    assert result["execution_time_ms"] >= 0


def test_unauthorized_tool():

    result = executor.execute_tool(
        "hr",
        "get_expense_claim",
        {"claim_id": "EXP-1003"},
    )

    assert result["status"] == "forbidden"
    assert result["data"] is None


def test_unknown_tool():

    result = executor.execute_tool(
        "finance",
        "approve_expense",
        {"claim_id": "EXP-1003"},
    )

    assert result["status"] == "unknown_tool"


@pytest.mark.parametrize(
    "parameters",
    [
        {},
        {"claim_id": "1003"},
        {"claim_id": 1003},
        {"claim_id": "EXP-1003' OR 1=1 --"},
        {"claim_id": "EXP-1003", "status": "APPROVED"},
    ],
)
def test_invalid_tool_parameters(parameters):

    result = executor.execute_tool(
        "finance",
        "get_expense_claim",
        parameters,
    )

    assert result["status"] == "invalid_parameters"
    assert result["data"] is None


def test_invalid_leave_year():

    result = executor.execute_tool(
        "hr",
        "get_leave_balance",
        {
            "employee_id": "EMP-1001",
            "year": "2026",
        },
    )

    assert result["status"] == "invalid_parameters"


def test_missing_business_record():

    result = executor.execute_tool(
        "finance",
        "get_expense_claim",
        {"claim_id": "EXP-9999"},
    )

    assert result["status"] == "not_found"
    assert result["data"] is None


def test_tool_parameter_normalization():

    result = executor.execute_tool(
        "finance",
        "get_expense_claim",
        {"claim_id": " exp-1003 "},
    )

    assert result["status"] == "success"

    assert result["parameters"] == {
        "claim_id": "EXP-1003"
    }


def test_business_provenance():

    result = executor.execute_tool(
        "finance",
        "get_expense_claim",
        {"claim_id": "EXP-1003"},
    )

    provenance = result["provenance"]

    assert provenance["source_type"] == "business_object"
    assert provenance["database"] == "enterprise.db"
    assert provenance["synthetic"] is True

    assert provenance["tables"] == [
        "expense_claims",
        "employees",
    ]

    assert provenance["lookup_parameters"] == {
        "claim_id": "EXP-1003"
    }

    assert provenance["retrieved_at"]
    assert result["data"]["amount_paise"] == 450000


def test_database_unavailable(isolated_database):

    isolated_database.unlink()

    result = executor.execute_tool(
        "finance",
        "get_expense_claim",
        {"claim_id": "EXP-1003"},
    )

    assert result["status"] == "unavailable"
    assert result["data"] is None


def test_forbidden_tool_never_executes(monkeypatch):

    original = executor.get_tool("get_expense_claim")

    from dataclasses import replace

    calls = []

    def forbidden_handler(**kwargs):

        calls.append(kwargs)

        raise AssertionError(
            "Unauthorized handler was executed"
        )

    modified = replace(
        original,
        handler=forbidden_handler,
    )

    monkeypatch.setattr(
        executor,
        "get_tool",
        lambda name: modified,
    )

    result = executor.execute_tool(
        "hr",
        "get_expense_claim",
        {"claim_id": "EXP-1003"},
    )

    assert result["status"] == "forbidden"
    assert calls == []
