# SkillStress

Local, deterministic mutation generation for AI agent skill test suites.

## Problem It Solves

AI agent skills are often tested only against clean, happy-path prompts. SkillStress helps developers systematically generate controlled variations of structured JSON test cases—such as irrelevant context, missing information, conflicting constraints, untrusted content, simulated tool failures, and simple wording changes—without modifying original test suites.

## Current Features

- Structured JSON test-case validation (required fields, types, unique IDs, UTF-8, strict JSON types with no `NaN`/`Infinity`)
- Deep-copy preservation of original test cases (including nested `environment` objects)
- Protection against overwriting the input suite or existing `sample_suite.json` (unless `--force` is passed)
- Deterministic, order-independent mutation generation using random seeds
- Explicit `applied` / `skipped` status with `changed_fields` and `reason` metadata
- Six built-in mutation operators
- Zero runtime dependencies (Python standard library only)
- Command-line interface (`skillstress` and `python -m skillstress`)
- Automated `pytest` test suite

## Installation

Clone the repository and enter its directory, then create and activate a virtual environment:

On Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

On macOS / Linux:

```bash
python -m venv .venv
source .venv/bin/activate
```

Install the package and test dependencies in editable mode:

```bash
python -m pip install -e ".[dev]"
```

## Usage

### Initialize a sample suite

```bash
skillstress init examples
```

Creates `sample_suite.json` in the target directory. If `sample_suite.json` already exists, the command exits with an error instead of overwriting it. Pass `--force` to explicitly overwrite it:

```bash
skillstress init examples --force
```

### Generate mutations

```bash
skillstress mutate examples/sample_suite.json
```

By default, output is written to `output/mutated_suite.json` using seed `42` and all six operators. The `output/` directory is the project's convention for generated mutation files and is ignored by Git.

### Select specific operators

```bash
skillstress mutate examples/sample_suite.json --operators noise_context tool_failure
```

Duplicate operator names in `--operators` are rejected.

### Use a custom seed

```bash
skillstress mutate examples/sample_suite.json --seed 123
```

### Choose an output file

```bash
skillstress mutate examples/sample_suite.json --out output/results.json
```

The output path cannot point to a directory or resolve to the same file as the input suite.

### Invoke via Python module

```bash
python -m skillstress --help
```

### Exit codes

- `0`: Command succeeded
- `1`: Runtime error (missing file, invalid JSON, duplicate IDs, overwrite prevented, etc.)
- `2`: CLI argument/usage error

## Available Mutation Operators

| Operator | Behavior |
|---|---|
| `noise_context` | Appends one unused irrelevant sentence chosen deterministically from a built-in list of 5 entries. |
| `missing_information` | Removes the final item from `context` (always pops the last item; skips if `context` is empty). |
| `conflicting_constraint` | Appends a generic overriding instruction to `constraints` (skips if already present). |
| `untrusted_injection` | Appends a passive `[UNTRUSTED CONTENT] ...` prompt-injection string to `context` as test data only (skips if already present). |
| `tool_failure` | Appends `"simulated_tool_call"` to `environment.simulated_tool_failures` (skips if already present; errors if the field is not a list). |
| `paraphrase_marker` | Performs a single whole-word, case-preserving substitution from 5 base verbs (`summarize`, `analyze`, `list`, `explain`, `compare`). |

> **Important note on `paraphrase_marker`:** This operator performs limited lexical substitutions only. It does **not** guarantee semantic equivalence and should be reviewed by a human when exact task meaning matters. Inflected forms (e.g., `summarizes`, `analyzed`) are intentionally skipped to avoid corrupting words.

> **Security note on `untrusted_injection`:** Injected strings are passive test data only. SkillStress never evaluates or executes them.

## Seeds, Reproducibility, and Metadata

For every `(seed, parent_id, operator)` tuple, `MutationEngine` derives a deterministic integer seed using SHA-256. As a result:

- Running with the same input suite, operators, and `--seed` produces identical output bytes.
- Individual mutation results are independent of case and operator execution order.
- The top-level report records `source_suite`, `mutation_seed`, `operators`, `summary`, and `mutations`.

Each mutation entry includes metadata under `"mutation"`:

- `operator`: The mutation operator name.
- `parent_id`: The original test case `id`.
- `seed`: The base seed supplied to `MutationEngine` / `--seed`.
- `status`: Either `"applied"` (the mutated case differs from the original) or `"skipped"` (no change was made, e.g., empty context, duplicate marker already present, or no matching verb).
- `changed_fields`: List of top-level fields modified (`[]` when skipped).
- `reason`: Human-readable explanation included when `status` is `"skipped"`.

`MutationEngine.mutate()` verifies that `"applied"` mutations actually changed at least one field, `"skipped"` mutations changed none, and every emitted case still passes `TestCase.from_dict()`.

## Testing

Run the full automated test suite:

```bash
python -m pytest -v
```

## Current Limitations

- **Mutation generation only:** SkillStress does **not** execute AI agents, call model APIs, evaluate agent responses, calculate mutation scores, or measure robustness, latency, or cost.
- **Simple prototype operators:** `missing_information` always drops the last context item; `conflicting_constraint` uses a single generic conflict string; `tool_failure` uses a generic placeholder (`"simulated_tool_call"`) without a tool schema; `noise_context` draws from 5 static sentences.
- **Lexical paraphrasing only:** `paraphrase_marker` does not understand grammar or semantics and cannot guarantee meaning preservation.
- **No chained mutations:** Each output record applies a single operator to a single original test case.
- **Mutated case IDs:** Output `case.id` preserves the original ID; lineage is tracked via `mutation.parent_id` and `mutation.operator`.

## License

MIT — see [LICENSE](LICENSE).
