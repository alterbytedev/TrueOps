# Pattern: Bug Fix Workflow

## When to Use
When fixing a reported bug, regression, or unexpected behavior. Applies to all bug types: route errors, permission bypasses, data corruption, UI misrenders, SLA miscalculations.

## Required Files

Depends on the bug. Typical files:
- `flask_app/routes/<feature>.py` — route logic bugs
- `app_db/<feature>.py` — data logic bugs
- `templates/<feature>/page.html` — template rendering bugs
- `static/css/<feature>.css` — layout/visual bugs
- `tests/unit/test_<feature>.py` or `tests/integration/test_<feature>.py` — regression test

## Step-by-Step Process

### Step 1: Reproduce Locally

Before touching any code:
1. Identify the exact input, state, and user role that triggers the bug.
2. Reproduce it in a local dev environment.
3. Note the exact error message, status code, or wrong output.

### Step 2: Locate the Root Cause

Use the Debugging Hotspots in `CODEMAP.md` Section 10.

For a 400/500 error:
```bash
# Check Flask dev server output
source .venv/bin/activate && flask run
# Or check logs
tail -f flask.log
```

For a logic error:
- Identify the route handler in `flask_app/routes/<feature>.py`.
- Trace to the `app_db/<feature>.py` helper function.
- Add temporary `app.logger.debug(...)` lines to trace execution.

For a CSRF 400:
- Check that the POST form includes `<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">`.

For a 302 redirect (permission denial):
- Check `@role_required(...)` roles vs the test user's actual role.
- Check `normalize_role()` output for the user's role string.

### Step 3: Write a Failing Test First

Before fixing, write the test that reproduces the bug:

```python
def test_regression_<bug_description>():
    """Regression: <describe the bug and when it was reported>."""
    # This test should FAIL before the fix and PASS after.
    result = function_under_test(buggy_input)
    assert result == expected_correct_output
```

For integration bugs:
```python
def test_regression_route_returns_correct_status(app, client):
    """Regression: route was returning 500 instead of 404 for missing item."""
    with client.session_transaction() as sess:
        sess["_user_id"] = "1"
    response = client.get("/feature/99999")  # non-existent ID
    assert response.status_code == 404
```

Confirm the test fails. Then fix.

### Step 4: Make the Minimal Fix

- Change ONLY the code that causes the bug.
- Do not refactor surrounding code.
- Do not rename variables.
- Do not add features.

```python
# BEFORE (buggy)
def get_item(item_id):
    return Item.query.filter_by(id=item_id).first()  # returns None silently

# AFTER (fixed — handle None explicitly in the route)
# Route:
item = get_item(item_id)
if item is None:
    flash("Item not found.")
    return redirect(url_for("feature.index"))
```

### Step 5: Verify the Fix

Run the regression test (should now pass):
```bash
pytest tests/unit/test_<feature>.py::test_regression_<bug_description> -v
```

Run the full test suite:
```bash
source .venv/bin/activate
pytest tests/ -v
ruff check .
ruff format . --check
python3 -m compileall -q app_db flask_app flask_server.py scripts
```

### Step 6: Document in SPECS.md (if non-trivial)

For bugs that affect security, data integrity, or critical workflows:
- Add a brief SPEC entry with Status = Done.
- Record the reproduction steps and the fix summary.

For trivial bugs (typos, missing flash messages, template text): no SPEC required.

## Debugging Checkpoints by Error Type

| Error | First Check |
|-------|------------|
| 400 Bad Request | Missing CSRF token in POST form |
| 302 Unexpected Redirect | `@login_required` or `@role_required` blocking access |
| 404 Not Found | Route not registered, blueprint not registered in `__init__.py` |
| 500 Internal Server Error | Check Flask dev server logs; add `DEBUG` log before the failing line |
| Wrong data displayed | Check the helper function query; add `debug` log with result |
| Template renders blank | Check template variable name matches what route passes |
| CSS not applying | Check class name spelling; check `static/css/base.css` import |
| Notification not appearing | Check `dispatch_notifications()` was called; check `user_notifications` table |

## Rollback Path

Bug fixes are typically minimal and safe. If a fix causes a regression:
1. Revert the specific file change (git revert or manual restore).
2. The original bug is re-introduced but the regression is removed.
3. Re-investigate with more context.

## Common Mistakes

- Fixing the symptom instead of the root cause (e.g., hiding a 500 with a try/except instead of fixing the logic).
- Making the fix larger than necessary (adding refactoring alongside the fix makes rollback harder).
- Not writing a regression test (the bug will likely recur in a future change).
- Debugging with `print()` statements instead of `app.logger.debug()` (must be cleaned up before merge).

## Extension Points

- Add observability (`log_audit()`, `app.logger.warning()`) to the fixed code if it handles an error condition.
- If the same bug appears in a similar location, extract the fix pattern to a shared helper.
