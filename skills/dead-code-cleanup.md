# Skill: Dead Code Cleanup

## Goal
Safely identify, verify, and remove dead code (unused routes, unreferenced helpers, orphaned templates, unused CSS classes) without impacting any live functionality.

## When to Use
- A feature was removed but its files/functions/routes were left behind.
- A helper function is no longer called from any route.
- A template file is never rendered by any `render_template()` call.
- A CSS class is defined but never used in any template.
- A model field is populated but never read.

## Governing Principle
**Verify before deleting.** Dead code that appears unused may still be referenced dynamically (via `url_for()` string literals, template inheritance, or `getattr()` patterns). Grep every potential reference before removing.

## Prerequisites
- `.venv` activated: `source .venv/bin/activate`.
- `pytest tests/ -v` passes clean before starting.
- Understand that TrueOps uses `url_for()` heavily — a route with no direct template reference may still be called via `url_for("blueprint.function_name")`.

## Step 1: Create a SPEC Entry

Dead code cleanup is always SPEC-worthy — it touches multiple files and is hard to reverse:

```
### SPEC-NNN: Remove dead code — <short description>
**Status**: In Progress
**Scope**: <list files and functions to investigate>
**Pre-condition**: Tests pass before ANY deletion
**Rollback**: git revert or restore from git history
```

## Step 2: Identify Candidates

### Unused Route Functions
```bash
# Find all route function names in a blueprint
grep -n "^def " flask_app/routes/<feature>.py

# For each function: search all callers
grep -rn "url_for.*<function_name>" templates/ flask_app/ tests/ streamlit_pages/
```

If `url_for("blueprint.<function_name>")` returns zero results → candidate for removal.

### Unreferenced `app_db` Helpers
```bash
# Find all top-level functions in a helper module
grep -n "^def " app_db/<feature>.py

# For each: find callers
grep -rn "<function_name>" flask_app/ app_db/ tests/ scripts/
```

If no results outside its own file → candidate for removal.

### Orphaned Templates
```bash
# Find all render_template calls across routes
grep -rn "render_template" flask_app/routes/ | grep "<feature>"

# Cross-reference against templates/<feature>/
ls templates/<feature>/
```

Template files listed in `templates/<feature>/` that never appear in any `render_template(...)` call → candidates.

### Unused CSS Classes
```bash
# Find all class names defined in a CSS file
grep -n "^\." static/css/<feature>.css | awk '{print $1}'

# For each: check template usage
grep -rn "<class_name>" templates/
```

Note: CSS cleanup is lower risk than code cleanup but still requires grep verification.

### Unused Model Fields
```bash
# Find all column definitions
grep -n "Column" app_db/models.py | grep <ModelName>

# For each field not in an obvious relationship: search for reads
grep -rn "<field_name>" flask_app/ app_db/ templates/ tests/
```

Columns with zero reads outside `models.py` are candidates. Do NOT drop columns without the two-step soft-delete approach in `skills/migration-safety.md`.

## Step 3: Verify Zero Live References

Before deleting anything, run a comprehensive search:

```bash
# Broad search for any reference to the candidate
grep -rn "<candidate_name>" . \
  --include="*.py" \
  --include="*.html" \
  --include="*.css" \
  --include="*.js" \
  --include="*.md"
```

Also check:
- `{% include "..." %}` or `{% extends "..." %}` template inheritance references.
- Dynamic `getattr(module, func_name)` patterns in scripts.
- HTMX `hx-get`/`hx-post` hardcoded URL paths in templates.

```bash
grep -rn '"/path/to/old-route' templates/
```

### Safe to delete: Zero external references found.
### Defer or keep: Any reference found — do not delete.

## Step 4: Delete in Small, Atomic Steps

Delete ONE thing at a time. Run tests after each deletion.

**Order of operations (safest first):**
1. Template file (safest — causes a runtime error if still used, not a silent bug).
2. CSS class (safest — no functional impact).
3. Route function (causes BuildError in `url_for()` if missed any caller).
4. `app_db` helper function (causes NameError/AttributeError if missed any caller).
5. Model field (requires migration — do last, use soft-delete approach).

```bash
# After each deletion
pytest tests/ -v
# If any test fails — restore the deleted item immediately
```

## Step 5: Remove Blueprint Registration if Entire Blueprint Removed

If an entire blueprint is removed:

```bash
# Find its registration in the factory
grep -n "<blueprint_name>" flask_app/__init__.py
```

Remove the `app.register_blueprint(...)` call and the import.

## Step 6: Remove CSS Import if Entire CSS File Removed

```bash
grep -n "@import.*<feature>.css" static/css/base.css
```

Remove the `@import` line for the deleted CSS file.

## Step 7: Final Verification

```bash
pytest tests/ -v
ruff check .
ruff format . --check
python3 -m compileall -q app_db flask_app flask_server.py scripts
```

Also: start the Flask app manually and navigate to affected areas to confirm no runtime errors.

## Step 8: Update SPEC

Mark the SPEC as Done with evidence:

```
### SPEC-NNN: Remove dead code — <short description>
**Status**: Done
**Removed**: <list of removed items>
**Tests**: All passing after removal
**Verification**: App starts, no runtime errors on affected routes
```

## Anti-Patterns

- **Never delete based on grep of a single directory** — check all: `flask_app/`, `app_db/`, `templates/`, `tests/`, `streamlit_pages/`, `scripts/`.
- **Never batch-delete multiple items without testing between** — you'll have trouble isolating which deletion caused a test failure.
- **Never drop a DB column in the same commit as removing the Python code** — two-step approach only.
- **Never delete a file that's referenced via `{% extends %}` or `{% include %}`** — Jinja2 template inheritance is not covered by a Python search.

## Done Criteria

- [ ] SPEC entry created for non-trivial cleanup.
- [ ] Pre-deletion grep confirms zero live references.
- [ ] Items deleted one at a time with `pytest tests/ -v` after each.
- [ ] No new test failures introduced.
- [ ] Blueprint registration removed if entire blueprint removed.
- [ ] CSS import removed if entire CSS file removed.
- [ ] SPEC updated with Done status and evidence.
- [ ] App starts without runtime errors.
