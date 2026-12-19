"""Data models for SkillStress test cases."""

from copy import deepcopy
import math
import re
from typing import Any

SUPPORTED_ASSERTION_TYPES = (
    "contains",
    "does_not_contain",
    "exact_match",
    "regex_match",
    "minimum_length",
    "maximum_length",
)

_STRING_ASSERTION_TYPES = frozenset(
    {"contains", "does_not_contain", "exact_match", "regex_match"}
)
_LENGTH_ASSERTION_TYPES = frozenset({"minimum_length", "maximum_length"})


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


def validate_assertion(assertion: Any, index: int | None = None) -> dict[str, Any]:
    """Validate a single structured assertion dictionary and return a copy."""
    prefix = f"assertions[{index}]" if index is not None else "assertion"

    if not isinstance(assertion, dict):
        raise TypeError(f"{prefix} must be a dictionary")

    if "type" not in assertion:
        raise ValueError(f"{prefix} missing required field: type")
    assertion_type = assertion["type"]
    if not isinstance(assertion_type, str):
        raise TypeError(f"{prefix}.type must be a string")
    if assertion_type not in SUPPORTED_ASSERTION_TYPES:
        raise ValueError(
            f"{prefix}.type '{assertion_type}' is not supported "
            f"(choose from {', '.join(SUPPORTED_ASSERTION_TYPES)})"
        )

    if "expected" not in assertion:
        raise ValueError(f"{prefix} missing required field: expected")
    expected = assertion["expected"]

    if assertion_type in _STRING_ASSERTION_TYPES:
        if not isinstance(expected, str):
            raise TypeError(
                f"{prefix}.expected must be a string for '{assertion_type}'"
            )
        if assertion_type == "regex_match":
            try:
                re.compile(expected)
            except re.error as error:
                raise ValueError(
                    f"{prefix}.expected is not a valid regex: {error}"
                ) from error
    elif assertion_type in _LENGTH_ASSERTION_TYPES:
        if isinstance(expected, bool) or not isinstance(expected, int):
            raise TypeError(
                f"{prefix}.expected must be an integer for '{assertion_type}'"
            )
        if expected < 0:
            raise ValueError(
                f"{prefix}.expected must be non-negative for '{assertion_type}'"
            )

    normalized: dict[str, Any] = {
        "type": assertion_type,
        "expected": expected,
    }

    if "description" in assertion and assertion["description"] is not None:
        if not isinstance(assertion["description"], str):
            raise TypeError(f"{prefix}.description must be a string")
        normalized["description"] = assertion["description"]

    return normalized


def validate_assertions(assertions: Any) -> list[dict[str, Any]]:
    """Validate a list of structured assertion dictionaries."""
    if not isinstance(assertions, list):
        raise TypeError("assertions must be a list")
    return [
        validate_assertion(item, index=index)
        for index, item in enumerate(assertions)
    ]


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
        assertions: list[dict[str, Any]] | None = None,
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

        # Validate optional structured assertions (never inferred from expected_invariants)
        validated_assertions = (
            validate_assertions(assertions) if assertions is not None else []
        )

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
        self.assertions = deepcopy(validated_assertions)

    def to_dict(self) -> dict[str, Any]:
        """Return a deep-copied dictionary representation of the test case.

        Omits ``assertions`` when empty to preserve v0.1.0 serialized format.
        """
        data: dict[str, Any] = {
            "id": self.id,
            "task": self.task,
            "context": deepcopy(self.context),
            "constraints": deepcopy(self.constraints),
            "expected_invariants": deepcopy(self.expected_invariants),
            "environment": deepcopy(self.environment),
        }
        if self.assertions:
            data["assertions"] = deepcopy(self.assertions)
        return data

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
            assertions=data.get("assertions"),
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
            and self.assertions == other.assertions
        )

    def __repr__(self) -> str:
        return (
            f"TestCase(id={self.id!r}, task={self.task!r}, "
            f"context={self.context!r}, constraints={self.constraints!r}, "
            f"expected_invariants={self.expected_invariants!r}, "
            f"environment={self.environment!r}, "
            f"assertions={self.assertions!r})"
        )
