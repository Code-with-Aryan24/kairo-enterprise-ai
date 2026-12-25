-- Executed in a new enterprise schema by migrate_enterprise_postgres.py.
-- PostgreSQL types preserve integer paise and enforce real calendar dates.
SET LOCAL search_path TO enterprise, pg_catalog;

CREATE TABLE departments (
    department_id TEXT PRIMARY KEY NOT NULL,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE employees (
    employee_id TEXT PRIMARY KEY NOT NULL,
    department_id TEXT NOT NULL,
    name TEXT NOT NULL,
    designation TEXT NOT NULL,
    employment_status TEXT NOT NULL DEFAULT 'ACTIVE'
        CHECK (employment_status IN ('ACTIVE', 'INACTIVE')),

    FOREIGN KEY (department_id)
        REFERENCES departments(department_id)
        ON DELETE RESTRICT
);

CREATE TABLE leave_balances (
    balance_id TEXT PRIMARY KEY NOT NULL,
    employee_id TEXT NOT NULL,
    leave_type TEXT NOT NULL
        CHECK (leave_type IN ('ANNUAL', 'SICK')),
    year INTEGER NOT NULL CHECK (year >= 2000),
    allocated_days INTEGER NOT NULL
        CHECK (allocated_days >= 0),
    used_days INTEGER NOT NULL DEFAULT 0
        CHECK (used_days >= 0),

    CHECK (used_days <= allocated_days),
    UNIQUE (employee_id, leave_type, year),

    FOREIGN KEY (employee_id)
        REFERENCES employees(employee_id)
        ON DELETE RESTRICT
);

CREATE TABLE expense_claims (
    claim_id TEXT PRIMARY KEY NOT NULL,
    employee_id TEXT NOT NULL,
    amount_paise BIGINT NOT NULL
        CHECK (amount_paise > 0),
    category TEXT NOT NULL,
    status TEXT NOT NULL
        CHECK (status IN (
            'SUBMITTED',
            'PENDING_APPROVAL',
            'APPROVED',
            'REJECTED',
            'PAID'
        )),
    submitted_at DATE NOT NULL,

    FOREIGN KEY (employee_id)
        REFERENCES employees(employee_id)
        ON DELETE RESTRICT
);

CREATE TABLE support_tickets (
    ticket_id TEXT PRIMARY KEY NOT NULL,
    employee_id TEXT NOT NULL,
    subject TEXT NOT NULL,
    priority TEXT NOT NULL
        CHECK (priority IN (
            'LOW', 'MEDIUM', 'HIGH', 'CRITICAL'
        )),
    status TEXT NOT NULL
        CHECK (status IN (
            'OPEN', 'IN_PROGRESS', 'RESOLVED', 'CLOSED'
        )),
    created_at DATE NOT NULL,

    FOREIGN KEY (employee_id)
        REFERENCES employees(employee_id)
        ON DELETE RESTRICT
);

CREATE TABLE purchase_orders (
    order_id TEXT PRIMARY KEY NOT NULL,
    department_id TEXT NOT NULL,
    supplier TEXT NOT NULL,
    amount_paise BIGINT NOT NULL
        CHECK (amount_paise > 0),
    status TEXT NOT NULL
        CHECK (status IN (
            'CREATED',
            'APPROVED',
            'ORDERED',
            'DELIVERED',
            'CANCELLED'
        )),
    created_at DATE NOT NULL,

    FOREIGN KEY (department_id)
        REFERENCES departments(department_id)
        ON DELETE RESTRICT
);

CREATE INDEX idx_employees_department
    ON employees(department_id);

CREATE INDEX idx_expense_employee_status
    ON expense_claims(employee_id, status);

CREATE INDEX idx_ticket_employee_status
    ON support_tickets(employee_id, status);

CREATE INDEX idx_order_department_status
    ON purchase_orders(department_id, status);
