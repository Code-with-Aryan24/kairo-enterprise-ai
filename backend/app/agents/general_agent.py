
from app.agents.base_agent import (
    BaseAgent, AgentProfile, AgentRequest, AgentPlan
)


class GeneralAgent(BaseAgent):

    @property
    def profile(self) -> AgentProfile:
        return AgentProfile(
            agent_id="general",
            name="General Agent",
            description=(
                "General enterprise knowledge and "
                "fallback for uncertain routing decisions."
            ),
            domains=(),
        )

    def plan(self, request: AgentRequest) -> AgentPlan:
        return AgentPlan(
            agent_id=self.profile.agent_id,
            query=request.query,
            domains=self.profile.domains,
            top_k=request.top_k,
            document_id=request.document_id,
        )
