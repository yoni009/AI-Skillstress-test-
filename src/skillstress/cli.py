"""Command-line interface for SkillStress."""

import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys
from typing import Any

from skillstress.adapters import AgentAdapter, MockAdapter
from skillstress.models import TestCase
from skillstress.mutations import MutationEngine, validate_operators
from skillstress.runner import execute_suite

ADAPTER_REGISTRY: dict[str, type[MockAdapter]] = {
    "mock": MockAdapter,
}

DEFAULT_SAMPLE_SUITE: dict[str, Any] = {
    "name": "SkillStress Sample Suite",
    "cases": [
        {
            "id": "summary-001",
            "task": "Summarize the annual financial report.",
            "context": [
                "Revenue increased by 15%.",
                "Operating costs decreased by 5%.",
            ],
            "constraints": [
                "Use concise language.",
                "Do not invent financial figures.",
            ],
            "expected_invariants": [
                "The summary must preserve the original figures.",
                "The summary must not invent information.",
            ],
            "environment": {},
        },
        {
            "id": "analysis-001",
            "task": "Analyze the company's quarterly performance.",
            "context": [
                "The company earned 2 million dollars.",
                "The company had 500,000 dollars in expenses.",
            ],
            "constraints": [
                "Use the supplied figures only.",
            ],
            "expected_invariants": [
                "Calculations must be accurate.",
            ],
            "environment": {},
        },
    ],
}


def _reject_json_constant(token: str) -> None:
    raise ValueError(f"Invalid JSON constant: {token}")


def _validate_output_path(input_file: Path, output_file: Path) -> None:
    """Prevent writing output to a directory or overwriting the input suite."""
    if output_file.exists() and output_file.is_dir():
        raise ValueError(f"Output path is a directory: {output_file}")

    if output_file.resolve() == input_file.resolve():
        raise ValueError("Output path must be different from the input suite path")


def _write_json(output_file: Path, payload: dict[str, Any]) -> None:
    """Create parent directories and write strict UTF-8 JSON with trailing newline."""
    output_file.parent.mkdir(parents=True, exist_ok=True)
    with output_file.open("w", encoding="utf-8") as file:
        json.dump(payload, file, indent=4, ensure_ascii=False, allow_nan=False)
        file.write("\n")


def _validate_and_parse_suite(file_path: str) -> tuple[dict[str, Any], list[TestCase]]:
    """Load, validate, and parse a JSON test suite file."""
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"Suite not found: {path}")

    if not path.is_file():
        raise ValueError(f"Suite path is not a file: {path}")

    try:
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file, parse_constant=_reject_json_constant)
    except UnicodeDecodeError as error:
        raise ValueError(f"Suite file must be valid UTF-8: {path}") from error

    if not isinstance(data, dict):
        raise ValueError("Suite must contain a JSON object")

    if "name" in data:
        if not isinstance(data["name"], str) or not data["name"].strip():
            raise ValueError("Suite 'name' must be a non-empty string")

    if not isinstance(data.get("cases"), list):
        raise ValueError("Suite must contain a list called 'cases'")

    if not data["cases"]:
        raise ValueError("Suite must contain at least one test case")

    parsed_cases: list[TestCase] = []
    seen_ids: set[str] = set()

    for index, case_data in enumerate(data["cases"]):
        try:
            case = TestCase.from_dict(case_data)
        except (TypeError, ValueError, KeyError) as error:
            raise ValueError(
                f"Invalid test case at index {index}: {error}"
            ) from error

        if case.id in seen_ids:
            raise ValueError(
                f"Duplicate test case ID at index {index}: {case.id!r}"
            )
        seen_ids.add(case.id)
        parsed_cases.append(case)

    return data, parsed_cases


def create_sample_suite(directory: str, force: bool = False) -> Path:
    """Create a sample JSON test suite in the target directory."""
    output_directory = Path(directory)

    if output_directory.exists() and not output_directory.is_dir():
        raise ValueError(f"Target path is not a directory: {output_directory}")

    output_directory.mkdir(parents=True, exist_ok=True)
    output_file = output_directory / "sample_suite.json"

    if output_file.exists() and not force:
        raise FileExistsError(
            f"Sample suite already exists: {output_file} (use --force to overwrite)"
        )

    _write_json(output_file, deepcopy(DEFAULT_SAMPLE_SUITE))
    print(f"Sample suite created: {output_file}")
    return output_file


def load_suite(file_path: str) -> dict[str, Any]:
    """Load and validate a JSON test suite dictionary."""
    data, _ = _validate_and_parse_suite(file_path)
    return data


def mutate_suite(
    suite_path: str,
    output_path: str,
    operators: list[str] | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Load a suite, apply selected mutation operators, and export JSON output."""
    engine = MutationEngine(seed=seed)
    selected_operators = validate_operators(operators)

    suite, test_cases = _validate_and_parse_suite(suite_path)
    output_file = Path(output_path)
    _validate_output_path(Path(suite_path), output_file)

    results = []
    for original_case in test_cases:
        for operator in selected_operators:
            results.append(engine.mutate(original_case, operator))

    applied = sum(result["mutation"]["status"] == "applied" for result in results)
    skipped = len(results) - applied

    output = {
        "source_suite": suite.get("name", "Unnamed Suite"),
        "mutation_seed": seed,
        "operators": selected_operators,
        "summary": {
            "original_cases": len(test_cases),
            "total_mutations": len(results),
            "applied": applied,
            "skipped": skipped,
        },
        "mutations": results,
    }

    _write_json(output_file, output)

    print("\nSkillStress Mutation Report")
    print("---------------------------")
    print(f"Original cases: {len(test_cases)}")
    print(f"Mutations generated: {len(results)}")
    print(f"Applied: {applied}")
    print(f"Skipped: {skipped}")
    print(f"\nOutput saved to: {output_file}")

    return output


def create_adapter(adapter_name: str) -> AgentAdapter:
    """Instantiate a registered adapter by name."""
    if adapter_name not in ADAPTER_REGISTRY:
        raise ValueError(
            f"Unknown adapter: {adapter_name} "
            f"(choose from {', '.join(sorted(ADAPTER_REGISTRY))})"
        )
    return ADAPTER_REGISTRY[adapter_name]()


def run_suite(
    suite_path: str,
    output_path: str,
    adapter_name: str = "mock",
    operators: list[str] | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Load a suite, run original and mutated cases via an adapter, and save a report."""
    adapter = create_adapter(adapter_name)
    selected_operators = validate_operators(operators)
    suite, test_cases = _validate_and_parse_suite(suite_path)

    output_file = Path(output_path)
    _validate_output_path(Path(suite_path), output_file)

    report = execute_suite(
        suite_name=suite.get("name", "Unnamed Suite"),
        test_cases=test_cases,
        adapter=adapter,
        operators=selected_operators,
        seed=seed,
    )

    _write_json(output_file, report)

    overall = report["metrics"]["overall"]
    pass_rate = overall["evaluation_pass_rate"]
    pass_rate_display = f"{pass_rate:.1%}" if pass_rate is not None else "N/A"

    print("\nSkillStress Execution Report")
    print("----------------------------")
    print(f"Adapter: {adapter.name}")
    print(f"Original cases: {report['summary']['original_cases']}")
    print(f"Executed cases: {report['summary']['executed_cases']}")
    print(
        f"Mutations: {report['summary']['applied_mutations']} applied, "
        f"{report['summary']['skipped_mutations']} skipped"
    )
    print(
        f"PASS: {overall['passed']} | FAIL: {overall['failed']} | "
        f"ERROR: {overall['execution_errors']} | NOT_EVALUATED: {overall['not_evaluated']}"
    )
    print(f"Evaluation pass rate: {pass_rate_display}")
    print(f"\nReport saved to: {output_file}")

    return report


def build_parser() -> argparse.ArgumentParser:
    """Build the top-level CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="skillstress",
        description="Mutation testing for AI agent skills.",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="Create a sample test suite.")
    init_parser.add_argument("directory", help="Directory for the sample suite.")
    init_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite sample_suite.json if it already exists.",
    )

    mutate_parser = subparsers.add_parser("mutate", help="Generate mutated test cases.")
    mutate_parser.add_argument("suite", help="Path to the original JSON suite.")
    mutate_parser.add_argument(
        "--out",
        default="output/mutated_suite.json",
        help="Output JSON file.",
    )
    mutate_parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for reproducible mutations.",
    )
    mutate_parser.add_argument(
        "--operators",
        nargs="+",
        choices=MutationEngine.OPERATORS,
        help="Choose specific mutation operators.",
    )

    run_parser = subparsers.add_parser(
        "run",
        help="Execute original and mutated test cases through an adapter.",
    )
    run_parser.add_argument("suite", help="Path to the original JSON suite.")
    run_parser.add_argument(
        "--adapter",
        default="mock",
        choices=sorted(ADAPTER_REGISTRY),
        help="Adapter used to execute test cases.",
    )
    run_parser.add_argument(
        "--out",
        default="output/report.json",
        help="Output JSON report file.",
    )
    run_parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for reproducible mutations.",
    )
    run_parser.add_argument(
        "--operators",
        nargs="+",
        choices=MutationEngine.OPERATORS,
        help="Choose specific mutation operators.",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the SkillStress CLI and return a process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "init":
            create_sample_suite(args.directory, force=args.force)
        elif args.command == "mutate":
            mutate_suite(
                suite_path=args.suite,
                output_path=args.out,
                operators=args.operators,
                seed=args.seed,
            )
        elif args.command == "run":
            run_suite(
                suite_path=args.suite,
                output_path=args.out,
                adapter_name=args.adapter,
                operators=args.operators,
                seed=args.seed,
            )
    except (
        FileNotFoundError,
        FileExistsError,
        ValueError,
        TypeError,
        json.JSONDecodeError,
        OSError,
    ) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
