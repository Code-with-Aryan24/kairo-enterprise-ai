
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class AgentProfile:
    """Identity and functional responsibility of an agent."""

    agent_id: str
    name: str
    description: str
    domains: tuple[str, ...]


@dataclass(frozen=True)
class AgentRequest:
    """Input provided to an agent by the orchestrator."""

    query: str
    top_k: int = 3
    document_id: str | None = None


@dataclass(frozen=True)
class AgentPlan:
    """Knowledge retrieval plan produced by an agent."""

    agent_id: str
    query: str
    domains: tuple[str, ...]
    top_k: int
    document_id: str | None = None


class BaseAgent(ABC):
    """Common contract for all KAIRO intelligence agents."""

    @property
    @abstractmethod
    def profile(self) -> AgentProfile:
        """Return the agent's identity and responsibilities."""
        raise NotImplementedError

    @abstractmethod
    def plan(self, request: AgentRequest) -> AgentPlan:
        """Prepare a domain-specific knowledge retrieval plan."""
        raise NotImplementedError
