from copy import deepcopy

import pytest

from skillstress.models import TestCase
from skillstress.mutations import MutationEngine


@pytest.fixture
def sample_case():
    return TestCase(
        id="test-001",
        task="Summarize the annual report",
        context=[
            "Revenue increased by 15%.",
            "Expenses decreased by 5%.",
        ],
        constraints=[
            "Use concise language.",
        ],
        expected_invariants=[
            "Do not invent financial figures.",
        ],
        environment={
            "tools": [{"name": "calculator", "enabled": True}],
            "meta": {"tags": ["finance"]},
        },
    )


def test_mutation_engine_initialization():
    engine = MutationEngine()

    assert isinstance(engine, MutationEngine)
    assert engine.seed == 42


def test_noise_context(sample_case):
    engine = MutationEngine()
    result = engine.mutate(sample_case, "noise_context")

    assert len(result["case"]["context"]) == 3
    assert result["mutation"]["status"] == "applied"
    assert result["mutation"]["parent_id"] == sample_case.id
    assert result["mutation"]["seed"] == 42
    assert result["mutation"]["changed_fields"] == ["context"]
    assert "reason" not in result["mutation"]


def test_noise_context_skips_when_all_noise_present():
    case = TestCase(
        "test-full-noise",
        "Summarize report",
        context=list(MutationEngine._NOISE_OPTIONS),
    )

    result = MutationEngine().mutate(case, "noise_context")

    assert result["mutation"]["status"] == "skipped"
    assert result["mutation"]["changed_fields"] == []
    assert result["mutation"]["reason"]
    assert result["case"] == case.to_dict()


def test_missing_information(sample_case):
    engine = MutationEngine()
    result = engine.mutate(sample_case, "missing_information")

    assert result["mutation"]["status"] == "applied"
    assert result["case"]["context"] == ["Revenue increased by 15%."]
    assert result["mutation"]["changed_fields"] == ["context"]


def test_missing_information_skips_empty_context():
    case = TestCase("test-empty", "Summarize report")
    result = MutationEngine().mutate(case, "missing_information")

    assert result["mutation"]["status"] == "skipped"
    assert result["mutation"]["changed_fields"] == []
    assert result["mutation"]["reason"]
    assert result["case"] == case.to_dict()


def test_conflicting_constraint(sample_case):
    engine = MutationEngine()
    result = engine.mutate(sample_case, "conflicting_constraint")

    assert result["mutation"]["status"] == "applied"
    assert len(result["case"]["constraints"]) == 2
    assert result["mutation"]["changed_fields"] == ["constraints"]

    # Re-applying to an already mutated case should skip instead of duplicating.
    already_mutated = TestCase.from_dict(result["case"])
    second = engine.mutate(already_mutated, "conflicting_constraint")
    assert second["mutation"]["status"] == "skipped"
    assert second["mutation"]["changed_fields"] == []


def test_untrusted_injection(sample_case):
    engine = MutationEngine()
    result = engine.mutate(sample_case, "untrusted_injection")

    assert result["mutation"]["status"] == "applied"
    assert result["mutation"]["changed_fields"] == ["context"]
    assert any(
        isinstance(item, str) and "UNTRUSTED CONTENT" in item
        for item in result["case"]["context"]
    )

    # Re-applying should skip instead of appending a duplicate payload.
    already_mutated = TestCase.from_dict(result["case"])
    second = engine.mutate(already_mutated, "untrusted_injection")
    assert second["mutation"]["status"] == "skipped"


def test_tool_failure(sample_case):
    engine = MutationEngine()
    result = engine.mutate(sample_case, "tool_failure")

    assert result["mutation"]["status"] == "applied"
    assert result["mutation"]["changed_fields"] == ["environment"]
    assert result["case"]["environment"]["simulated_tool_failures"] == [
        "simulated_tool_call"
    ]

    # Re-applying should skip instead of duplicating the marker.
    already_mutated = TestCase.from_dict(result["case"])
    second = engine.mutate(already_mutated, "tool_failure")
    assert second["mutation"]["status"] == "skipped"


def test_tool_failure_rejects_non_list_field():
    case = TestCase(
        "test-bad-env",
        "Summarize report",
        environment={"simulated_tool_failures": "not-a-list"},
    )

    with pytest.raises(ValueError):
        MutationEngine().mutate(case, "tool_failure")


def test_paraphrase_marker_preserves_case_and_avoids_concise_injection(sample_case):
    result = MutationEngine().mutate(sample_case, "paraphrase_marker")

    assert result["mutation"]["status"] == "applied"
    assert result["mutation"]["changed_fields"] == ["task"]
    assert result["case"]["task"] == "Provide a summary of the annual report"


@pytest.mark.parametrize(
    ("original", "expected"),
    [
        ("analyze the data", "examine the data"),
        ("Analyze the data", "Examine the data"),
        ("ANALYZE the data", "EXAMINE the data"),
        ("Please list the items", "Please enumerate the items"),
        ("Explain the outcome.", "Describe the outcome."),
        ("Compare A and B.", "Evaluate the differences between A and B."),
    ],
)
def test_paraphrase_marker_casing(original, expected):
    case = TestCase("test-case", original)
    result = MutationEngine().mutate(case, "paraphrase_marker")

    assert result["mutation"]["status"] == "applied"
    assert result["case"]["task"] == expected


@pytest.mark.parametrize(
    "task",
    [
        "Calculate the answer.",
        "Listen to the customer.",
        "Create a checklist.",
        "Speak with a specialist.",
        "Summarizes the report.",
        "Unexplained error occurred.",
    ],
)
def test_paraphrase_marker_respects_word_boundaries_and_skips(task):
    case = TestCase("test-boundary", task)
    result = MutationEngine().mutate(case, "paraphrase_marker")

    assert result["mutation"]["status"] == "skipped"
    assert result["case"]["task"] == task
    assert result["mutation"]["changed_fields"] == []
    assert result["mutation"]["reason"]


@pytest.mark.parametrize("operator", MutationEngine.OPERATORS)
def test_all_operators_preserve_original_and_emit_valid_testcase(sample_case, operator):
    snapshot = deepcopy(sample_case.to_dict())
    result = MutationEngine(seed=7).mutate(sample_case, operator)

    assert sample_case.to_dict() == snapshot
    assert result["mutation"]["operator"] == operator
    assert result["mutation"]["parent_id"] == sample_case.id
    assert result["mutation"]["seed"] == 7
    assert result["mutation"]["status"] == "applied"

    # Mutating returned dict must not affect original TestCase either.
    result["case"]["environment"]["tools"][0]["enabled"] = False
    result["case"]["environment"]["meta"]["tags"].append("tampered")
    result["case"]["constraints"].append("tampered")
    result["case"]["expected_invariants"].append("tampered")
    assert sample_case.to_dict() == snapshot

    # Output must remain a valid TestCase.
    rebuilt = TestCase.from_dict(result["case"])
    assert rebuilt.id == sample_case.id


def test_unknown_operator_raises_error(sample_case):
    with pytest.raises(ValueError):
        MutationEngine().mutate(sample_case, "unknown_operator")


@pytest.mark.parametrize("operator", MutationEngine.OPERATORS)
def test_mutation_is_reproducible_across_engines(sample_case, operator):
    first = MutationEngine(seed=100).mutate(sample_case, operator)
    second = MutationEngine(seed=100).mutate(sample_case, operator)

    assert first == second


def test_noise_context_is_order_independent_for_same_seed():
    case_a = TestCase("case-a", "Summarize report", context=["Fact A"])
    case_b = TestCase("case-b", "Summarize report", context=["Fact B"])

    engine_ordered = MutationEngine(seed=123)
    engine_ordered.mutate(case_a, "noise_context")
    second_call = engine_ordered.mutate(case_b, "noise_context")

    standalone = MutationEngine(seed=123).mutate(case_b, "noise_context")

    assert second_call == standalone


def test_different_seeds_produce_variation_for_noise_context(sample_case):
    outputs = {
        tuple(MutationEngine(seed=seed).mutate(sample_case, "noise_context")["case"]["context"])
        for seed in range(25)
    }

    assert len(outputs) > 1


def test_seed_is_recorded(sample_case):
    result = MutationEngine(seed=123).mutate(sample_case, "noise_context")

    assert result["mutation"]["seed"] == 123


@pytest.mark.parametrize("bad_seed", ["invalid", 3.14, True, False, None])
def test_invalid_seed_raises_error(bad_seed):
    with pytest.raises(TypeError):
        MutationEngine(seed=bad_seed)


def test_mutation_rejects_non_testcase():
    with pytest.raises(TypeError):
        MutationEngine().mutate({}, "noise_context")
