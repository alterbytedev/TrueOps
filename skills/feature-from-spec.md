# Skill: Feature From Spec

## Goal
Implement a complete new feature in TrueOps starting from a written SPEC entry in `docs/SPECS.md`, following the canonical Route → `app_db` helper → Template flow.

## When to Use
When a SPEC has been written and approved/started, and you need to turn it into working code. The spec defines the problem, the design, and the acceptance criteria — this skill defines how to execute the implementation.

## Prerequisites
- SPEC entry exists in `docs/SPECS.md` with Status = In Progress.
- SPEC contains: problem statement, proposed design (routes, DB, UI), implementation plan, acceptance criteria.
- `.venv` activated: `source .venv/bin/activate`.

## Exact Workflow Steps

### 1. Read the SPEC
```
Read docs/SPECS.md — locate the target SPEC-*.
Extract: related files, route changes, DB changes, UI changes, acceptance criteria.
```

### 2. Read CODEMAP.md
```
Read CODEMAP.md Section 12 (Duplication Prevention Map).
Confirm: no utility already exists that covers this feature's logic.
```

### 3. Generate the Implementation Plan
```
List in order:
1. app_db/<feature>.py — functions needed (list, create, get, update, delete)
2. app_db/models.py — nullable columns to add (if any)
3. flask_app/routes/<feature>.py — routes needed (GET/POST, auth, role)
4. flask_app/__init__.py — blueprint registration (if new blueprint)
5. templates/<feature>/ — page templates needed
6. static/css/<feature>.css — CSS classes needed
7. static/css/base.css — CSS import line
8. tests/unit/test_<feature>.py — functions to unit test
9. tests/integration/test_<feature>.py — permission paths to test
```

### 4. Implement DB Helper (`app_db/<feature>.py`)

- All functions: pure data operations, no Flask imports.
- Constants at top: `VALID_STATUSES = (...)`, `ALLOWED_EXTENSIONS = frozenset(...)`.
- Query functions do NOT write. Write functions do NOT return query results.
- Use ORM for simple lookups. Use `get_sql_engine()` for joins/aggregations.
- Reference: `patterns/crud-workflow.md` Step 1.

### 5. Implement ORM Model Changes (`app_db/models.py`)

- Only nullable columns: `db.Column(..., nullable=True)`.
- Add after existing columns (never reorder).
- `db.create_all()` will pick up on restart — no migration script needed.
- Reference: `patterns/data-model-evolution.md`.

### 6. Implement Blueprint (`flask_app/routes/<feature>.py`)

- `@bp.route` → `@login_required` → `@role_required(...)` — always this order.
- Validate form inputs at top of POST handlers; return early on failure.
- Call `log_audit()` for security-relevant mutations.
- Call `dispatch_notifications()` inside the request context if the spec requires it.
- Reference: `patterns/auth-protected-workflow.md`, `.cursor/rules/architecture.mdc`.

### 7. Register Blueprint (`flask_app/__init__.py`)

Add exactly 2 lines (import + register\_blueprint). Touch nothing else in the factory.

### 8. Implement Templates (`templates/<feature>/`)

- Every page template: `{% extends "base.html" %}` with correct `body_class`.
- All POST forms: `<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">`.
- HTMX fragments: no `extends`, partial HTML only.
- All icons: `<i data-lucide="name" aria-hidden="true"></i>`.
- All CSS classes: `<feature>-` prefixed.
- Reference: `.cursor/rules/feature-development.mdc`.

### 9. Implement CSS (`static/css/<feature>.css`)

- All values via `var(--token)` from `variables.css`.
- Feature-prefixed class names: `<feature>-*`.
- Import in `static/css/base.css`.
- Reference: `static/css/RULE.md`.

### 10. Write Tests

**Unit tests** (pure logic, no HTTP):
- Test helper functions with valid/invalid inputs.
- Test edge cases and boundary conditions.

**Integration tests** (HTTP + permissions):
- Anonymous → 302 redirect.
- Permitted role → 200.
- Forbidden role → 302.
- Invalid form input → error message.
- Reference: `patterns/auth-protected-workflow.md`, `.cursor/rules/testing.mdc`.

### 11. Run Verification Checklist

```bash
source .venv/bin/activate
pytest tests/ -v
ruff check .
ruff format . --check
python3 -m compileall -q app_db flask_app flask_server.py scripts
```

Resolve ALL warnings and failures before marking done.

### 12. Update SPEC

In `docs/SPECS.md` for the target SPEC:
- Fill in the Verification Evidence section.
- Check off all Acceptance Criteria.
- Set Status = Done.

## Repository Checkpoints

| Checkpoint | What to Verify |
|-----------|----------------|
| After DB helper | Unit test for at least the most complex helper function |
| After blueprint | Routes register without import errors (`python3 -m compileall`) |
| After templates | `{{ csrf_token() }}` present in all POST forms |
| After CSS | All class names use `<feature>-` prefix and `var(--token)` values |
| After tests | `pytest tests/ -v` passes |

## Common Failure Signals

- `ImportError` on startup: blueprint import has a typo or circular import.
- `BuildError` for `url_for()`: blueprint name or endpoint function name is wrong.
- `400 Bad Request` on POST: CSRF token missing in form.
- `302` where `200` expected in tests: role not in `@role_required` list.
- Template not found: path typo between `render_template()` and file location.
- `OperationalError`: column in model not in DB yet — restart app.

## Rollback Safety

All feature additions are additive. If the feature needs to be reverted:
1. Remove blueprint registration from `flask_app/__init__.py` (2 lines).
2. The blueprint file, templates, CSS, and tests can remain or be deleted.
3. Nullable ORM columns can remain (harmless) or be dropped manually.
4. No data loss risk if all columns were nullable.

## Test Expectations

After implementation:
- `pytest tests/ -v` passes (including new tests).
- New unit tests cover: at least the most complex helper function.
- New integration tests cover: anonymous → 302, permitted role → 200, forbidden role → 302.

## Observability / Logging Checks

- `INFO` log present for resource create/modify events.
- `log_audit()` called for security-relevant mutations.
- `WARNING` log present for unexpected-but-handled states (e.g., item not found).

## Done Criteria

- [ ] All acceptance criteria in the SPEC are met.
- [ ] `pytest tests/ -v` passes.
- [ ] `ruff check . && ruff format . --check` passes.
- [ ] `python3 -m compileall` passes.
- [ ] SPEC status updated to Done with verification evidence.
- [ ] No `print()` statements remain.
- [ ] No hardcoded secrets or role strings outside `user_roles.py`.
