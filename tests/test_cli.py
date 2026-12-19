import json
from pathlib import Path
import subprocess
import sys

import pytest

from skillstress.cli import create_sample_suite, load_suite, main, mutate_suite


def test_sample_suite_example_file_is_valid():
    sample_path = Path(__file__).resolve().parent.parent / "examples" / "sample_suite.json"
    suite = load_suite(str(sample_path))

    assert suite["name"] == "SkillStress Sample Suite"
    assert len(suite["cases"]) == 2


def test_init_creates_suite_and_refuses_overwrite_without_force(tmp_path):
    target_dir = tmp_path / "suites"

    created = create_sample_suite(str(target_dir))
    assert created == target_dir / "sample_suite.json"
    assert load_suite(str(created))["cases"]

    with pytest.raises(FileExistsError):
        create_sample_suite(str(target_dir))

    # Overwrite succeeds when force=True.
    created_again = create_sample_suite(str(target_dir), force=True)
    assert created_again == created


def test_init_rejects_existing_file_path(tmp_path):
    existing_file = tmp_path / "not_a_dir.txt"
    existing_file.write_text("hello", encoding="utf-8")

    with pytest.raises(ValueError):
        create_sample_suite(str(existing_file))


def test_mutate_suite_preserves_original_and_is_reproducible(tmp_path):
    suite_file = create_sample_suite(str(tmp_path / "in"))
    original_bytes = suite_file.read_bytes()

    out_1 = tmp_path / "out" / "run1.json"
    out_2 = tmp_path / "out" / "run2.json"

    result_1 = mutate_suite(str(suite_file), str(out_1), seed=99)
    result_2 = mutate_suite(str(suite_file), str(out_2), seed=99)

    assert suite_file.read_bytes() == original_bytes
    assert result_1 == result_2
    assert out_1.read_text(encoding="utf-8") == out_2.read_text(encoding="utf-8")
    assert result_1["mutation_seed"] == 99
    assert result_1["summary"] == {
        "original_cases": 2,
        "total_mutations": 12,
        "applied": 12,
        "skipped": 0,
    }


def test_mutate_suite_refuses_overwriting_input_suite(tmp_path):
    suite_file = create_sample_suite(str(tmp_path))

    with pytest.raises(ValueError, match="different from the input suite path"):
        mutate_suite(str(suite_file), str(suite_file))


def test_mutate_suite_refuses_directory_as_output(tmp_path):
    suite_file = create_sample_suite(str(tmp_path))
    out_dir = tmp_path / "outdir"
    out_dir.mkdir()

    with pytest.raises(ValueError, match="directory"):
        mutate_suite(str(suite_file), str(out_dir))


def test_mutate_suite_rejects_duplicate_and_empty_operators(tmp_path):
    suite_file = create_sample_suite(str(tmp_path))
    out_file = tmp_path / "out.json"

    with pytest.raises(ValueError, match="at least one"):
        mutate_suite(str(suite_file), str(out_file), operators=[])

    with pytest.raises(ValueError, match="Duplicate"):
        mutate_suite(
            str(suite_file),
            str(out_file),
            operators=["noise_context", "noise_context"],
        )


def test_load_suite_validation_errors(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_suite(str(tmp_path / "missing.json"))

    with pytest.raises(ValueError, match="not a file"):
        load_suite(str(tmp_path))

    bad_utf8 = tmp_path / "bad_utf8.json"
    bad_utf8.write_bytes(b"\xff\xfe\x00")
    with pytest.raises(ValueError, match="valid UTF-8"):
        load_suite(str(bad_utf8))

    nan_file = tmp_path / "nan.json"
    nan_file.write_text('{"name": "bad", "cases": [{"id": "1", "task": "t", "environment": {"x": NaN}}]}', encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid JSON constant"):
        load_suite(str(nan_file))

    invalid_json = tmp_path / "invalid.json"
    invalid_json.write_text("{not json", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        load_suite(str(invalid_json))

    non_object = tmp_path / "array.json"
    non_object.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="JSON object"):
        load_suite(str(non_object))

    empty_cases = tmp_path / "empty.json"
    empty_cases.write_text(json.dumps({"name": "Empty", "cases": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="at least one"):
        load_suite(str(empty_cases))

    bad_name = tmp_path / "bad_name.json"
    bad_name.write_text(
        json.dumps({"name": "   ", "cases": [{"id": "1", "task": "Do work"}]}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="non-empty string"):
        load_suite(str(bad_name))

    dup_ids = tmp_path / "dup.json"
    dup_ids.write_text(
        json.dumps(
            {
                "name": "Dup",
                "cases": [
                    {"id": "same", "task": "First task"},
                    {"id": "same", "task": "Second task"},
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Duplicate test case ID"):
        load_suite(str(dup_ids))


def test_cli_main_exit_codes(tmp_path, capsys):
    suites_dir = tmp_path / "suites"
    assert main(["init", str(suites_dir)]) == 0

    # Refuses overwrite without --force (runtime error -> exit code 1)
    assert main(["init", str(suites_dir)]) == 1
    assert "already exists" in capsys.readouterr().err

    assert main(["init", str(suites_dir), "--force"]) == 0

    suite_file = suites_dir / "sample_suite.json"
    out_file = tmp_path / "mutated.json"
    assert (
        main(
            [
                "mutate",
                str(suite_file),
                "--operators",
                "noise_context",
                "paraphrase_marker",
                "--seed",
                "77",
                "--out",
                str(out_file),
            ]
        )
        == 0
    )

    data = json.loads(out_file.read_text(encoding="utf-8"))
    assert data["operators"] == ["noise_context", "paraphrase_marker"]
    assert data["mutation_seed"] == 77
    assert data["summary"]["total_mutations"] == 4

    # Runtime error returns 1 without dumping argparse usage text.
    assert main(["mutate", str(tmp_path / "nope.json")]) == 1
    stderr = capsys.readouterr().err
    assert "Error:" in stderr
    assert "usage:" not in stderr


def test_module_entrypoint_exit_code():
    result = subprocess.run(
        [sys.executable, "-m", "skillstress", "mutate", "does_not_exist_12345.json"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert "Error:" in result.stderr
