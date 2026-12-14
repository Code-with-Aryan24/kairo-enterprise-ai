
from app.agents.base_agent import BaseAgent, AgentProfile


class AgentRegistry:
    """Central registry of available KAIRO agents."""

    def __init__(self):
        self._agents: dict[str, BaseAgent] = {}

    def register(self, agent: BaseAgent) -> None:
        if not isinstance(agent, BaseAgent):
            raise TypeError("Agent must implement BaseAgent.")

        agent_id = agent.profile.agent_id

        if not agent_id or agent_id != agent_id.strip():
            raise ValueError("Invalid agent ID.")

        if agent_id in self._agents:
            raise ValueError(
                f"Agent '{agent_id}' is already registered."
            )

        self._agents[agent_id] = agent

    def get(self, agent_id: str) -> BaseAgent:
        if agent_id not in self._agents:
            raise KeyError(
                f"Agent '{agent_id}' is not registered."
            )

        return self._agents[agent_id]

    def list_agents(self) -> list[AgentProfile]:
        return [
            agent.profile
            for agent in self._agents.values()
        ]

    def has_agent(self, agent_id: str) -> bool:
        return agent_id in self._agents

    def __len__(self) -> int:
        return len(self._agents)
