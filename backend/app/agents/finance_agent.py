
from app.agents.base_agent import (
    BaseAgent, AgentProfile, AgentRequest, AgentPlan
)


class FinanceAgent(BaseAgent):

    @property
    def profile(self) -> AgentProfile:
        return AgentProfile(
            agent_id="finance",
            name="Finance Agent",
            description=(
                "Reimbursements, expenses, budgets, "
                "payments and financial policies."
            ),
            domains=("finance",),
        )

    def plan(self, request: AgentRequest) -> AgentPlan:
        return AgentPlan(
            agent_id=self.profile.agent_id,
            query=request.query,
            domains=self.profile.domains,
            top_k=request.top_k,
            document_id=request.document_id,
        )
