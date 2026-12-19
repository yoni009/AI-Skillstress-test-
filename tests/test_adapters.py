import pytest

from skillstress.adapters import AgentAdapter, AgentResult, MockAdapter
from skillstress.models import TestCase


def test_mock_adapter_implements_protocol():
    adapter = MockAdapter()
    assert isinstance(adapter, AgentAdapter)
    assert adapter.name == "mock"


def test_agent_result_validation_and_deepcopy():
    meta = {"nested": [1, 2]}
    result = AgentResult(
        response_text="ok response",
        status="ok",
        adapter_name="mock",
        metadata=meta,
    )
    meta["nested"].append(3)
    assert result.metadata == {"nested": [1, 2]}

    exported = result.to_dict()
    exported["metadata"]["nested"].append(4)
    assert result.metadata == {"nested": [1, 2]}


@pytest.mark.parametrize(
    ("kwargs", "exc"),
    [
        ({"response_text": 123, "status": "ok", "adapter_name": "mock"}, TypeError),
        ({"response_text": "", "status": "invalid", "adapter_name": "mock"}, ValueError),
        ({"response_text": "", "status": "ok", "adapter_name": "  "}, ValueError),
        ({"response_text": "", "status": "error", "adapter_name": "mock"}, ValueError),
        (
            {
                "response_text": "",
                "status": "error",
                "adapter_name": "mock",
                "error": "   ",
            },
            ValueError,
        ),
        (
            {
                "response_text": "",
                "status": "ok",
                "adapter_name": "mock",
                "metadata": ["not", "a", "dict"],
            },
            TypeError,
        ),
    ],
)
def test_agent_result_rejects_invalid_inputs(kwargs, exc):
    with pytest.raises(exc):
        AgentResult(**kwargs)


def test_mock_adapter_default_canned_and_deterministic():
    case = TestCase("c-1", "Summarize report", context=["Revenue +15%"])
    adapter = MockAdapter()

    first = adapter.run(case)
    second = adapter.run(case)
    assert first == second
    assert first.status == "ok"
    assert "[MOCK RESPONSE]" in first.response_text
    assert "Revenue +15%" in first.response_text
    assert first.metadata["mock"] is True

    canned = MockAdapter(responses={"c-1": "Fixed answer"})
    assert canned.run(case).response_text == "Fixed answer"

    defaulted = MockAdapter(default_response="Fallback")
    assert defaulted.run(case).response_text == "Fallback"


def test_mock_adapter_handles_failure_and_tool_failure_modes():
    case = TestCase(
        "c-err",
        "Check status",
        environment={"simulated_tool_failures": ["simulated_tool_call"]},
    )

    fail_id_adapter = MockAdapter(fail_on_ids={"c-err"})
    res_id = fail_id_adapter.run(case)
    assert res_id.status == "error"
    assert "c-err" in res_id.error

    tool_fail_error = MockAdapter(fail_on_tool_failure=True)
    res_tool_err = tool_fail_error.run(case)
    assert res_tool_err.status == "error"
    assert "Simulated tool failure" in res_tool_err.error

    tool_fail_note = MockAdapter(fail_on_tool_failure=False)
    res_tool_ok = tool_fail_note.run(case)
    assert res_tool_ok.status == "ok"
    assert "simulated tool failure" in res_tool_ok.response_text.lower()


def test_mock_adapter_rejects_non_testcase_and_bad_config():
    with pytest.raises(TypeError):
        MockAdapter().run({"id": "x"})

    with pytest.raises(TypeError):
        MockAdapter(responses={"a": 1})

    with pytest.raises(TypeError):
        MockAdapter(fail_on_ids=["a"])
