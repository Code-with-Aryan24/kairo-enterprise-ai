
from app.agents.base_agent import (
    BaseAgent, AgentProfile, AgentRequest, AgentPlan
)


class SAPAgent(BaseAgent):

    @property
    def profile(self) -> AgentProfile:
        return AgentProfile(
            agent_id="sap",
            name="SAP Agent",
            description=(
                "SAP knowledge, ERP documentation "
                "and enterprise business processes."
            ),
            domains=("sap",),
        )

    def plan(self, request: AgentRequest) -> AgentPlan:
        return AgentPlan(
            agent_id=self.profile.agent_id,
            query=request.query,
            domains=self.profile.domains,
            top_k=request.top_k,
            document_id=request.document_id,
        )
