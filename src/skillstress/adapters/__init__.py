"""Agent execution adapters for SkillStress."""

from skillstress.adapters.base import AgentAdapter, AgentResult
from skillstress.adapters.mock import MockAdapter

__all__ = [
    "AgentAdapter",
    "AgentResult",
    "MockAdapter",
]
