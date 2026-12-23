from unittest.mock import Mock

import httpx
import pytest

from app.tools.registry import get_tool, list_tools
from app.services import sap_connector_service as sap
from app.services.tool_planning_service import plan_business_tools
from app.services.tool_execution_service import execute_tool
from app.services.business_response_service import build_business_response
from app.services.orchestrator_service import execute_multi_agent


@pytest.fixture
def sap_response(monkeypatch):
    monkeypatch.setenv("SAP_API_KEY", "test-api-key")
    response = Mock()
    response.json.return_value = {
        "d": {"results": [{
            "BusinessPartner": "202",
            "BusinessPartnerFullName": "Test Company",
            "BusinessPartnerCategory": "2",
            "BusinessPartnerGrouping": "BP01",
            "Customer": "202",
            "Supplier": "",
        }]},
    }
    request = Mock(return_value=response)
    monkeypatch.setattr(sap.httpx, "get", request)
    return request


def test_sap_tools_registered():
    assert get_tool("get_sap_business_partner") is not None
    assert get_tool("list_sap_business_partners") is not None
    names = {tool["name"] for tool in list_tools("sap")}
    assert names == {
        "get_purchase_order", "get_sap_business_partner",
        "list_sap_business_partners",
    }


@pytest.mark.parametrize("query", [
    "List five SAP business partners",
    "List 5 SAP business partners",
    "Show SAP business partners",
    "List five SAP partners",
    "Show SAP partners",
])
def test_sap_list_planning(query):
    plan = plan_business_tools(query)
    assert plan.mode == "business"
    assert len(plan.calls) == 1
    call = plan.calls[0]
    assert call.agent_id == "sap"
    assert call.tool_name == "list_sap_business_partners"
    assert call.parameters == {"limit": 5}


@pytest.mark.parametrize("query", [
    "Who is SAP business partner 202?",
    "Show Sap partner 202",
    "Who is SAP partner 202?",
])
def test_sap_lookup_planning(query):
    plan = plan_business_tools(query)
    assert plan.mode == "business"
    assert plan.calls[0].tool_name == "get_sap_business_partner"
    assert plan.calls[0].parameters == {"partner_id": "202"}


@pytest.mark.parametrize("query", [
    "Show SAP business partner 203 and explain our reimbursement policy.",
    "Show SAP partner 203 and explain our reimbursement policy.",
])
def test_sap_mixed_planning(query):
    plan = plan_business_tools(query)
    assert plan.mode == "mixed"
    assert len(plan.calls) == 1


@pytest.mark.parametrize("query", [
    "Show SAP business partner 202",
    "Show SAP partner 202",
])
def test_sap_document_scope(query):
    plan = plan_business_tools(query, document_id="test-document")
    assert plan.mode == "knowledge"
    assert plan.calls == ()


@pytest.mark.parametrize("query", [
    "Delete SAP business partner 202",
    "Delete SAP partner 202",
])
def test_sap_write_rejected(query):
    plan = plan_business_tools(query)
    assert plan.mode == "unsupported"
    assert plan.calls == ()


def test_invalid_listing_limit():
    plan = plan_business_tools("List 21 SAP business partners")
    assert plan.mode == "clarification"


def test_sap_agent_permission(sap_response):
    result = execute_tool("finance", "get_sap_business_partner", {"partner_id": "202"})
    assert result["status"] == "forbidden"
    sap_response.assert_not_called()


def test_sap_invalid_parameters(sap_response):
    result = execute_tool(
        "sap", "get_sap_business_partner", {"partner_id": "202' OR 1=1"}
    )
    assert result["status"] == "invalid_parameters"
    sap_response.assert_not_called()


def test_sap_lookup_execution(sap_response):
    result = execute_tool("sap", "get_sap_business_partner", {"partner_id": "202"})
    assert result["status"] == "success"
    assert result["data"]["full_name"] == "Test Company"
    assert result["provenance"]["source_system"] == "sap_sandbox"
    assert result["provenance"]["database"] is None


def test_sap_list_execution(sap_response):
    result = execute_tool("sap", "list_sap_business_partners", {"limit": 5})
    assert result["status"] == "success"
    assert len(result["data"]) == 1


def test_sap_unavailable(monkeypatch):
    monkeypatch.setenv("SAP_API_KEY", "test-api-key")
    monkeypatch.setattr(
        sap.httpx, "get",
        Mock(side_effect=httpx.ConnectError("Connection failed")),
    )
    result = execute_tool("sap", "get_sap_business_partner", {"partner_id": "202"})
    assert result["status"] == "unavailable"
    response = build_business_response([result])
    assert "SAP sandbox" in response["answer"]
    assert response["business_sources"] == []


def test_sap_not_found(sap_response):
    result = execute_tool("sap", "get_sap_business_partner", {"partner_id": "999"})
    assert result["status"] == "not_found"


def test_sap_response_provenance(sap_response):
    result = execute_tool("sap", "get_sap_business_partner", {"partner_id": "202"})
    response = build_business_response([result])
    assert "Test Company" in response["answer"]
    assert "SAP Business Accelerator Hub" in response["answer"]
    assert "NovaTech Enterprise Database" not in response["answer"]
    assert response["successful_tools"] == 1


def test_sap_orchestration(sap_response, monkeypatch):
    from app.services import orchestrator_service
    monkeypatch.setattr(
        orchestrator_service, "execute_knowledge_pipeline",
        Mock(side_effect=AssertionError("Business-only SAP request must not use RAG.")),
    )
    response = execute_multi_agent("Show SAP business partner 202")
    assert "Test Company" in response["answer"]
    assert response["sources"] == []
    orchestration = response["orchestration"]
    assert orchestration["enterprise_mode"] == "business"
    assert orchestration["selected_agents"] == ["sap"]
    assert orchestration["successful_tools"] == 1
