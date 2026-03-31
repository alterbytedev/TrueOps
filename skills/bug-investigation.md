# Skill: Bug Investigation

## Goal
Diagnose, isolate, and fix a reported bug in TrueOps with minimal code change and verified regression test.

## When to Use
When a bug is reported (error, wrong behavior, permission bypass, data corruption, UI misrender). Use this skill to go from symptom to root cause to fix to verified test.

## Prerequisites
- Bug is described with: what happened, what was expected, which user/role, which URL or action.
- `.venv` activated: `source .venv/bin/activate`.

## Exact Workflow Steps

### 1. Reproduce the Bug Locally

```
1. Identify: exact URL, HTTP method, user role, form data.
2. Activate .venv.
3. Start Flask in debug mode.
4. Reproduce the exact steps that cause the bug.
5. Note: error message, status code, wrong output, log lines.
```

### 2. Classify the Bug Type

| Symptom | Likely Root Cause |
|---------|------------------|
| 400 Bad Request | Missing CSRF token in POST form |
| 302 unexpected redirect | `@login_required` / `@role_required` blocking wrong role |
| 404 Not Found | Blueprint not registered, route path typo |
| 500 Internal Server Error | Unhandled exception — check Flask logs |
| Wrong data shown | Query returns wrong result — check helper function |
| Template renders blank section | Template variable name mismatch |
| Notification not appearing | `dispatch_notifications()` not called or wrong `user_ids` |
| Permission bypass | `@role_required` missing or wrong roles listed |

### 3. Locate the Root Cause

**For route errors (4xx/5xx):**
```
1. Find the route in flask_app/routes/<feature>.py.
2. Add app.logger.debug(...) before and after the failing operation.
3. Restart app, reproduce the error, inspect logs.
```

**For data/logic errors:**
```
1. Find the app_db helper function called by the route.
2. Add logger.debug(f"input={param!r} result={result!r}") in the helper.
3. Trace the execution path.
```

**For permission errors:**
```
1. Check @role_required() roles vs the user's actual role in the DB.
2. Check normalize_role() output — is the role string canonical?
3. Check ROLES_* frozensets in app_db/user_roles.py.
```

**For template errors:**
```
1. Check the variable name in render_template() call matches the template {{ variable }}.
2. Check that the template path exactly matches templates/<feature>/page.html.
```

### 4. Write a Failing Regression Test

Before fixing, write the test that reproduces the bug. Run it — it MUST fail:

```python
def test_regression_<short_description>():
    """Regression: <what broke and when reported>."""
    result = buggy_function(buggy_input)
    assert result == correct_expected_output  # This should FAIL before fix
```

Confirm: `pytest tests/unit/test_<feature>.py::test_regression_<name> -v` → FAIL.

### 5. Make the Minimal Fix

- Change ONLY the code that causes the bug.
- Do NOT refactor surrounding code.
- Do NOT add features or rename variables.
- Do NOT "clean up" adjacent code while fixing.

```python
# BAD — fix + refactor combined
def my_function(x):
    # Refactored for clarity (DO NOT DO THIS during a bug fix)
    result = new_helper(x)  # introduced new abstraction
    return result

# GOOD — minimal fix
def my_function(x):
    if x is None:          # added None guard (the actual bug)
        return default
    return expensive_operation(x)
```

### 6. Verify the Fix

```bash
# 1. Run the regression test — should now PASS
pytest tests/unit/test_<feature>.py::test_regression_<name> -v

# 2. Run the full test suite — no new failures
pytest tests/ -v

# 3. Lint and format
ruff check .
ruff format . --check
python3 -m compileall -q app_db flask_app flask_server.py scripts
```

### 7. Remove Debug Logging

Remove any temporary `app.logger.debug(...)` or `logger.debug(...)` lines added during investigation.
Keep only meaningful operational logging that belongs in the code permanently.

### 8. Document if Non-Trivial

For bugs affecting security, data integrity, or critical workflows:
- Add a brief SPEC entry in `docs/SPECS.md` with Status = Done.
- Include: reproduction steps, root cause summary, fix description.

For trivial bugs: no SPEC required.

## Repository Checkpoints

| Step | Checkpoint |
|------|-----------|
| After reproducing | Log entry or error message captured |
| After writing regression test | Test FAILS before fix |
| After fix | Regression test PASSES |
| After full suite | No new test failures |
| Before merge | No temporary debug logs remain |

## Common Failure Signals During Investigation

- `AttributeError: 'NoneType' object has no attribute ...` → missing None guard after a DB query.
- `sqlalchemy.exc.OperationalError` → DB connection issue or column doesn't exist.
- `jinja2.exceptions.UndefinedError` → template variable not passed from route.
- `werkzeug.exceptions.BadRequest: 400` → CSRF check failed.
- `flask_login.exc.UserMixin.get_id()` → user object is None (not loaded).
- `KeyError` in form handling → `request.form.get("key")` used instead of `request.form["key"]` (use `get`).

## Rollback Safety

Minimal bug fixes are safe to rollback by reverting the specific file change. If the fix was more extensive and tests now pass, it is less risky to rollback the original bug than to revert the fix.

## Test Expectations

After fix:
- Regression test passes.
- Full test suite passes.
- No new test failures introduced.

## Observability / Logging Checks

- Add `app.logger.warning(...)` at the error condition if it's not already logged (makes future investigation faster).
- If the bug was caused by a missing audit trail, add `log_audit()` at the fix point.
- Remove all temporary `logger.debug(...)` added during investigation.

## Done Criteria

- [ ] Bug is reproducible and root cause is identified.
- [ ] Regression test written and passes after fix.
- [ ] Full `pytest tests/ -v` passes.
- [ ] `ruff check . && ruff format . --check` passes.
- [ ] No temporary debug logging remains.
- [ ] SPEC entry added if the bug affected security or critical workflow.
