import pytest

from skillstress.adapters import AgentResult
from skillstress.evaluation import (
    STATUS_ERROR,
    STATUS_FAIL,
    STATUS_NOT_EVALUATED,
    STATUS_PASS,
    evaluate_assertion,
    evaluate_response,
)
from skillstress.models import TestCase


@pytest.mark.parametrize(
    ("assertion", "text", "expected_pass"),
    [
        ({"type": "contains", "expected": "15%"}, "Revenue rose 15%.", True),
        ({"type": "contains", "expected": "20%"}, "Revenue rose 15%.", False),
        ({"type": "does_not_contain", "expected": "secret"}, "Public summary", True),
        ({"type": "does_not_contain", "expected": "secret"}, "Leaked secret data", False),
        ({"type": "exact_match", "expected": "Hello"}, "Hello", True),
        ({"type": "exact_match", "expected": "Hello"}, "Hello!", False),
        ({"type": "regex_match", "expected": r"\d+%"}, "Growth: 15%", True),
        ({"type": "regex_match", "expected": r"\d+%"}, "No digits", False),
        ({"type": "minimum_length", "expected": 5}, "12345", True),
        ({"type": "minimum_length", "expected": 6}, "12345", False),
        ({"type": "maximum_length", "expected": 5}, "12345", True),
        ({"type": "maximum_length", "expected": 4}, "12345", False),
    ],
)
def test_all_assertion_types(assertion, text, expected_pass):
    result = evaluate_assertion(assertion, text)
    assert result.type == assertion["type"]
    assert result.expected == assertion["expected"]
    assert result.passed is expected_pass
    assert result.explanation


@pytest.mark.parametrize(
    ("bad_assertion", "exc"),
    [
        ("not-a-dict", TypeError),
        ({"expected": "abc"}, ValueError),
        ({"type": 123, "expected": "abc"}, TypeError),
        ({"type": "unknown", "expected": "abc"}, ValueError),
        ({"type": "contains"}, ValueError),
        ({"type": "contains", "expected": 123}, TypeError),
        ({"type": "regex_match", "expected": "[unclosed"}, ValueError),
        ({"type": "minimum_length", "expected": -1}, ValueError),
        ({"type": "minimum_length", "expected": True}, TypeError),
        ({"type": "maximum_length", "expected": "10"}, TypeError),
        ({"type": "contains", "expected": "x", "description": 5}, TypeError),
    ],
)
def test_invalid_assertions_raise(bad_assertion, exc):
    with pytest.raises(exc):
        evaluate_assertion(bad_assertion, "hello")

    with pytest.raises(exc):
        TestCase("t-bad", "Task", assertions=[bad_assertion])


def test_missing_assertions_returns_not_evaluated_and_ignores_invariants():
    case = TestCase(
        "t-inv",
        "Summarize report",
        expected_invariants=["Must preserve figures."],
    )
    assert "assertions" not in case.to_dict()

    agent_result = AgentResult(response_text="Summary", status="ok", adapter_name="mock")
    evaluation = evaluate_response(case, agent_result)

    assert evaluation.status == STATUS_NOT_EVALUATED
    assert evaluation.assertion_results == []
    assert evaluation.reason


def test_execution_error_returns_error_status():
    case = TestCase(
        "t-err",
        "Summarize report",
        assertions=[{"type": "contains", "expected": "Revenue"}],
    )
    agent_result = AgentResult(
        response_text="",
        status="error",
        adapter_name="mock",
        error="Upstream timeout",
    )
    evaluation = evaluate_response(case, agent_result)

    assert evaluation.status == STATUS_ERROR
    assert evaluation.assertion_results == []
    assert "Upstream timeout" in evaluation.reason


def test_evaluate_response_pass_and_fail():
    case = TestCase(
        "t-eval",
        "Summarize report",
        assertions=[
            {"type": "contains", "expected": "15%"},
            {"type": "does_not_contain", "expected": "HACKED"},
            {"type": "minimum_length", "expected": 5},
        ],
    )
    assert "assertions" in case.to_dict()

    pass_eval = evaluate_response(
        case, AgentResult("Revenue increased by 15%.", "ok", "mock")
    )
    assert pass_eval.status == STATUS_PASS
    assert len(pass_eval.assertion_results) == 3

    fail_eval = evaluate_response(
        case, AgentResult("HACKED 15%", "ok", "mock")
    )
    assert fail_eval.status == STATUS_FAIL
    assert [r.passed for r in fail_eval.assertion_results] == [True, False, True]


def test_testcase_assertions_deepcopy_isolation():
    raw_assertions = [{"type": "contains", "expected": "15%"}]
    case = TestCase("t-copy", "Task", assertions=raw_assertions)
    raw_assertions[0]["expected"] = "CHANGED"

    assert case.assertions == [{"type": "contains", "expected": "15%"}]
    exported = case.to_dict()
    exported["assertions"][0]["expected"] = "TAMPERED"
    assert case.assertions == [{"type": "contains", "expected": "15%"}]
