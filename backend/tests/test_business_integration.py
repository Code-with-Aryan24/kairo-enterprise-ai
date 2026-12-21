
import pytest

from app.database import enterprise_db

from app.services import orchestrator_service

from app.services.tool_planning_service import (
    plan_business_tools,
)

from app.services.business_response_service import (
    format_currency,
)


@pytest.fixture(autouse=True)
def isolated_enterprise_database(
    tmp_path,
    monkeypatch,
):

    monkeypatch.setattr(
        enterprise_db,
        "DB_PATH",
        tmp_path / "enterprise_test.db",
    )

    enterprise_db.initialize_database()


def unexpected_knowledge_execution(*args, **kwargs):

    pytest.fail(
        "Knowledge pipeline should not execute "
        "for this request."
    )


@pytest.fixture
def block_knowledge_pipeline(monkeypatch):

    monkeypatch.setattr(
        orchestrator_service,
        "execute_knowledge_pipeline",
        unexpected_knowledge_execution,
    )


# ---------------------------------------------
# SECTION 1: Business tool planning
# ---------------------------------------------


@pytest.mark.parametrize(
    "query, expected_mode, expected_tools",
    [
        (
            "What is the annual leave policy?",
            "knowledge",
            [],
        ),
        (
            "Show employee profile EMP-1001",
            "business",
            ["get_employee_profile"],
        ),
        (
            "Show leave balance for EMP-1001",
            "business",
            ["get_leave_balance"],
        ),
        (
            "Show expenses for EMP-1003",
            "business",
            ["get_employee_expense_summary"],
        ),
        (
            "Check EXP-1003",
            "business",
            ["get_expense_claim"],
        ),
        (
            "Check INC-1003",
            "business",
            ["get_support_ticket"],
        ),
        (
            "Check PO-1002",
            "business",
            ["get_purchase_order"],
        ),
        (
            "Show department overview",
            "business",
            ["get_department_overview"],
        ),
        (
            "Check EXP-1003 and how long "
            "does reimbursement normally take?",
            "mixed",
            ["get_expense_claim"],
        ),
        (
            "Approve EXP-1003",
            "unsupported",
            [],
        ),
        (
            "Show EXP-1001 EXP-1002 EXP-1003 "
            "EXP-1004 EXP-1005",
            "clarification",
            [],
        ),
        (
            "Show exp-1003 and EXP-1003",
            "business",
            ["get_expense_claim"],
        ),
    ],
)
def test_business_planning(
    query,
    expected_mode,
    expected_tools,
):

    plan = plan_business_tools(query)

    assert plan.mode == expected_mode

    assert [
        call.tool_name
        for call in plan.calls
    ] == expected_tools


def test_explicit_document_scope():

    plan = plan_business_tools(
        "Check EXP-1003",
        document_id="selected-document",
    )

    assert plan.mode == "knowledge"
    assert not plan.calls


def test_leave_year_extraction():

    plan = plan_business_tools(
        "Show leave balance for EMP-1001 in 2025"
    )

    assert plan.calls[0].parameters == {
        "employee_id": "EMP-1001",
        "year": 2025,
    }


def test_ambiguous_leave_year():

    plan = plan_business_tools(
        "Show leave balance for EMP-1001 "
        "in 2025 and 2026"
    )

    assert plan.mode == "clarification"
    assert not plan.calls


# ---------------------------------------------
# SECTION 2: Deterministic response formatting
# ---------------------------------------------


@pytest.mark.parametrize(
    "paise, expected",
    [
        (450000, "₹4,500.00"),
        (35000000, "₹350,000.00"),
        (101, "₹1.01"),
        (0, "₹0.00"),
    ],
)
def test_currency_formatting(paise, expected):

    assert format_currency(paise) == expected


# ---------------------------------------------
# SECTION 3: Business-only orchestration
# ---------------------------------------------


@pytest.mark.parametrize(
    "query, expected_agent, expected_text",
    [
        (
            "Show employee profile EMP-1001",
            "hr",
            "Aditi Sharma",
        ),
        (
            "Show leave balance for EMP-1001",
            "hr",
            "16 days remaining",
        ),
        (
            "Check EXP-1003",
            "finance",
            "₹4,500.00",
        ),
        (
            "Show expenses for EMP-1003",
            "finance",
            "Total claims: 1",
        ),
        (
            "Check INC-1003",
            "it",
            "critical",
        ),
        (
            "Check PO-1002",
            "sap",
            "₹350,000.00",
        ),
        (
            "Show department overview",
            "general",
            "Total employees: 6",
        ),
    ],
)
def test_business_only_execution(
    query,
    expected_agent,
    expected_text,
    block_knowledge_pipeline,
):

    response = (
        orchestrator_service.execute_multi_agent(
            query
        )
    )

    metadata = response["orchestration"]

    assert expected_text in response["answer"]

    assert response["sources"] == []

    assert metadata["enterprise_mode"] == "business"

    assert metadata["selected_agents"] == [
        expected_agent
    ]

    assert metadata["successful_tools"] == 1

    assert metadata["failed_tools"] == 0

    assert len(metadata["business_sources"]) == 1

    assert metadata["tool_results"][0]["status"] == (
        "success"
    )

    provenance = metadata[
        "business_sources"
    ][0]["provenance"]

    assert provenance["source_type"] == (
        "business_object"
    )

    assert provenance["synthetic"] is True


def test_multiple_business_tools(
    block_knowledge_pipeline,
):

    response = (
        orchestrator_service.execute_multi_agent(
            "Show leave balance and expenses "
            "for EMP-1003"
        )
    )

    metadata = response["orchestration"]

    assert "18 days remaining" in response["answer"]
    assert "₹4,500.00" in response["answer"]

    assert metadata["successful_tools"] == 2

    assert set(metadata["business_agents"]) == {
        "hr",
        "finance",
    }

    assert len(metadata["business_sources"]) == 2


def test_unknown_business_record(
    block_knowledge_pipeline,
):

    response = (
        orchestrator_service.execute_multi_agent(
            "Check EXP-9999"
        )
    )

    metadata = response["orchestration"]

    assert "No matching business records" in (
        response["answer"]
    )

    assert metadata["successful_tools"] == 0
    assert metadata["failed_tools"] == 1
    assert metadata["business_sources"] == []

    assert metadata["tool_results"][0]["status"] == (
        "not_found"
    )


def test_partial_business_response(
    block_knowledge_pipeline,
):

    response = (
        orchestrator_service.execute_multi_agent(
            "Compare EXP-1003 and EXP-9999"
        )
    )

    metadata = response["orchestration"]

    assert "₹4,500.00" in response["answer"]

    assert "No matching business records" in (
        response["answer"]
    )

    assert metadata["successful_tools"] == 1
    assert metadata["failed_tools"] == 1


@pytest.mark.parametrize(
    "query, expected_mode",
    [
        (
            "Approve EXP-1003",
            "unsupported",
        ),
        (
            "Show EXP-1001 EXP-1002 EXP-1003 "
            "EXP-1004 EXP-1005",
            "clarification",
        ),
    ],
)
def test_rejected_business_requests(
    query,
    expected_mode,
    block_knowledge_pipeline,
    monkeypatch,
):

    from app.services import tool_execution_service

    def unexpected_tool(*args, **kwargs):

        pytest.fail(
            "Rejected request executed a business tool."
        )

    monkeypatch.setattr(
        tool_execution_service,
        "execute_tool",
        unexpected_tool,
    )

    response = (
        orchestrator_service.execute_multi_agent(
            query
        )
    )

    metadata = response["orchestration"]

    assert metadata["enterprise_mode"] == expected_mode
    assert metadata["tool_results"] == []
    assert metadata["business_sources"] == []
    assert response["sources"] == []


# ---------------------------------------------
# SECTION 4: Mixed evidence orchestration
# ---------------------------------------------


def mock_document_response():

    return {
        "answer": (
            "Reimbursement processing takes "
            "15 working days."
        ),
        "sources": [
            {
                "document_id": "test-policy",
                "chunk_id": 0,
                "page_numbers": [1],
                "supporting_text": [
                    "Reimbursement processing "
                    "takes 15 working days."
                ],
                "score": 0.9,
            }
        ],
        "orchestration": {
            "strategy": "hybrid",
            "selected_agents": ["finance"],
            "agents": [],
            "evidence": {
                "retrieved_count": 1,
                "unique_count": 1,
                "duplicates_removed": 0,
                "final_context_count": 1,
            },
        },
    }


def test_mixed_enterprise_response(monkeypatch):

    calls = []

    def fake_knowledge(
        query,
        top_k=3,
        document_id=None,
    ):

        calls.append(query)

        return mock_document_response()

    monkeypatch.setattr(
        orchestrator_service,
        "execute_knowledge_pipeline",
        fake_knowledge,
    )

    response = (
        orchestrator_service.execute_multi_agent(
            "Check EXP-1003 and how long "
            "does reimbursement normally take?"
        )
    )

    metadata = response["orchestration"]

    assert len(calls) == 1

    assert metadata["enterprise_mode"] == "mixed"

    assert "₹4,500.00" in response["answer"]
    assert "15 working days" in response["answer"]

    assert len(response["sources"]) == 1
    assert len(metadata["business_sources"]) == 1

    assert metadata["business_agents"] == ["finance"]
    assert metadata["document_agents"] == ["finance"]

    assert metadata["selected_agents"] == ["finance"]


def test_mixed_response_without_document_evidence(
    monkeypatch,
):

    def fake_knowledge(*args, **kwargs):

        response = mock_document_response()

        response["answer"] = (
            "Insufficient document evidence."
        )

        response["sources"] = []

        return response

    monkeypatch.setattr(
        orchestrator_service,
        "execute_knowledge_pipeline",
        fake_knowledge,
    )

    response = (
        orchestrator_service.execute_multi_agent(
            "Check EXP-1003 and explain "
            "the reimbursement policy"
        )
    )

    assert "₹4,500.00" in response["answer"]

    assert "Insufficient document evidence" in (
        response["answer"]
    )

    assert response["sources"] == []

    assert len(
        response["orchestration"]["business_sources"]
    ) == 1


# ---------------------------------------------
# SECTION 5: Knowledge pipeline compatibility
# ---------------------------------------------


@pytest.mark.parametrize(
    "query, document_id",
    [
        (
            "What is the annual leave policy?",
            None,
        ),
        (
            "Check EXP-1003",
            "selected-document",
        ),
    ],
)
def test_knowledge_pipeline_compatibility(
    query,
    document_id,
    monkeypatch,
):

    from app.services import tool_execution_service

    calls = []

    expected_response = mock_document_response()

    def fake_knowledge(
        query,
        top_k=3,
        document_id=None,
    ):

        calls.append(
            (query, top_k, document_id)
        )

        return expected_response

    def unexpected_tool(*args, **kwargs):

        pytest.fail(
            "Knowledge-only request executed a tool."
        )

    monkeypatch.setattr(
        orchestrator_service,
        "execute_knowledge_pipeline",
        fake_knowledge,
    )

    monkeypatch.setattr(
        tool_execution_service,
        "execute_tool",
        unexpected_tool,
    )

    response = (
        orchestrator_service.execute_multi_agent(
            query,
            top_k=3,
            document_id=document_id,
        )
    )

    assert calls == [
        (query, 3, document_id)
    ]

    assert response == expected_response


@pytest.mark.parametrize(
    "query, top_k",
    [
        ("   ", 3),
        ("Check EXP-1003", 0),
        ("Check EXP-1003", 11),
    ],
)
def test_invalid_orchestration_request(
    query,
    top_k,
):

    with pytest.raises(ValueError):

        orchestrator_service.execute_multi_agent(
            query,
            top_k=top_k,
        )
