# Skill: Safe Refactor

## Goal
Refactor internal logic (rename variables, extract helpers, simplify conditionals) without changing external behavior, breaking tests, or touching unrelated code.

## When to Use
- A function is too long and needs splitting.
- A repeated code block should be extracted to a private helper.
- Variable or function names are cryptic and need renaming.
- A conditional chain can be simplified with a guard clause.
- NOT when you also need to add features — separate refactor from feature work.

## Governing Principle
**No behavior change**. Before and after the refactor, every test must pass identically. If no tests exist for the code being refactored, write them first.

## Prerequisites
- `.venv` activated: `source .venv/bin/activate`.
- Identify the SPEC (or create a minimal one for non-trivial refactors).
- `pytest tests/ -v` passes clean before starting.

## Exact Workflow Steps

### 1. Establish a Safety Net (Write Tests First)

If tests don't already cover the function being refactored:

```bash
# Check coverage
pytest tests/ -v -k "<feature_name>"
```

Write a test that pins the current behavior as a contract:

```python
def test_<function_name>_pre_refactor_contract():
    """Pre-refactor contract: <what this function does>."""
    result = function_under_refactor(known_input)
    assert result == known_output
```

Run it: `pytest tests/unit/test_<feature>.py::test_<function_name>_pre_refactor_contract -v` → MUST PASS.

### 2. Define Scope — What Changes, What Does Not

**Write this down before starting:**
```
WHAT CHANGES:
- [ ] Rename: old_name → new_name in function X
- [ ] Extract: lines 45-72 → private helper _compute_sla_window()
- [ ] Simplify: nested if/else → guard clause

WHAT DOES NOT CHANGE:
- [ ] Function signature (same name, same params, same return type)
- [ ] Route path or behavior
- [ ] Template variable names
- [ ] DB query results
- [ ] HTTP status codes returned
```

### 3. Make the Smallest Refactor Step

Refactor ONE thing at a time. Do not batch multiple refactors into one commit.

**Safe operations (no behavior risk):**
- Rename a local variable inside a function.
- Extract a private helper `_helper_name()` that was previously inline.
- Replace a magic number with a named constant at module level.
- Add a guard clause instead of an if/else ladder.
- Reorder steps in a function that don't depend on each other.

**Risky operations (require extra verification):**
- Rename a function that is called from multiple places.
- Change a function's signature (default argument, new required param).
- Change error handling (what exception is raised or swallowed).
- Move code to a different module.

### 4. Run Tests Immediately After Each Step

```bash
pytest tests/ -v
```

If any test fails: **revert the last change immediately**. Do not continue until tests pass.

### 5. Rename Symbol Safely (For Cross-Module Renames)

When renaming a function used across files, use grep first to find all callers:

```bash
grep -rn "old_function_name" flask_app/ app_db/ templates/ tests/
```

Replace each caller carefully. Do not batch-replace without verifying each occurrence.

### 6. Extract Private Helper Pattern

```python
# BEFORE
def create_change_request(title, description, user_id):
    if not title or not title.strip():
        raise ValueError("title required")
    if not description:
        raise ValueError("description required")
    title = title.strip()[:255]
    description = description.strip()[:5000]
    cr = ChangeRequest(title=title, description=description, created_by=user_id)
    db.session.add(cr)
    db.session.commit()
    return cr


# AFTER
def _validate_cr_inputs(title, description):
    """Validates and normalizes change request title and description."""
    if not title or not title.strip():
        raise ValueError("title required")
    if not description:
        raise ValueError("description required")
    return title.strip()[:255], description.strip()[:5000]


def create_change_request(title, description, user_id):
    title, description = _validate_cr_inputs(title, description)
    cr = ChangeRequest(title=title, description=description, created_by=user_id)
    db.session.add(cr)
    db.session.commit()
    return cr
```

Note: `_` prefix marks it private to the module. Helper is not tested separately unless it has its own complexity.

### 7. Verify Final State

```bash
pytest tests/ -v
ruff check .
ruff format . --check
python3 -m compileall -q app_db flask_app flask_server.py scripts
```

All must pass with no changes to test assertions — only passing for the right reason.

### 8. Do NOT During a Refactor

- Do not add new features.
- Do not change function names that are referenced in templates (`{{ ... }}`), blueprints, or `url_for()` calls.
- Do not change DB column names or ORM model field names.
- Do not add or remove route decorators.
- Do not change import structure in `flask_app/__init__.py`.
- Do not optimize queries unless that was the explicit stated goal.
- Do not rename Jinja2 template files (would break `render_template()` calls).

## Repository Checkpoints

| Step | Checkpoint |
|------|-----------|
| Before start | `pytest tests/ -v` passes |
| After writing pre-refactor test | Test passes |
| After each refactor step | `pytest tests/ -v` passes |
| Before finalizing | `ruff check . && ruff format . --check` passes |

## Done Criteria

- [ ] Pre-refactor contract test written and passes.
- [ ] All existing tests still pass after refactor.
- [ ] No behavior change in routes, templates, or DB operations.
- [ ] `ruff check . && ruff format . --check` passes.
- [ ] `python3 -m compileall -q ...` succeeds.
- [ ] No features added alongside the refactor.
