"""Base adapter protocol and standardized execution result model."""

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from skillstress.models import TestCase

VALID_RESULT_STATUSES = frozenset({"ok", "error"})


@dataclass
class AgentResult:
    """Standardized response returned by any SkillStress agent adapter."""

    response_text: str
    status: str
    adapter_name: str
    error: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.response_text, str):
            raise TypeError("response_text must be a string")

        if not isinstance(self.status, str) or self.status not in VALID_RESULT_STATUSES:
            raise ValueError(
                f"status must be one of {sorted(VALID_RESULT_STATUSES)}, got {self.status!r}"
            )

        if not isinstance(self.adapter_name, str) or not self.adapter_name.strip():
            raise ValueError("adapter_name must be a non-empty string")

        if self.error is not None and not isinstance(self.error, str):
            raise TypeError("error must be a string or None")

        if self.status == "error" and (self.error is None or not self.error.strip()):
            raise ValueError("error message is required when status is 'error'")

        if not isinstance(self.metadata, dict):
            raise TypeError("metadata must be a dictionary")

        self.metadata = deepcopy(self.metadata)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-ready dictionary representation of the result."""
        return {
            "response_text": self.response_text,
            "status": self.status,
            "adapter_name": self.adapter_name,
            "error": self.error,
            "metadata": deepcopy(self.metadata),
        }


@runtime_checkable
class AgentAdapter(Protocol):
    """Protocol implemented by all SkillStress agent execution adapters."""

    name: str

    def run(self, test_case: TestCase) -> AgentResult:
        """Execute a single TestCase and return a standardized AgentResult."""
        ...
