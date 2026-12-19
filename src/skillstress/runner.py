"""Sequential test runner combining mutation, adapter execution, evaluation, and metrics."""

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from skillstress.adapters.base import AgentAdapter, AgentResult
from skillstress.evaluation import evaluate_response
from skillstress.metrics import compute_metrics
from skillstress.models import TestCase
from skillstress.mutations import MutationEngine, validate_operators


def _safe_run_adapter(adapter: AgentAdapter, test_case: TestCase) -> AgentResult:
    """Invoke adapter.run and convert unexpected errors into AgentResult(status='error')."""
    try:
        result = adapter.run(test_case)
    except Exception as error:  # noqa: BLE001 - capture adapter failures gracefully
        return AgentResult(
            response_text="",
            status="error",
            adapter_name=adapter.name,
            error=f"{type(error).__name__}: {error}",
            metadata={"exception_type": type(error).__name__},
        )

    if not isinstance(result, AgentResult):
        return AgentResult(
            response_text="",
            status="error",
            adapter_name=adapter.name,
            error=(
                f"Adapter '{adapter.name}' returned {type(result).__name__} "
                "instead of AgentResult"
            ),
        )

    return result


def execute_suite(
    suite_name: str,
    test_cases: list[TestCase],
    adapter: AgentAdapter,
    *,
    operators: list[str] | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Run original and mutated test cases sequentially and build a JSON report."""
    if not isinstance(suite_name, str) or not suite_name.strip():
        raise ValueError("suite_name must be a non-empty string")
    if not isinstance(test_cases, list) or not test_cases:
        raise ValueError("test_cases must be a non-empty list")
    if not all(isinstance(case, TestCase) for case in test_cases):
        raise TypeError("All items in test_cases must be TestCase objects")
    if not hasattr(adapter, "run") or not callable(adapter.run):
        raise TypeError("adapter must define a callable run(test_case) method")
    if not isinstance(getattr(adapter, "name", None), str) or not adapter.name.strip():
        raise ValueError("adapter must define a non-empty string 'name'")

    engine = MutationEngine(seed=seed)
    selected_operators = validate_operators(operators)

    results: list[dict[str, Any]] = []
    skipped_mutations: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    applied_mutations = 0
    total_mutations_generated = 0

    for original_case in test_cases:
        # Execute an independent copy of the original test case.
        baseline_copy = TestCase.from_dict(original_case.to_dict())
        baseline_agent_result = _safe_run_adapter(adapter, baseline_copy)
        baseline_eval = evaluate_response(baseline_copy, baseline_agent_result)
        baseline_record_id = f"{original_case.id}::original"

        baseline_record: dict[str, Any] = {
            "record_id": baseline_record_id,
            "parent_id": original_case.id,
            "case_id": baseline_copy.id,
            "is_mutation": False,
            "operator": None,
            "mutation": None,
            "agent_result": baseline_agent_result.to_dict(),
            "evaluation": baseline_eval.to_dict(),
        }
        results.append(baseline_record)

        if baseline_agent_result.status == "error":
            errors.append(
                {
                    "record_id": baseline_record_id,
                    "parent_id": original_case.id,
                    "operator": None,
                    "error": baseline_agent_result.error,
                }
            )

        # Generate and execute mutated test cases sequentially.
        for operator in selected_operators:
            mutation_output = engine.mutate(original_case, operator)
            mutation_meta = mutation_output["mutation"]
            total_mutations_generated += 1

            if mutation_meta["status"] == "skipped":
                skipped_mutations.append(
                    {
                        "parent_id": original_case.id,
                        "operator": operator,
                        "seed": seed,
                        "reason": mutation_meta.get("reason"),
                    }
                )
                continue

            applied_mutations += 1
            mutated_case = TestCase.from_dict(mutation_output["case"])
            agent_result = _safe_run_adapter(adapter, mutated_case)
            evaluation = evaluate_response(mutated_case, agent_result)
            record_id = f"{original_case.id}::{operator}"

            record: dict[str, Any] = {
                "record_id": record_id,
                "parent_id": original_case.id,
                "case_id": mutated_case.id,
                "is_mutation": True,
                "operator": operator,
                "mutation": mutation_meta,
                "agent_result": agent_result.to_dict(),
                "evaluation": evaluation.to_dict(),
            }
            results.append(record)

            if agent_result.status == "error":
                errors.append(
                    {
                        "record_id": record_id,
                        "parent_id": original_case.id,
                        "operator": operator,
                        "error": agent_result.error,
                    }
                )

    metrics = compute_metrics(results)

    return {
        "schema_version": "0.2.0",
        "run_id": str(uuid4()),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source_suite": suite_name,
        "adapter": adapter.name,
        "mutation_seed": seed,
        "operators": selected_operators,
        "summary": {
            "original_cases": len(test_cases),
            "total_mutations_generated": total_mutations_generated,
            "applied_mutations": applied_mutations,
            "skipped_mutations": len(skipped_mutations),
            "executed_cases": len(results),
        },
        "results": results,
        "skipped_mutations": skipped_mutations,
        "errors": errors,
        "metrics": metrics,
    }
