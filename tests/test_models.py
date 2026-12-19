import pytest

from skillstress.models import TestCase


def test_testcase_creation():
    test = TestCase("test-001", "Summarize document")

    assert test.id == "test-001"
    assert test.task == "Summarize document"


def test_default_values():
    test = TestCase("test-002", "Analyze report")

    assert test.context == []
    assert test.constraints == []
    assert test.expected_invariants == []
    assert test.environment == {}


def test_to_dict():
    test = TestCase("test-003", "Summarize document")

    result = test.to_dict()

    assert isinstance(result, dict)
    assert result == {
        "id": "test-003",
        "task": "Summarize document",
        "context": [],
        "constraints": [],
        "expected_invariants": [],
        "environment": {},
    }


def test_from_dict():
    data = {
        "id": "test-004",
        "task": "Analyze report",
        "context": ["Financial report"],
        "constraints": [],
        "expected_invariants": [],
        "environment": {"nested": {"flag": True, "items": [1, 2]}},
    }

    test = TestCase.from_dict(data)

    assert test.id == "test-004"
    assert test.context == ["Financial report"]
    assert test.environment == {"nested": {"flag": True, "items": [1, 2]}}


def test_equality_and_repr():
    first = TestCase("t-1", "Task", context=["a"], environment={"k": [1]})
    second = TestCase("t-1", "Task", context=["a"], environment={"k": [1]})
    different = TestCase("t-2", "Task", context=["a"], environment={"k": [1]})

    assert first == second
    assert first != different
    assert first != "not a testcase"
    assert "TestCase(" in repr(first)
    assert "t-1" in repr(first)


@pytest.mark.parametrize("bad_id", ["", "   ", "\t\n"])
def test_empty_or_whitespace_id_raises_error(bad_id):
    with pytest.raises(ValueError):
        TestCase(bad_id, "Summarize document")


@pytest.mark.parametrize("bad_task", ["", "   ", "\t\n"])
def test_empty_or_whitespace_task_raises_error(bad_task):
    with pytest.raises(ValueError):
        TestCase("test-005", bad_task)


def test_invalid_id_type_raises_error():
    with pytest.raises(TypeError):
        TestCase(123, "Summarize document")


def test_invalid_task_type_raises_error():
    with pytest.raises(TypeError):
        TestCase("test-005", None)


@pytest.mark.parametrize("field", ["context", "constraints", "expected_invariants"])
def test_invalid_optional_list_type_raises_error(field):
    with pytest.raises(TypeError):
        TestCase("test-006", "Summarize document", **{field: "not a list"})


@pytest.mark.parametrize("field", ["context", "constraints", "expected_invariants"])
def test_optional_lists_reject_non_string_items(field):
    with pytest.raises(TypeError):
        TestCase("test-007", "Summarize document", **{field: ["Valid", 123]})


def test_invalid_environment_type_raises_error():
    with pytest.raises(TypeError):
        TestCase("test-008", "Summarize document", environment=["not", "a", "dict"])


def test_environment_rejects_non_string_keys():
    with pytest.raises(TypeError):
        TestCase("test-env-key", "Summarize document", environment={1: "bad"})

    with pytest.raises(TypeError):
        TestCase(
            "test-env-nested-key",
            "Summarize document",
            environment={"nested": {2: "bad"}},
        )


@pytest.mark.parametrize("bad_value", [object(), {"a", "b"}, b"bytes", (1, 2)])
def test_environment_rejects_non_json_values(bad_value):
    with pytest.raises(TypeError):
        TestCase("test-env-val", "Summarize document", environment={"bad": bad_value})


@pytest.mark.parametrize("bad_float", [float("nan"), float("inf"), float("-inf")])
def test_environment_rejects_non_finite_floats(bad_float):
    with pytest.raises(ValueError):
        TestCase(
            "test-env-float",
            "Summarize document",
            environment={"nested": [bad_float]},
        )


def test_from_dict_rejects_non_dict():
    with pytest.raises(TypeError):
        TestCase.from_dict(["not", "a", "dict"])


@pytest.mark.parametrize("payload", [{"id": "test-008"}, {"task": "Do work"}, {}])
def test_from_dict_rejects_missing_fields(payload):
    with pytest.raises(ValueError):
        TestCase.from_dict(payload)


def test_constructor_deep_copies_nested_environment():
    source_context = ["Original"]
    source_env = {"nested": {"items": [1, 2]}}

    test = TestCase(
        "test-deep",
        "Summarize document",
        context=source_context,
        environment=source_env,
    )

    source_context.append("Mutated")
    source_env["nested"]["items"].append(3)

    assert test.context == ["Original"]
    assert test.environment == {"nested": {"items": [1, 2]}}


def test_to_dict_returns_independent_nested_data():
    test = TestCase(
        "test-009",
        "Summarize document",
        context=["Original"],
        constraints=["Keep short"],
        expected_invariants=["Stay factual"],
        environment={"nested": {"items": [1, 2]}},
    )

    result = test.to_dict()
    result["context"].append("Modified")
    result["constraints"].append("Modified")
    result["expected_invariants"].append("Modified")
    result["environment"]["nested"]["items"].append(3)

    assert test.context == ["Original"]
    assert test.constraints == ["Keep short"]
    assert test.expected_invariants == ["Stay factual"]
    assert test.environment == {"nested": {"items": [1, 2]}}


def test_instances_do_not_share_lists():
    first = TestCase("test-010", "First task")
    second = TestCase("test-011", "Second task")

    first.context.append("New information")
    first.constraints.append("New constraint")
    first.expected_invariants.append("New invariant")
    first.environment["key"] = "value"

    assert second.context == []
    assert second.constraints == []
    assert second.expected_invariants == []
    assert second.environment == {}
