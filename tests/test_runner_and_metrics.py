from copy import deepcopy

import pytest

from skillstress.adapters import AgentResult, MockAdapter
from skillstress.metrics import compute_metrics
from skillstress.models import TestCase
from skillstress.runner import execute_suite


class _RaisingAdapter:
    name = "raising"

    def run(self, test_case: TestCase) -> AgentResult:
        raise RuntimeError(f"boom on {test_case.id}")


class _BadReturnAdapter:
    name = "bad_return"

    def run(self, test_case: TestCase):
        return "not an AgentResult"


def test_execute_suite_original_vs_mutated_and_preservation():
    cases = [
        TestCase(
            "fin-1",
            "Summarize financial report",
            context=["Revenue increased by 15%.", "Costs fell by 5%."],
            assertions=[{"type": "contains", "expected": "Costs fell by 5%."}],
        ),
        TestCase(
            "no-assert",
            "Calculate value",
            context=[],
            expected_invariants=["Free-text invariant only"],
        ),
    ]
    snapshots = [deepcopy(c.to_dict()) for c in cases]

    report = execute_suite(
        suite_name="Test Suite",
        test_cases=cases,
        adapter=MockAdapter(),
        operators=["noise_context", "missing_information"],
        seed=42,
    )

    # Originals never modified.
    assert [c.to_dict() for c in cases] == snapshots

    assert report["schema_version"] == "0.2.0"
    assert report["adapter"] == "mock"
    assert report["mutation_seed"] == 42
    assert report["summary"] == {
        "original_cases": 2,
        "total_mutations_generated": 4,
        "applied_mutations": 3,
        "skipped_mutations": 1,
        "executed_cases": 5,
    }
    assert len(report["skipped_mutations"]) == 1
    assert report["skipped_mutations"][0]["parent_id"] == "no-assert"
    assert report["skipped_mutations"][0]["operator"] == "missing_information"

    # fin-1: original PASS, noise_context PASS, missing_information FAIL (dropped "Costs fell by 5%.").
    by_record = {r["record_id"]: r for r in report["results"]}
    assert by_record["fin-1::original"]["evaluation"]["status"] == "PASS"
    assert by_record["fin-1::noise_context"]["evaluation"]["status"] == "PASS"
    assert by_record["fin-1::missing_information"]["evaluation"]["status"] == "FAIL"
    assert by_record["fin-1::missing_information"]["parent_id"] == "fin-1"
    assert by_record["no-assert::original"]["evaluation"]["status"] == "NOT_EVALUATED"

    metrics = report["metrics"]
    assert metrics["overall"]["passed"] == 2
    assert metrics["overall"]["failed"] == 1
    assert metrics["overall"]["execution_errors"] == 0
    assert metrics["overall"]["not_evaluated"] == 2
    assert metrics["overall"]["evaluated_count"] == 3
    assert metrics["overall"]["evaluation_pass_rate"] == pytest.approx(2 / 3, abs=1e-6)
    assert metrics["overall"]["evaluation_failure_rate"] == pytest.approx(1 / 3, abs=1e-6)

    assert metrics["original"]["passed"] == 1
    assert metrics["original"]["not_evaluated"] == 1
    assert metrics["original"]["evaluation_pass_rate"] == 1.0

    assert metrics["mutated"]["passed"] == 1
    assert metrics["mutated"]["failed"] == 1
    assert metrics["mutated"]["not_evaluated"] == 1
    assert metrics["mutated"]["evaluation_pass_rate"] == 0.5

    assert metrics["by_operator"]["noise_context"]["passed"] == 1
    assert metrics["by_operator"]["noise_context"]["not_evaluated"] == 1
    assert metrics["by_operator"]["missing_information"]["failed"] == 1
    assert metrics["by_operator"]["missing_information"]["evaluation_failure_rate"] == 1.0


def test_execute_suite_captures_adapter_exceptions_and_bad_returns():
    case = TestCase(
        "err-1",
        "Summarize report",
        assertions=[{"type": "contains", "expected": "anything"}],
    )

    exc_report = execute_suite(
        suite_name="Err Suite",
        test_cases=[case],
        adapter=_RaisingAdapter(),
        operators=["noise_context"],
    )
    assert exc_report["metrics"]["overall"]["execution_errors"] == 2
    assert exc_report["metrics"]["overall"]["evaluation_pass_rate"] is None
    assert len(exc_report["errors"]) == 2
    assert "RuntimeError: boom on err-1" in exc_report["errors"][0]["error"]

    bad_report = execute_suite(
        suite_name="Bad Suite",
        test_cases=[case],
        adapter=_BadReturnAdapter(),
        operators=["noise_context"],
    )
    assert bad_report["metrics"]["overall"]["execution_errors"] == 2
    assert "instead of AgentResult" in bad_report["errors"][0]["error"]


def test_metrics_with_zero_evaluable_cases_uses_none_rates():
    metrics = compute_metrics(
        [
            {
                "is_mutation": False,
                "operator": None,
                "agent_result": {"status": "ok"},
                "evaluation": {"status": "NOT_EVALUATED"},
            }
        ]
    )
    assert metrics["overall"]["evaluated_count"] == 0
    assert metrics["overall"]["evaluation_pass_rate"] is None
    assert metrics["overall"]["evaluation_failure_rate"] is None
    assert metrics["overall"]["passed"] == 0
    assert metrics["overall"]["not_evaluated"] == 1


def test_execute_suite_is_deterministic_except_run_metadata():
    case = TestCase(
        "det-1",
        "Summarize financial report",
        context=["Revenue +15%."],
        assertions=[{"type": "contains", "expected": "Revenue +15%."}],
    )
    r1 = execute_suite("Det", [case], MockAdapter(), seed=99)
    r2 = execute_suite("Det", [case], MockAdapter(), seed=99)

    for report in (r1, r2):
        report.pop("run_id")
        report.pop("timestamp")

    assert r1 == r2
