# Skill: Regression Fix

## Goal
Identify which recent change introduced a regression, write a failing test that pins the broken behavior, apply a minimal fix, and verify the full test suite is green.

## When to Use
- A test that previously passed now fails after a merge or code change.
- A feature that worked before a deployment now misbehaves.
- A bug was "fixed" but the original fix broke something else.

## Prerequisites
- `.venv` activated: `source .venv/bin/activate`.
- Know (approximately) when the regression was introduced.
- Reproduce the regression locally.

## Exact Workflow Steps

### 1. Confirm the Regression Exists

```bash
pytest tests/ -v
```

Identify the specific failing test(s). If there are no tests:
- Reproduce manually via the browser or curl/httpie.
- Note: the exact endpoint, the exact wrong behavior, the exact expected behavior.

### 2. Identify the Introducing Change

**If using git:**
```bash
# See recent commits
git log --oneline -20

# See what changed in a specific commit
git show <commit_hash> --stat

# Binary search for the breaking commit
git bisect start
git bisect bad HEAD
git bisect good <known_good_commit>
# Git will check out a midpoint, run tests, then mark good/bad
pytest tests/ -v
git bisect good   # or: git bisect bad
# Repeat until git identifies the first bad commit
git bisect reset
```

**If git bisect is not practical:**
```bash
# Find recently modified files in the known affected area
git log --since="1 week ago" -- flask_app/routes/ app_db/ --oneline
```

### 3. Isolate the Delta

Once the introducing commit is identified:

```bash
git show <commit_hash>
```

Look for:
- Changed function signatures.
- Removed or added conditions.
- Changed query parameters or ORM field names.
- Modified template variables.
- Changed route paths or HTTP methods.
- New middleware or decorator added/removed.

### 4. Write a Failing Regression Test

The test must reproduce the regression. It MUST fail before the fix:

```python
def test_regression_<short_description>():
    """Regression: <behavior that broke> after <commit or change description>."""
    # Reproduce the exact scenario that triggers the regression
    response = client.post("/path/to/route", data={"field": "value"})
    assert response.status_code == 200  # Was 200, now returns 500 after regression
```

Or for logic-level regressions:
```python
def test_regression_<logic>():
    """Regression: <function> returns wrong result after refactor of <module>."""
    result = affected_function(input_that_triggers_bug)
    assert result == expected_correct_output
```

Run it and confirm it FAILS:
```bash
pytest tests/unit/test_<feature>.py::test_regression_<name> -v
```

### 5. Apply the Minimal Fix

Do NOT revert the entire introducing commit — it may contain other legitimate changes.

Instead:
- Identify the exact line(s) that caused the regression.
- Apply the minimal change to restore correct behavior.
- Do not refactor, rename, or improve anything else.

Common regression fix patterns:

```python
# REGRESSION: condition was inverted
# BEFORE (broken)
if not user.is_admin:
    return redirect(url_for("home.index"))

# AFTER (fixed)
if user.is_admin:
    return redirect(url_for("home.index"))
```

```python
# REGRESSION: query parameter removed causing None
# BEFORE (broken)
cr = get_change_request(cr_id)  # lost the user_id ownership check

# AFTER (fixed)
cr = get_change_request(cr_id, user_id=current_user.id)
```

```python
# REGRESSION: template variable renamed but template not updated
# BEFORE (broken — template uses 'tickets' but route now passes 'items')
return render_template("service_desk/list.html", items=tickets)

# AFTER (fixed — match variable name to what template expects)
return render_template("service_desk/list.html", tickets=tickets)
```

### 6. Verify the Fix

```bash
# 1. Regression test now passes
pytest tests/unit/test_<feature>.py::test_regression_<name> -v

# 2. Full suite passes
pytest tests/ -v

# 3. Lint and format
ruff check .
ruff format . --check

# 4. Compile check
python3 -m compileall -q app_db flask_app flask_server.py scripts
```

### 7. Document (If Security or Critical Workflow Was Affected)

Add a SPEC entry in `docs/SPECS.md`:

```
### SPEC-NNN: Regression Fix — <short description>
**Status**: Done
**Root Cause**: <what changed in commit X>
**Fix**: <what was changed>
**Tests**: <test name>
```

For trivial regressions (e.g., a typo, a switched variable name): no SPEC required.

## Regression Fix Anti-Patterns

- **Do not revert the entire commit** if it contains unrelated important changes.
- **Do not add features** while fixing the regression.
- **Do not "improve" the test** while writing it — write the minimal test that pins the broken behavior.
- **Do not skip writing the regression test** even if you already know the fix.
- **Do not assume the failing test is wrong** without investigating.

## Repository-Specific Regression Hotspots

| Area | Common Regression Cause |
|------|------------------------|
| `flask_app/routes/permissions.py` | Wrong roles in `@role_required()` tuple |
| `app_db/user_roles.py` | Role constant renamed but not updated in callers |
| `app_db/models.py` | Column renamed without updating query helpers |
| `templates/<feature>/` | Template variable renamed in route but not template |
| HTMX fragment routes | `hx-target` selector changed but fragment ID not updated |
| Notification triggers | `dispatch_notifications()` call removed during "cleanup" |
| CSRF forms | `{{ csrf_token() }}` removed during template edit |

## Done Criteria

- [ ] Failing regression test written (tests the exact broken behavior).
- [ ] Regression test FAILS before the fix.
- [ ] Minimal fix applied.
- [ ] Regression test PASSES after fix.
- [ ] Full `pytest tests/ -v` passes.
- [ ] `ruff check . && ruff format . --check` passes.
- [ ] No unrelated changes made.
