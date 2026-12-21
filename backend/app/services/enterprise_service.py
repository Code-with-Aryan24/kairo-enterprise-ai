
from app.database.enterprise_db import (
    get_connection,
    get_database_summary,
)


def fetch_one(sql, parameters=()):
    """Execute a predefined query and return one record."""

    with get_connection() as connection:
        row = connection.execute(
            sql, parameters
        ).fetchone()

        return dict(row) if row is not None else None


def fetch_all(sql, parameters=()):
    """Execute a predefined query and return multiple records."""

    with get_connection() as connection:
        rows = connection.execute(
            sql, parameters
        ).fetchall()

        return [dict(row) for row in rows]


# HR BUSINESS OBJECTS


def get_employee_profile(employee_id: str):
    return fetch_one(
        """
        SELECT
            e.employee_id,
            e.name,
            e.designation,
            e.employment_status,
            d.department_id,
            d.name AS department
        FROM employees e
        INNER JOIN departments d
            ON e.department_id = d.department_id
        WHERE e.employee_id = ?
        """,
        (employee_id.strip().upper(),),
    )


def get_leave_balance(
    employee_id: str,
    year: int = 2026,
):
    return fetch_all(
        """
        SELECT
            l.balance_id,
            l.employee_id,
            e.name AS employee_name,
            l.leave_type,
            l.year,
            l.allocated_days,
            l.used_days,
            l.allocated_days - l.used_days
                AS remaining_days
        FROM leave_balances l
        INNER JOIN employees e
            ON l.employee_id = e.employee_id
        WHERE l.employee_id = ?
            AND l.year = ?
        ORDER BY l.leave_type
        """,
        (employee_id.strip().upper(), year),
    )


# FINANCE BUSINESS OBJECTS


def get_expense_claim(claim_id: str):
    return fetch_one(
        """
        SELECT
            c.claim_id,
            c.employee_id,
            e.name AS employee_name,
            c.category,
            c.amount_paise,
            c.status,
            c.submitted_at
        FROM expense_claims c
        INNER JOIN employees e
            ON c.employee_id = e.employee_id
        WHERE c.claim_id = ?
        """,
        (claim_id.strip().upper(),),
    )


def get_employee_expense_summary(employee_id: str):
    employee_id = employee_id.strip().upper()

    employee = get_employee_profile(employee_id)

    if employee is None:
        return None

    records = fetch_all(
        """
        SELECT
            status,
            COUNT(*) AS claim_count,
            SUM(amount_paise) AS total_amount_paise
        FROM expense_claims
        WHERE employee_id = ?
        GROUP BY status
        ORDER BY status
        """,
        (employee_id,),
    )

    return {
        "employee_id": employee_id,
        "employee_name": employee["name"],
        "total_claims": sum(
            row["claim_count"] for row in records
        ),
        "total_amount_paise": sum(
            row["total_amount_paise"]
            for row in records
        ),
        "status_breakdown": records,
    }


# IT BUSINESS OBJECTS


def get_support_ticket(ticket_id: str):
    return fetch_one(
        """
        SELECT
            t.ticket_id,
            t.employee_id,
            e.name AS employee_name,
            t.subject,
            t.priority,
            t.status,
            t.created_at
        FROM support_tickets t
        INNER JOIN employees e
            ON t.employee_id = e.employee_id
        WHERE t.ticket_id = ?
        """,
        (ticket_id.strip().upper(),),
    )


# SAP-INSPIRED BUSINESS OBJECTS


def get_purchase_order(order_id: str):
    return fetch_one(
        """
        SELECT
            p.order_id,
            p.department_id,
            d.name AS department,
            p.supplier,
            p.amount_paise,
            p.status,
            p.created_at
        FROM purchase_orders p
        INNER JOIN departments d
            ON p.department_id = d.department_id
        WHERE p.order_id = ?
        """,
        (order_id.strip().upper(),),
    )


# GENERAL ENTERPRISE BUSINESS OBJECTS


def get_department_overview():
    return fetch_all(
        """
        SELECT
            d.department_id,
            d.name AS department,
            COUNT(e.employee_id) AS employee_count,
            SUM(
                CASE
                    WHEN e.employment_status = 'ACTIVE'
                    THEN 1
                    ELSE 0
                END
            ) AS active_employees
        FROM departments d
        LEFT JOIN employees e
            ON d.department_id = e.department_id
        GROUP BY d.department_id, d.name
        ORDER BY d.department_id
        """
    )


def get_enterprise_overview():
    return {
        "organization": "NovaTech",
        "data_source": "synthetic_enterprise_database",
        "currency": "INR",
        "monetary_unit": "paise",
        "record_counts": get_database_summary(),
        "departments": get_department_overview(),
    }
