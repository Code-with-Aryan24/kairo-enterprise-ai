from dataclasses import dataclass
from types import MappingProxyType
from typing import Callable

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.services import enterprise_service, sap_connector_service


class ToolParameters(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    @field_validator("*", mode="before")
    @classmethod
    def normalize_strings(cls, value):
        if isinstance(value, str):
            return value.strip().upper()
        return value


class EmployeeParameters(ToolParameters):
    employee_id: str = Field(pattern=r"^EMP-[0-9]{4}$")


class LeaveParameters(EmployeeParameters):
    year: int = Field(default=2026, ge=2000, le=2100)


class ExpenseParameters(ToolParameters):
    claim_id: str = Field(pattern=r"^EXP-[0-9]{4}$")


class TicketParameters(ToolParameters):
    ticket_id: str = Field(pattern=r"^INC-[0-9]{4}$")


class PurchaseOrderParameters(ToolParameters):
    order_id: str = Field(pattern=r"^PO-[0-9]{4}$")


class SAPBusinessPartnerParameters(ToolParameters):
    partner_id: str = Field(pattern=r"^[A-Z0-9]{1,10}$")


class SAPBusinessPartnerListParameters(ToolParameters):
    limit: int = Field(default=5, ge=1, le=20)


class EmptyParameters(ToolParameters):
    pass


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    allowed_agents: tuple[str, ...]
    parameters: type[BaseModel]
    handler: Callable
    source_tables: tuple[str, ...]
    source_system: str = "local"


TOOL_REGISTRY = MappingProxyType({
    "get_employee_profile": ToolDefinition(
        name="get_employee_profile",
        description="Retrieve an employee profile.",
        allowed_agents=("hr",),
        parameters=EmployeeParameters,
        handler=enterprise_service.get_employee_profile,
        source_tables=("employees", "departments"),
    ),
    "get_leave_balance": ToolDefinition(
        name="get_leave_balance",
        description="Retrieve employee leave balances.",
        allowed_agents=("hr",),
        parameters=LeaveParameters,
        handler=enterprise_service.get_leave_balance,
        source_tables=("leave_balances", "employees"),
    ),
    "get_expense_claim": ToolDefinition(
        name="get_expense_claim",
        description="Retrieve an expense claim and its status.",
        allowed_agents=("finance",),
        parameters=ExpenseParameters,
        handler=enterprise_service.get_expense_claim,
        source_tables=("expense_claims", "employees"),
    ),
    "get_employee_expense_summary": ToolDefinition(
        name="get_employee_expense_summary",
        description="Summarize an employee's expense claims.",
        allowed_agents=("finance",),
        parameters=EmployeeParameters,
        handler=enterprise_service.get_employee_expense_summary,
        source_tables=("expense_claims", "employees", "departments"),
    ),
    "get_support_ticket": ToolDefinition(
        name="get_support_ticket",
        description="Retrieve an IT support ticket.",
        allowed_agents=("it",),
        parameters=TicketParameters,
        handler=enterprise_service.get_support_ticket,
        source_tables=("support_tickets", "employees"),
    ),
    "get_purchase_order": ToolDefinition(
        name="get_purchase_order",
        description="Retrieve a purchase order and its status.",
        allowed_agents=("sap",),
        parameters=PurchaseOrderParameters,
        handler=enterprise_service.get_purchase_order,
        source_tables=("purchase_orders", "departments"),
    ),
    "get_sap_business_partner": ToolDefinition(
        name="get_sap_business_partner",
        description="Retrieve a SAP sandbox business partner.",
        allowed_agents=("sap",),
        parameters=SAPBusinessPartnerParameters,
        handler=sap_connector_service.get_business_partner,
        source_tables=(),
        source_system="sap_sandbox",
    ),
    "list_sap_business_partners": ToolDefinition(
        name="list_sap_business_partners",
        description="List SAP sandbox business partners.",
        allowed_agents=("sap",),
        parameters=SAPBusinessPartnerListParameters,
        handler=sap_connector_service.list_business_partners,
        source_tables=(),
        source_system="sap_sandbox",
    ),
    "get_department_overview": ToolDefinition(
        name="get_department_overview",
        description="Retrieve department employee statistics.",
        allowed_agents=("general",),
        parameters=EmptyParameters,
        handler=enterprise_service.get_department_overview,
        source_tables=("departments", "employees"),
    ),
})


def get_tool(tool_name: str):
    return TOOL_REGISTRY.get(tool_name)


def list_tools(agent_id: str | None = None):
    tools = []
    for tool in TOOL_REGISTRY.values():
        if agent_id is not None and agent_id not in tool.allowed_agents:
            continue
        tools.append({
            "name": tool.name,
            "description": tool.description,
            "allowed_agents": list(tool.allowed_agents),
            "parameters": tool.parameters.model_json_schema(),
            "source_tables": list(tool.source_tables),
            "source_system": tool.source_system,
            "read_only": True,
        })
    return tools
