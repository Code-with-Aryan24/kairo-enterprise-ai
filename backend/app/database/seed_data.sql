
INSERT INTO departments (department_id, name)
VALUES
    ('DEP-HR', 'Human Resources'),
    ('DEP-FIN', 'Finance'),
    ('DEP-IT', 'Information Technology'),
    ('DEP-SAP', 'SAP Enterprise Systems')
ON CONFLICT (department_id) DO NOTHING;


INSERT INTO employees (
    employee_id, department_id, name,
    designation, employment_status
)
VALUES
    ('EMP-1001', 'DEP-HR', 'Aditi Sharma',
        'HR Executive', 'ACTIVE'),
    ('EMP-1002', 'DEP-FIN', 'Rohan Mehta',
        'Financial Analyst', 'ACTIVE'),
    ('EMP-1003', 'DEP-IT', 'Neha Verma',
        'Software Engineer', 'ACTIVE'),
    ('EMP-1004', 'DEP-SAP', 'Karan Malhotra',
        'SAP Consultant', 'ACTIVE'),
    ('EMP-1005', 'DEP-IT', 'Ishita Rao',
        'Systems Administrator', 'ACTIVE'),
    ('EMP-1006', 'DEP-FIN', 'Vikram Sinha',
        'Finance Manager', 'ACTIVE')
ON CONFLICT (employee_id) DO NOTHING;


INSERT INTO leave_balances (
    balance_id, employee_id, leave_type,
    year, allocated_days, used_days
)
VALUES
    ('LB-001', 'EMP-1001', 'ANNUAL', 2026, 24, 8),
    ('LB-002', 'EMP-1001', 'SICK', 2026, 12, 3),
    ('LB-003', 'EMP-1002', 'ANNUAL', 2026, 24, 12),
    ('LB-004', 'EMP-1002', 'SICK', 2026, 12, 2),
    ('LB-005', 'EMP-1003', 'ANNUAL', 2026, 24, 6),
    ('LB-006', 'EMP-1003', 'SICK', 2026, 12, 4),
    ('LB-007', 'EMP-1004', 'ANNUAL', 2026, 24, 10),
    ('LB-008', 'EMP-1004', 'SICK', 2026, 12, 1),
    ('LB-009', 'EMP-1005', 'ANNUAL', 2026, 24, 9),
    ('LB-010', 'EMP-1005', 'SICK', 2026, 12, 5),
    ('LB-011', 'EMP-1006', 'ANNUAL', 2026, 24, 14),
    ('LB-012', 'EMP-1006', 'SICK', 2026, 12, 2)
ON CONFLICT (balance_id) DO NOTHING;


INSERT INTO expense_claims (
    claim_id, employee_id, amount_paise,
    category, status, submitted_at
)
VALUES
    ('EXP-1001', 'EMP-1001', 150000,
        'Internet', 'PAID', '2026-12-01'),
    ('EXP-1002', 'EMP-1002', 320000,
        'Travel', 'APPROVED', '2026-12-02'),
    ('EXP-1003', 'EMP-1003', 450000,
        'Travel', 'PENDING_APPROVAL', '2026-12-04'),
    ('EXP-1004', 'EMP-1004', 750000,
        'Training', 'SUBMITTED', '2026-12-05'),
    ('EXP-1005', 'EMP-1005', 180000,
        'Equipment', 'REJECTED', '2026-12-06'),
    ('EXP-1006', 'EMP-1006', 1250000,
        'Travel', 'PAID', '2026-12-07')
ON CONFLICT (claim_id) DO NOTHING;


INSERT INTO support_tickets (
    ticket_id, employee_id, subject,
    priority, status, created_at
)
VALUES
    ('INC-1001', 'EMP-1001', 'VPN connection failure',
        'HIGH', 'OPEN', '2026-12-02'),
    ('INC-1002', 'EMP-1002', 'Finance portal access',
        'MEDIUM', 'IN_PROGRESS', '2026-12-03'),
    ('INC-1003', 'EMP-1003', 'Development server outage',
        'CRITICAL', 'IN_PROGRESS', '2026-12-04'),
    ('INC-1004', 'EMP-1004', 'SAP system login issue',
        'HIGH', 'RESOLVED', '2026-12-05'),
    ('INC-1005', 'EMP-1005', 'Software installation',
        'LOW', 'CLOSED', '2026-12-06'),
    ('INC-1006', 'EMP-1006', 'Email synchronization',
        'MEDIUM', 'OPEN', '2026-12-07')
ON CONFLICT (ticket_id) DO NOTHING;


INSERT INTO purchase_orders (
    order_id, department_id, supplier,
    amount_paise, status, created_at
)
VALUES
    ('PO-1001', 'DEP-IT', 'Nova Systems Supply',
        12500000, 'APPROVED', '2026-12-01'),
    ('PO-1002', 'DEP-SAP', 'Vertex Enterprise Solutions',
        35000000, 'ORDERED', '2026-12-02'),
    ('PO-1003', 'DEP-HR', 'SkillBridge Learning',
        4500000, 'DELIVERED', '2026-12-03'),
    ('PO-1004', 'DEP-FIN', 'Apex Office Solutions',
        2800000, 'CREATED', '2026-12-04'),
    ('PO-1005', 'DEP-IT', 'CloudEdge Technologies',
        8500000, 'CANCELLED', '2026-12-05')
ON CONFLICT (order_id) DO NOTHING;
