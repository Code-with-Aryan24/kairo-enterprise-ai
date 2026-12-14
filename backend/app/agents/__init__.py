
from app.agents.base_agent import (
    BaseAgent,
    AgentProfile,
    AgentRequest,
    AgentPlan,
)
from app.agents.registry import AgentRegistry
from app.agents.hr_agent import HRAgent
from app.agents.finance_agent import FinanceAgent
from app.agents.it_agent import ITAgent
from app.agents.sap_agent import SAPAgent
from app.agents.general_agent import GeneralAgent


def create_default_registry() -> AgentRegistry:
    """Initialize the standard KAIRO agent collection."""

    registry = AgentRegistry()

    for agent in (
        HRAgent(),
        FinanceAgent(),
        ITAgent(),
        SAPAgent(),
        GeneralAgent(),
    ):
        registry.register(agent)

    return registry


__all__ = [
    "BaseAgent",
    "AgentProfile",
    "AgentRequest",
    "AgentPlan",
    "AgentRegistry",
    "HRAgent",
    "FinanceAgent",
    "ITAgent",
    "SAPAgent",
    "GeneralAgent",
    "create_default_registry",
]
