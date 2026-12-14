
from app.agents.base_agent import (
    BaseAgent, AgentProfile, AgentRequest, AgentPlan
)


class HRAgent(BaseAgent):

    @property
    def profile(self) -> AgentProfile:
        return AgentProfile(
            agent_id="hr",
            name="HR Agent",
            description=(
                "Employee policies, leave, benefits, "
                "onboarding and workforce information."
            ),
            domains=("hr",),
        )

    def plan(self, request: AgentRequest) -> AgentPlan:
        return AgentPlan(
            agent_id=self.profile.agent_id,
            query=request.query,
            domains=self.profile.domains,
            top_k=request.top_k,
            document_id=request.document_id,
        )
