"""Deterministic assertion evaluation engine for SkillStress."""

from dataclasses import dataclass, field
import re
from typing import Any

from skillstress.adapters.base import AgentResult
from skillstress.models import (
    SUPPORTED_ASSERTION_TYPES,
    TestCase,
    validate_assertion,
    validate_assertions,
)

STATUS_PASS = "PASS"
STATUS_FAIL = "FAIL"
STATUS_ERROR = "ERROR"
STATUS_NOT_EVALUATED = "NOT_EVALUATED"

__all__ = [
    "SUPPORTED_ASSERTION_TYPES",
    "STATUS_PASS",
    "STATUS_FAIL",
    "STATUS_ERROR",
    "STATUS_NOT_EVALUATED",
    "AssertionResult",
    "EvaluationResult",
    "evaluate_assertion",
    "evaluate_response",
    "validate_assertion",
    "validate_assertions",
]


@dataclass
class AssertionResult:
    """Outcome of evaluating a single structured assertion."""

    type: str
    expected: str | int
    passed: bool
    explanation: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "expected": self.expected,
            "passed": self.passed,
            "explanation": self.explanation,
        }


@dataclass
class EvaluationResult:
    """Outcome of evaluating an AgentResult against a TestCase's assertions."""

    status: str
    assertion_results: list[AssertionResult] = field(default_factory=list)
    reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "status": self.status,
            "assertion_results": [item.to_dict() for item in self.assertion_results],
        }
        if self.reason is not None:
            data["reason"] = self.reason
        return data


def evaluate_assertion(assertion: dict[str, Any], response_text: str) -> AssertionResult:
    """Evaluate one validated assertion against response_text."""
    if not isinstance(response_text, str):
        raise TypeError("response_text must be a string")

    spec = validate_assertion(assertion)
    assertion_type = spec["type"]
    expected = spec["expected"]

    if assertion_type == "contains":
        passed = expected in response_text
        explanation = (
            f"Response contains {expected!r}."
            if passed
            else f"Response does not contain {expected!r}."
        )
    elif assertion_type == "does_not_contain":
        passed = expected not in response_text
        explanation = (
            f"Response does not contain forbidden text {expected!r}."
            if passed
            else f"Response unexpectedly contains forbidden text {expected!r}."
        )
    elif assertion_type == "exact_match":
        passed = response_text == expected
        explanation = (
            "Response matches expected text exactly."
            if passed
            else f"Response {response_text!r} does not equal expected {expected!r}."
        )
    elif assertion_type == "regex_match":
        passed = re.search(expected, response_text) is not None
        explanation = (
            f"Response matches pattern {expected!r}."
            if passed
            else f"Response does not match pattern {expected!r}."
        )
    elif assertion_type == "minimum_length":
        actual = len(response_text)
        passed = actual >= expected
        explanation = (
            f"Response length ({actual}) meets minimum length ({expected})."
            if passed
            else f"Response length ({actual}) is below minimum length ({expected})."
        )
    elif assertion_type == "maximum_length":
        actual = len(response_text)
        passed = actual <= expected
        explanation = (
            f"Response length ({actual}) is within maximum length ({expected})."
            if passed
            else f"Response length ({actual}) exceeds maximum length ({expected})."
        )
    else:  # pragma: no cover - guarded by validate_assertion
        raise ValueError(f"Unsupported assertion type: {assertion_type!r}")

    return AssertionResult(
        type=assertion_type,
        expected=expected,
        passed=passed,
        explanation=explanation,
    )


def evaluate_response(test_case: TestCase, result: AgentResult) -> EvaluationResult:
    """Evaluate an AgentResult against a TestCase's machine-readable assertions.

    Free-text ``expected_invariants`` are intentionally NOT treated as assertions.
    Cases with no assertions return ``NOT_EVALUATED``.
    """
    if not isinstance(test_case, TestCase):
        raise TypeError("Expected a TestCase object")
    if not isinstance(result, AgentResult):
        raise TypeError("Expected an AgentResult object")

    if result.status != "ok":
        return EvaluationResult(
            status=STATUS_ERROR,
            assertion_results=[],
            reason=result.error or "Execution failed with an unknown error",
        )

    if not test_case.assertions:
        return EvaluationResult(
            status=STATUS_NOT_EVALUATED,
            assertion_results=[],
            reason="Test case has no machine-readable assertions",
        )

    assertion_results = [
        evaluate_assertion(assertion, result.response_text)
        for assertion in test_case.assertions
    ]
    all_passed = all(item.passed for item in assertion_results)

    return EvaluationResult(
        status=STATUS_PASS if all_passed else STATUS_FAIL,
        assertion_results=assertion_results,
    )
