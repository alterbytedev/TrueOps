# TrueOps Quick Reference

One-page checklist for rapid feature development.

## Before You Code

- [ ] Read AGENTS.md for project context
- [ ] Write SPEC in `docs/SPECS.md` for non-trivial changes
- [ ] Define the request flow (which files change?)

## The Three-Layer Architecture

```
Flask Route
  ↓ @login_required, @role_required
App Helper (app_db)
  ↓ Pure data functions
ORM / Raw SQL
  ↓
render_template() or redirect()
```

## Feature Checklist (In Order)

1. **SPEC** → `docs/SPECS.md` (problem, goals, plan, acceptance criteria)
2. **app_db helper** → `app_db/<feature>.py` (pure data functions)
3. **Blueprint** → `flask_app/routes/<feature>.py` (@login_required, @role_required)
4. **Register** → `flask_app/__init__.py` (register_blueprint)
5. **Templates** → `templates/<feature>/` (extend base.html)
6. **CSS** → `static/css/<feature>.css` (namespaced classes, import in base.css)
7. **Tests** → `tests/unit/` and `tests/integration/`
8. **Verify** → pytest, ruff, compileall
9. **Update SPEC** → Record evidence, mark Done

## Blueprint Template

```python
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from app_db.<feature> import create_item, list_items
from flask_app.routes.permissions import role_required

bp = Blueprint("<feature>", __name__)

@bp.route("/<feature>")
@login_required
@role_required("viewer", "editor", "admin")
def index():
    items = list_items()
    return render_template("<feature>/index.html", items=items)

@bp.route("/<feature>/create", methods=["POST"])
@login_required
@role_required("editor", "admin")
def create():
    title = request.form.get("title", "").strip()
    if not title:
        flash("Title is required.")
        return redirect(url_for("<feature>.index"))
    create_item(title=title, user_id=current_user.id)
    flash("Item created.")
    return redirect(url_for("<feature>.index"))
```

## app_db Helper Template

```python
# Constants first
VALID_STATUSES = ("draft", "submitted", "approved")

# Read functions (no writes)
def get_item_by_id(item_id: int):
    return Item.query.get(item_id)

def list_items(status: str | None = None):
    q = Item.query
    if status in VALID_STATUSES:
        q = q.filter_by(status=status)
    return q.order_by(Item.created_at.desc()).all()

# Write functions (separate from reads)
def create_item(title: str, user_id: int) -> Item:
    item = Item(title=title, created_by=user_id)
    db.session.add(item)
    db.session.commit()
    return item

# Private helpers
def _parse_status(raw: str) -> str | None:
    ...
```

## Alpine.js Rules

- ✅ Parent has `x-data="{}"` → child can use `@click`, `x-model`
- ❌ No `x-data` on parent → directives silently fail

```html
<!-- GOOD -->
<div x-data="{}">
  <button @click="AppModal.open('editModal')">Edit</button>
</div>

<!-- BAD — won't work -->
<button @click="AppModal.open('editModal')">Edit</button>
```

## Logging

```python
# Use structured logging, never print()

# In routes (request context)
from flask import current_app
current_app.logger.info(f"Item {item.id} created by user {user.id}")
current_app.logger.warning(f"SLA breach for ticket {ticket_id}")

# In app_db (module level)
import logging
logger = logging.getLogger(__name__)
logger.debug(f"Query returned {len(rows)} rows")
```

## Audit Logging (Security Events)

```python
from app_db.audit import log_audit

log_audit(
    action="user.create",
    resource_type="user",
    resource_id=user.id,
    details=f"Admin created user '{username}'",
)
```

**Always audit:** user CRUD, role changes, password changes, settings changes.

## Testing

```python
# tests/integration/test_<feature>.py

def test_index_requires_login(client):
    response = client.get("/<feature>")
    assert response.status_code == 302

def test_create_succeeds_for_editor(app, client):
    with client.session_transaction() as sess:
        sess["_user_id"] = "1"  # editor
    response = client.post("/<feature>/create", 
                          data={"title": "test"},
                          follow_redirects=True)
    assert response.status_code == 200
    assert "created" in response.data.decode()

# Run tests
# pytest tests/ -v
```

## Form + Modal Pattern

```html
<!-- Open modal (needs x-data parent) -->
<div x-data="{}">
  <button @click="AppModal.open('editModal')" class="btn btn-primary">Edit</button>
</div>

<!-- Modal -->
{% call modal('editModal') %}
  <h2>Edit Item</h2>
  <form id="editForm" action="{{ url_for('feature.edit') }}" method="POST" x-data="{}">
    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
    <input type="text" name="title" required>
    <button type="submit">Save</button>
    <button type="button" @click="AppModal.close('editModal')">Cancel</button>
  </form>
{% endcall %}
```

## Verification Checklist

- [ ] Manual test in browser (golden path)
- [ ] All inputs validated
- [ ] Error messages user-friendly
- [ ] Permissions enforced (`@role_required`)
- [ ] Audit logging in place (if security-relevant)
- [ ] Tests pass: `pytest tests/ -v`
- [ ] Code clean: `ruff check .`, `ruff format . --check`
- [ ] Compiles: `python3 -m compileall -q app_db flask_app`

## Never Do

❌ Skip layers (route → app_db → ORM)
❌ Add service layer
❌ Use Flask `g` object
❌ Write `print()` (use logger)
❌ Hardcode role strings (use `app_db/user_roles.py`)
❌ Raw SQL outside `app_db/`
❌ Non-nullable DB columns
❌ Code before SPEC (for non-trivial changes)
❌ Combine refactoring with features in same commit

## Quick Commands

```bash
# Run all tests
pytest tests/ -v

# Run unit tests only
pytest tests/unit/ -v

# Run integration tests only
pytest tests/integration/ -v

# Format and check code
ruff check .
ruff format .

# Check Python syntax
python3 -m compileall -q app_db flask_app

# Create feature branch
git checkout -b feature/my-feature

# Push and create PR
git push -u origin feature/my-feature
gh pr create --title "feature: title" --body "description"
```

## Debugging Hotspots

| Problem | Check |
|---------|-------|
| 400 on form POST | Missing `{{ csrf_token() }}` |
| 302 redirect | `@login_required` or `@role_required` — check session |
| Modal doesn't open | Missing `x-data` on parent |
| Combobox broken | Missing `x-data` on form |
| HTMX returns full page | Wrong `hx-target`, wrong `hx-swap` |
| DB column missing | Add nullable column, restart app |

---

**For detailed rules:** Read `.claude/CLAUDE.md` or `.cursor/rules/`
**For project context:** Read `AGENTS.md` at repo root
