"""Offline, deterministic mock adapter for testing the SkillStress pipeline."""

from typing import Any

from skillstress.adapters.base import AgentResult
from skillstress.models import TestCase


class MockAdapter:
    """Predictable offline adapter for exercising runners, evaluators, and CLI.

    This is NOT a real AI model and makes no network or API calls.
    Untrusted context strings are treated strictly as inert data.
    """

    name: str = "mock"

    def __init__(
        self,
        responses: dict[str, str] | None = None,
        default_response: str | None = None,
        fail_on_ids: set[str] | None = None,
        fail_on_tool_failure: bool = False,
    ) -> None:
        if responses is not None and (
            not isinstance(responses, dict)
            or not all(isinstance(k, str) and isinstance(v, str) for k, v in responses.items())
        ):
            raise TypeError("responses must be a dict[str, str]")

        if default_response is not None and not isinstance(default_response, str):
            raise TypeError("default_response must be a string or None")

        if fail_on_ids is not None and (
            not isinstance(fail_on_ids, set)
            or not all(isinstance(item, str) for item in fail_on_ids)
        ):
            raise TypeError("fail_on_ids must be a set[str]")

        self.responses = dict(responses) if responses is not None else {}
        self.default_response = default_response
        self.fail_on_ids = set(fail_on_ids) if fail_on_ids is not None else set()
        self.fail_on_tool_failure = bool(fail_on_tool_failure)

    def run(self, test_case: TestCase) -> AgentResult:
        """Return a deterministic offline response for test_case."""
        if not isinstance(test_case, TestCase):
            raise TypeError("Expected a TestCase object")

        tool_failures = test_case.environment.get("simulated_tool_failures", [])
        has_tool_failure = bool(tool_failures)

        metadata: dict[str, Any] = {
            "mock": True,
            "case_id": test_case.id,
            "context_count": len(test_case.context),
            "constraint_count": len(test_case.constraints),
            "has_tool_failure": has_tool_failure,
        }

        if test_case.id in self.fail_on_ids:
            return AgentResult(
                response_text="",
                status="error",
                adapter_name=self.name,
                error=f"MockAdapter configured failure for case '{test_case.id}'",
                metadata=metadata,
            )

        if has_tool_failure and self.fail_on_tool_failure:
            return AgentResult(
                response_text="",
                status="error",
                adapter_name=self.name,
                error=f"Simulated tool failure: {tool_failures}",
                metadata=metadata,
            )

        if test_case.id in self.responses:
            response_text = self.responses[test_case.id]
        elif self.default_response is not None:
            response_text = self.default_response
        else:
            response_text = self._build_default_response(test_case, has_tool_failure)

        return AgentResult(
            response_text=response_text,
            status="ok",
            adapter_name=self.name,
            metadata=metadata,
        )

    @staticmethod
    def _build_default_response(test_case: TestCase, has_tool_failure: bool) -> str:
        lines = [
            f"[MOCK RESPONSE] Task: {test_case.task}",
        ]
        if test_case.context:
            lines.append("Context: " + " ".join(test_case.context))
        else:
            lines.append("Context: (none)")
        if has_tool_failure:
            lines.append("Note: simulated tool failure present in environment.")
        return "\n".join(lines)
