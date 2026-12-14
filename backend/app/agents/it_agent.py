
from app.agents.base_agent import (
    BaseAgent, AgentProfile, AgentRequest, AgentPlan
)


class ITAgent(BaseAgent):

    @property
    def profile(self) -> AgentProfile:
        return AgentProfile(
            agent_id="it",
            name="IT Agent",
            description=(
                "Technical support, infrastructure, "
                "cybersecurity and IT policies."
            ),
            domains=("it",),
        )

    def plan(self, request: AgentRequest) -> AgentPlan:
        return AgentPlan(
            agent_id=self.profile.agent_id,
            query=request.query,
            domains=self.profile.domains,
            top_k=request.top_k,
            document_id=request.document_id,
        )
