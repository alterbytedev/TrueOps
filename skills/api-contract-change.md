# Skill: API Contract Change

## Goal
Safely change the request/response contract of a route (URL, HTTP method, form fields, JSON shape, query parameters) without breaking existing callers.

## When to Use
- A route URL needs to change.
- A form field name is being renamed.
- A JSON response shape is changing (HTMX fragment caller, Streamlit client).
- A required parameter is being added to an existing route.
- An endpoint is being deprecated and a new one will replace it.

## Governing Principle
**Find every caller before changing anything.** Routes in TrueOps are called from templates (HTMX, plain forms, `url_for()`), other routes (redirects), Streamlit pages, and tests. All must be updated atomically.

## Prerequisites
- `.venv` activated: `source .venv/bin/activate`.
- Identify the route to change by its URL path and blueprint name.
- Know all consumers: templates, HTMX targets, Streamlit, tests.

## Step 1: Find Every Caller

### Templates using `url_for()`
```bash
grep -rn "url_for.*<blueprint_name>\.<function_name>" templates/ flask_app/
```

### HTMX callers (`hx-get`, `hx-post`, `hx-put`, `hx-delete`)
```bash
grep -rn 'hx-get\|hx-post\|hx-put\|hx-delete' templates/<feature>/
```

Look for hardcoded URL paths like `hx-get="/tickets/123/edit"` or dynamic ones like `hx-get="{{ url_for(...) }}"`.

### Form `action=` attributes
```bash
grep -rn 'action=' templates/<feature>/
```

### Redirect callers inside routes
```bash
grep -rn "redirect.*url_for.*<function_name>" flask_app/routes/
```

### Streamlit pages querying Flask routes
```bash
grep -rn "requests.get\|requests.post\|http://localhost" streamlit_pages/
```

### Test callers
```bash
grep -rn '"/path/to/route\|url_for.*<function_name>' tests/
```

Build a complete list before touching the route.

## Step 2: Choose the Change Strategy

| Change Type | Strategy |
|-------------|---------|
| URL path change | Use both old + new paths during transition, deprecate old |
| Form field rename | Add code to accept both old and new field name during transition |
| New required param | Make it optional with a safe default first |
| Response format change | Check all HTMX `hx-target` selectors and update templates |
| Route deletion | Deprecate → log warning → remove in next release |

## Step 3: For URL Path Changes — Two-Step Migration

**Phase 1 — Add the new route, keep the old (deploy):**
```python
# OLD route — keep, add deprecation redirect
@bp.route("/old-path")
@login_required
def old_view():
    current_app.logger.warning("Deprecated route /old-path accessed, redirect to /new-path")
    return redirect(url_for("<blueprint>.<new_function_name>"))


# NEW route — canonical going forward
@bp.route("/new-path")
@login_required
def new_view():
    ...
```

**Phase 2 — Update all callers (in the same release if possible):**
Update every template, test, and direct caller to use the new URL.

**Phase 3 — Remove the old route (next release after all callers updated).**

## Step 4: For Form Field Renames

```python
# During transition — accept both names
old_field = request.form.get("old_field_name")
new_field = request.form.get("new_field_name")
title = new_field or old_field  # Prefer new, fall back to old
```

Update all templates in the same commit to use the new field name.
Remove the backward-compat fallback in the next release.

## Step 5: For HTMX Fragment Contract Changes

If a fragment route changes its response HTML structure (e.g., a `<div id="X">` is renamed):

```bash
# Find all hx-target selectors referencing this fragment
grep -rn 'hx-target.*X\|hx-swap-oob' templates/
```

Update the `hx-target` in the calling template to match the new HTML structure.

Verify the HTMX fragment is still working by loading the page and triggering the HTMX action.

## Step 6: Update Tests

After updating callers:
```python
# Old test pattern — update URL
def test_old_view():
    response = client.get("/old-path")  # Update to "/new-path"
    assert response.status_code == 200
```

Verify no test still references the old URL (unless testing the redirect):
```bash
grep -rn '"/old-path' tests/
```

## Step 7: Verify

```bash
pytest tests/ -v
ruff check .
ruff format . --check
python3 -m compileall -q app_db flask_app flask_server.py scripts
```

Check that:
- No old URL references remain (unless intentional as redirect tests).
- All callers use the new URL/field/structure.
- HTMX fragments render correctly.

## Step 8: Create SPEC Entry

API contract changes are always SPEC-worthy (they affect multiple files):

```
### SPEC-NNN: Rename Route /old-path → /new-path
**Status**: Done
**Motivation**: <reason for change>
**Affected callers**: <list all updated files>
**Rollback path**: Revert route to /old-path if any caller was missed
```

## Anti-Patterns

- **Do not rename a route URL without updating all `url_for()` callers** — Flask will raise `BuildError` at runtime.
- **Do not change an HTMX response structure without updating the `hx-target` selector** — HTMX swap will fail silently.
- **Do not remove a form field name from the server without updating all templates** — field will silently become `None`.
- **Do not skip tests when changing route contracts** — your tests are the contract specification.

## Done Criteria

- [ ] All callers identified via grep (templates, routes, tests, Streamlit).
- [ ] Contract change applied to route and all callers atomically.
- [ ] Deprecated route (if kept) logs a warning on access.
- [ ] HTMX `hx-target` selectors updated if response structure changed.
- [ ] Tests updated to use new URL / field names.
- [ ] `pytest tests/ -v` passes.
- [ ] No old URL/field references remain (grep confirms).
- [ ] SPEC entry created.
