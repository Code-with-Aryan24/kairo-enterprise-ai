
from fastapi import APIRouter, HTTPException, Query

from app.services.enterprise_service import (
    get_employee_profile,
    get_leave_balance,
    get_expense_claim,
    get_employee_expense_summary,
    get_support_ticket,
    get_purchase_order,
    get_enterprise_overview,
)


router = APIRouter(
    prefix="/api/enterprise",
    tags=["Enterprise Business Objects"],
)


def require_record(record, message):
    if record is None:
        raise HTTPException(
            status_code=404,
            detail=message,
        )

    return record


@router.get("/overview")
def enterprise_overview():
    return get_enterprise_overview()


@router.get("/employees/{employee_id}")
def employee_profile(employee_id: str):
    return require_record(
        get_employee_profile(employee_id),
        "Employee not found.",
    )


@router.get("/employees/{employee_id}/leave")
def employee_leave(
    employee_id: str,
    year: int = Query(default=2026, ge=2000, le=2100),
):
    require_record(
        get_employee_profile(employee_id),
        "Employee not found.",
    )

    return {
        "employee_id": employee_id.strip().upper(),
        "year": year,
        "balances": get_leave_balance(
            employee_id, year
        ),
    }


@router.get("/employees/{employee_id}/expenses")
def employee_expenses(employee_id: str):
    return require_record(
        get_employee_expense_summary(employee_id),
        "Employee not found.",
    )


@router.get("/expenses/{claim_id}")
def expense_claim(claim_id: str):
    return require_record(
        get_expense_claim(claim_id),
        "Expense claim not found.",
    )


@router.get("/tickets/{ticket_id}")
def support_ticket(ticket_id: str):
    return require_record(
        get_support_ticket(ticket_id),
        "Support ticket not found.",
    )


@router.get("/purchase-orders/{order_id}")
def purchase_order(order_id: str):
    return require_record(
        get_purchase_order(order_id),
        "Purchase order not found.",
    )
