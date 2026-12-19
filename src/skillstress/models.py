"""Data models for SkillStress test cases."""

from copy import deepcopy
import math
from typing import Any


def _validate_json_value(value: Any, path: str = "environment") -> None:
    """Validate that a value contains only standard JSON-compatible types."""
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{path} cannot contain non-finite float values")
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _validate_json_value(item, f"{path}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError(f"{path} keys must be strings")
            _validate_json_value(item, f"{path}.{key}")
        return
    raise TypeError(
        f"{path} contains non-JSON-serializable value of type {type(value).__name__}"
    )


class TestCase:
    """Represents a single structured AI agent skill test case."""

    __test__ = False

    def __init__(
        self,
        id: str,
        task: str,
        context: list[str] | None = None,
        constraints: list[str] | None = None,
        expected_invariants: list[str] | None = None,
        environment: dict[str, Any] | None = None,
    ) -> None:
        # Validate required fields
        if not isinstance(id, str):
            raise TypeError("ID must be a string")

        if not id.strip():
            raise ValueError("ID cannot be empty")

        if not isinstance(task, str):
            raise TypeError("Task must be a string")

        if not task.strip():
            raise ValueError("Task cannot be empty")

        # Validate optional lists
        optional_lists = {
            "context": context,
            "constraints": constraints,
            "expected_invariants": expected_invariants,
        }

        for field_name, values in optional_lists.items():
            if values is not None and not isinstance(values, list):
                raise TypeError(f"{field_name} must be a list")

            if values is not None and not all(isinstance(item, str) for item in values):
                raise TypeError(f"{field_name} must contain only strings")

        # Validate environment
        if environment is not None:
            if not isinstance(environment, dict):
                raise TypeError("Environment must be a dictionary")
            _validate_json_value(environment, "environment")

        # Store independent deep copies so callers cannot mutate internal state
        self.id = id
        self.task = task
        self.context = deepcopy(context) if context is not None else []
        self.constraints = deepcopy(constraints) if constraints is not None else []
        self.expected_invariants = (
            deepcopy(expected_invariants)
            if expected_invariants is not None
            else []
        )
        self.environment = deepcopy(environment) if environment is not None else {}

    def to_dict(self) -> dict[str, Any]:
        """Return a deep-copied dictionary representation of the test case."""
        return {
            "id": self.id,
            "task": self.task,
            "context": deepcopy(self.context),
            "constraints": deepcopy(self.constraints),
            "expected_invariants": deepcopy(self.expected_invariants),
            "environment": deepcopy(self.environment),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TestCase":
        """Construct and validate a TestCase from a dictionary."""
        if not isinstance(data, dict):
            raise TypeError("Test case data must be a dictionary")

        for field in ("id", "task"):
            if field not in data:
                raise ValueError(f"Missing required field: {field}")

        return cls(
            id=data["id"],
            task=data["task"],
            context=data.get("context"),
            constraints=data.get("constraints"),
            expected_invariants=data.get("expected_invariants"),
            environment=data.get("environment"),
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, TestCase):
            return NotImplemented
        return (
            self.id == other.id
            and self.task == other.task
            and self.context == other.context
            and self.constraints == other.constraints
            and self.expected_invariants == other.expected_invariants
            and self.environment == other.environment
        )

    def __repr__(self) -> str:
        return (
            f"TestCase(id={self.id!r}, task={self.task!r}, "
            f"context={self.context!r}, constraints={self.constraints!r}, "
            f"expected_invariants={self.expected_invariants!r}, "
            f"environment={self.environment!r})"
        )
