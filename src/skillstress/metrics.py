"""Execution and evaluation metrics for SkillStress reports."""

from typing import Any

from skillstress.evaluation import (
    STATUS_ERROR,
    STATUS_FAIL,
    STATUS_NOT_EVALUATED,
    STATUS_PASS,
)


def _compute_group_metrics(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute exact counts and pass/fail rates for a list of execution records."""
    total = len(records)
    pass_count = 0
    fail_count = 0
    error_count = 0
    not_evaluated_count = 0
    successful_executions = 0

    for record in records:
        if record["agent_result"]["status"] == "ok":
            successful_executions += 1

        eval_status = record["evaluation"]["status"]
        if eval_status == STATUS_PASS:
            pass_count += 1
        elif eval_status == STATUS_FAIL:
            fail_count += 1
        elif eval_status == STATUS_ERROR:
            error_count += 1
        elif eval_status == STATUS_NOT_EVALUATED:
            not_evaluated_count += 1
        else:
            raise ValueError(f"Unknown evaluation status: {eval_status!r}")

    evaluated_count = pass_count + fail_count

    return {
        "total_executions": total,
        "successful_executions": successful_executions,
        "passed": pass_count,
        "failed": fail_count,
        "execution_errors": error_count,
        "not_evaluated": not_evaluated_count,
        "evaluated_count": evaluated_count,
        "evaluation_pass_rate": (
            round(pass_count / evaluated_count, 6) if evaluated_count > 0 else None
        ),
        "evaluation_failure_rate": (
            round(fail_count / evaluated_count, 6) if evaluated_count > 0 else None
        ),
    }


def compute_metrics(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute overall, original-vs-mutated, and per-operator metrics.

    Rates use ``evaluated_count = passed + failed`` as their denominator and are
    ``None`` when no executions were evaluable. ``NOT_EVALUATED`` and ``ERROR``
    results are never counted as passing.
    """
    if not isinstance(records, list):
        raise TypeError("records must be a list")

    original_records = [r for r in records if not r["is_mutation"]]
    mutated_records = [r for r in records if r["is_mutation"]]

    operator_buckets: dict[str, list[dict[str, Any]]] = {}
    for record in mutated_records:
        operator = record["operator"]
        operator_buckets.setdefault(operator, []).append(record)

    return {
        "denominator_definition": (
            "evaluation_pass_rate and evaluation_failure_rate divide by "
            "evaluated_count (passed + failed); ERROR and NOT_EVALUATED "
            "executions are excluded from the denominator and are None when "
            "evaluated_count is 0."
        ),
        "overall": _compute_group_metrics(records),
        "original": _compute_group_metrics(original_records),
        "mutated": _compute_group_metrics(mutated_records),
        "by_operator": {
            operator: _compute_group_metrics(group)
            for operator, group in sorted(operator_buckets.items())
        },
    }
