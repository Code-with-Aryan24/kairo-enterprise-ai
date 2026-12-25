"""Live, read-only verification of SQLite/PostgreSQL API-equivalent service results.

Use with the backend stopped. Does not contact SAP or Gemini.
"""
import json
import os
from contextlib import contextmanager

from app.database import enterprise_runtime as runtime
from app.services import enterprise_service as service
from app.services.tool_execution_service import execute_tool
from migrate_enterprise_postgres import SOURCE, read_snapshot


@contextmanager
def backend(mode):
    previous = os.environ.get("ENTERPRISE_DB_BACKEND")
    os.environ["ENTERPRISE_DB_BACKEND"] = mode
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("ENTERPRISE_DB_BACKEND", None)
        else:
            os.environ["ENTERPRISE_DB_BACKEND"] = previous


def require(condition, label):
    if not condition:
        raise RuntimeError(label)


def verify_permissions():
    with runtime.postgres_reader() as conn:
        role = conn.execute("""
            SELECT current_user AS username, rolsuper, rolcreatedb,
                   rolcreaterole, rolreplication, rolbypassrls,
                   current_setting('transaction_read_only') AS read_only,
                   has_schema_privilege(current_user, 'enterprise', 'CREATE') AS can_create
            FROM pg_roles WHERE rolname = current_user
        """).fetchone()
        require(role["username"] == "kairo_enterprise_reader", "Unexpected PostgreSQL user.")
        require(role["read_only"] == "on", "Transaction is not read-only.")
        require(not any(role[key] for key in (
            "rolsuper", "rolcreatedb", "rolcreaterole", "rolreplication",
            "rolbypassrls", "can_create",
        )), "Unexpected elevated role permissions.")
        for table in runtime.TABLES:
            row = conn.execute("""
                SELECT has_table_privilege(current_user, %s, 'SELECT') AS can_read,
                       has_table_privilege(current_user, %s, 'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') AS other_privilege
            """, (f"enterprise.{table}", f"enterprise.{table}")).fetchone()
            require(row["can_read"] and not row["other_privilege"], f"Unexpected privileges: {table}")
    print("PASS | Reader role and read-only permissions for all six tables")


def main():
    snapshot = read_snapshot(SOURCE)
    verify_permissions()
    checks = [
        ("overview", service.get_enterprise_overview, ()),
        ("department overview", service.get_department_overview, ()),
    ]
    for row in snapshot["employees"]:
        checks.extend([
            ("profile", service.get_employee_profile, (row[0],)),
            ("expense summary", service.get_employee_expense_summary, (row[0],)),
        ])
    for employee, year in sorted({(r[1], r[3]) for r in snapshot["leave_balances"]}):
        checks.append(("leave balance", service.get_leave_balance, (employee, year)))
    for table, function in (
        ("expense_claims", service.get_expense_claim),
        ("support_tickets", service.get_support_ticket),
        ("purchase_orders", service.get_purchase_order),
    ):
        for row in snapshot[table]:
            checks.append((table, function, (row[0],)))
    checks.extend([
        ("missing employee", service.get_employee_profile, ("KAIRO-NONEXISTENT",)),
        ("missing expense", service.get_expense_claim, ("KAIRO-NONEXISTENT",)),
        ("missing ticket", service.get_support_ticket, ("KAIRO-NONEXISTENT",)),
        ("missing order", service.get_purchase_order, ("KAIRO-NONEXISTENT",)),
        ("SQL injection literal", service.get_employee_profile, ("EMP-1001' OR 1=1 --",)),
    ])
    for name, function, args in checks:
        with backend("sqlite"):
            original = function(*args)
        with backend("postgresql"):
            migrated = function(*args)
        # JSON comparison also checks the outward representation of dates and paise.
        require(json.dumps(original, sort_keys=True) == json.dumps(migrated, sort_keys=True),
                f"Service mismatch: {name}")
        print(f"PASS | {name}")
    with backend("postgresql"):
        result = execute_tool("general", "get_department_overview", {})
        require(result["status"] == "success", "Controlled tool did not succeed.")
        require(result["provenance"].get("database_engine") == "postgresql",
                "Incorrect provenance.")
        require(result["provenance"]["synthetic"] is True, "Synthetic flag lost.")
    print("PASS | Controlled tool and PostgreSQL provenance")
    print(f"PASSED | {len(checks)} service comparisons + 2 role/tool checks")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"FAILED | {type(exc).__name__}")
        if isinstance(exc, (RuntimeError, runtime.EnterpriseDatabaseError)):
            print(str(exc))
        raise SystemExit(1) from None
