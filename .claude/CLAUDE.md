# Claude Code Guide for TrueOps

This guide synthesizes the project rules from `.cursor/rules/` into actionable instructions for Claude Code. Read this before every task.

---

## Quick Start

1. **Always check AGENTS.md first** — it's the source of truth for project structure, workflows, and high-signal files.
2. **Write SPEC before code** — non-trivial changes require a SPEC entry in `docs/SPECS.md`.
3. **Follow the blueprint → app_db → ORM → template flow** — never skip layers.
4. **Test before claiming done** — unit tests, integration tests, or manual verification in a browser.

---

## Architecture: The Three Layers

### Request Flow
```
HTTP Request
  ↓
Blueprint route (flask_app/routes/<feature>.py)
  ├─ @login_required
  ├─ @role_required(...)
  ↓
app_db helper (app_db/<feature>.py)
  ├─ Query functions (read data)
  ├─ Write functions (create/update/delete)
  ├─ Pure data operations (no Flask context)
  ↓
ORM (SQLAlchemy) or Raw SQL (get_sql_engine())
  ↓
render_template(...) or redirect(...)
  ↓
HTTP Response
```

**Key Rule:** Never skip layers. Never add layers.

### Layer Responsibilities

#### Blueprint (flask_app/routes/<feature>.py)
- HTTP route definitions
- Permission checks (`@login_required`, `@role_required`)
- Request form parsing
- Input validation (e.g., non-empty check, length limits)
- Flash messages for user feedback
- Calling `app_db` helpers
- Template rendering or redirects
- Audit logging for security events

#### app_db Helper (app_db/<feature>.py)
- Pure data functions (no Flask imports, no `current_user`)
- Separate query functions (read-only, return data)
- Separate write functions (create/update/delete, return new/updated data)
- Constants at module top (`VALID_STATUSES`, `ALLOWED_EXTENSIONS`)
- Private helpers prefixed with `_`
- Use ORM for simple CRUD, raw SQL for complex joins/aggregations

#### ORM Models (app_db/models.py)
- Core models only
- New columns must be **nullable** (safe additive migration)
- Never drop or rename columns without explicit migration plan

---

## Feature Development Workflow

### Step 1: Write SPEC in docs/SPECS.md
```markdown
## Feature: [Name]

**Owner:** [Your name]
**Status:** Draft
**Related Files:** [Exhaustive list]

### Problem Statement
[What problem does this solve?]

### Goals
- [Goal 1]
- [Goal 2]

### Non-Goals
- [What's explicitly out of scope?]

### Implementation Plan
1. [Step 1 — which file]
2. [Step 2 — which file]

### Acceptance Criteria
- [ ] [Observable, testable criterion 1]
- [ ] [Observable, testable criterion 2]

### Verification Evidence
[Record evidence after implementation]
```

### Step 2: Create the app_db Helper (app_db/<feature>.py)
```python
# Pure data functions, no Flask
VALID_STATUSES = ("draft", "submitted", "approved", "rejected")

def create_item(title: str, user_id: int) -> Item:
    """Create a new item. Returns the created Item."""
    item = Item(title=title, created_by=user_id)
    db.session.add(item)
    db.session.commit()
    return item

def get_item_by_id(item_id: int) -> Item | None:
    """Return the item or None if not found."""
    return Item.query.get(item_id)

def list_items(status: str | None = None) -> list[Item]:
    """Return all items, optionally filtered by status."""
    q = Item.query
    if status and status in VALID_STATUSES:
        q = q.filter_by(status=status)
    return q.order_by(Item.created_at.desc()).all()
```

### Step 3: Create the Blueprint (flask_app/routes/<feature>.py)
```python
"""Feature blueprint — [one-line description]."""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app_db.<feature> import create_item, get_item_by_id, list_items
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

### Step 4: Register in flask_app/__init__.py
```python
from flask_app.routes.<feature> import bp as <feature>_bp

# ...
app.register_blueprint(<feature>_bp)
```

### Step 5: Create Templates (templates/<feature>/index.html)
```html
{% extends "base.html" %}
{% block title %}<Feature> — TrueOps{% endblock %}
{% block body_class %}content-top <feature>-index-page{% endblock %}

{% block content %}
<div class="container page-content-full">
  <div class="crud-panel">
    <div class="crud-panel-header">
      <h1 class="crud-panel-title"><Feature> Items</h1>
      <a href="{{ url_for('<feature>.create_form') }}" class="btn btn-primary">+ New Item</a>
    </div>
    <div class="crud-panel-body">
      {% for item in items %}
      <div class="<feature>-item">{{ item.title }}</div>
      {% else %}
      <p class="crud-panel-empty">No items yet.</p>
      {% endfor %}
    </div>
  </div>
</div>
{% endblock %}
```

### Step 6: Create CSS Module (static/css/<feature>.css)
```css
/* Styles for <Feature> pages. Classes are namespaced with <feature>- prefix. */

.<feature>-index-page { /* styles */ }
.<feature>-item { /* styles */ }
```

Register in `static/css/base.css`:
```css
@import url('./<feature>.css');
```

### Step 7: Write Tests
```python
# tests/integration/test_<feature>.py
def test_index_requires_login(client):
    response = client.get("/<feature>")
    assert response.status_code == 302  # redirect to login

def test_create_succeeds_for_editor(app, client):
    with client.session_transaction() as sess:
        sess["_user_id"] = "1"  # editor
    response = client.post("/<feature>/create", 
                          data={"title": "test"},
                          follow_redirects=True)
    assert response.status_code == 200
    assert "Item created" in response.data.decode()
```

### Step 8: Run Verification
```bash
pytest tests/ -v
ruff check .
ruff format . --check
python3 -m compileall -q app_db flask_app flask_server.py scripts
```

### Step 9: Update SPEC — Mark Done
Record evidence in the SPEC's Verification Evidence section, then mark status as Done.

---

## Key Anti-Patterns (Never Do These)

### Architecture
- ❌ Service layer between routes and `app_db` helpers
- ❌ Flask `g` object for passing data between functions
- ❌ `asyncio` or `aiohttp` in route handlers
- ❌ Hardcoded role strings outside `app_db/user_roles.py`
- ❌ Raw SQL outside `app_db/*.py`
- ❌ Direct `create_engine()` calls (use `get_sql_engine()`)

### Code Quality
- ❌ `print()` statements (use `app.logger` or `logging.getLogger(__name__)`)
- ❌ Functions with no clear name (avoid `do_stuff()`, `process()`, `handle()`)
- ❌ Functions that do more than one thing (>15 lines)
- ❌ Writing code before a SPEC for non-trivial changes
- ❌ Combining refactoring with feature work in the same commit

### Refactoring
- ❌ Modernizing working code for style
- ❌ Introducing abstractions "for future flexibility"
- ❌ Restructuring modules without stability benefit
- ❌ Scope creep (touching adjacent code while implementing a feature)

### Database
- ❌ Adding non-nullable columns to existing tables
- ❌ Dropping or renaming columns without explicit migration plan
- ❌ Skipping `db.create_all()` in deployment

---

## Logging & Observability

### Always Use Structured Logging

```python
# In flask_app/routes/*.py (inside request context)
from flask import current_app
current_app.logger.info(f"Ticket {ticket.id} status changed to {new_status!r}")
current_app.logger.warning(f"SLA breach detected for ticket {ticket.id}")

# In app_db/*.py (outside request context)
import logging
logger = logging.getLogger(__name__)
logger.debug(f"Query returned {len(rows)} rows for org_id={org_id}")
```

### Log Levels
| Level | When | Example |
|-------|------|---------|
| DEBUG | Diagnostic data, branch decisions | Query results, parameter values |
| INFO | Significant state changes | Ticket created, user role changed |
| WARNING | Unexpected-but-handled states | SLA breach, file not found |
| ERROR | Caught exceptions requiring investigation | DB connection failure |

### Audit Logging (Security Events)

Use `log_audit()` from `app_db/audit.py`:

```python
from app_db.audit import log_audit

log_audit(
    action="user.create",
    resource_type="user",
    resource_id=user.id,
    details=f"Admin created user '{username}' with role '{role}'",
)
```

**Always audit:**
- User create/edit/delete
- Role changes
- Password changes
- Settings changes
- Security-relevant mutations

---

## Testing

### When to Write Tests

**Write tests for:**
- Complex business logic with multiple code paths
- Permission and role boundaries
- Security-sensitive flows
- Data transformation risks
- Critical business workflows

**Skip tests for:**
- Direct ORM query wrappers with no branching
- Read-only configuration loading
- Python stdlib behavior
- Template rendering of static content

### Test Pattern

```python
# tests/unit/test_<feature>.py — no HTTP, pure function logic
def test_valid_input_returns_expected():
    result = function_to_test(valid_input)
    assert result == expected_value

# tests/integration/test_<feature>.py — HTTP requests, routes, permissions
def test_create_requires_login(client):
    response = client.post("/feature/create", data={"title": "test"})
    assert response.status_code == 302

def test_create_succeeds_for_permitted_role(app, client):
    with client.session_transaction() as sess:
        sess["_user_id"] = "1"  # admin
    response = client.post("/feature/create", data={"title": "test"},
                          follow_redirects=True)
    assert response.status_code == 200
```

### Running Tests
```bash
pytest tests/ -v                          # all tests
pytest tests/unit/ -v                     # unit only
pytest tests/integration/ -v              # integration only
pytest -k "test_admin" -v                 # filter by name
```

---

## Alpine.js & HTMX Rules

### Alpine.js Pattern

**Rule:** Any element using `@click`, `x-model`, or other Alpine directives needs a parent with `x-data`.

```html
<!-- ✅ CORRECT — parent has x-data -->
<div x-data="{ open: false }">
  <button @click="open = !open">Toggle</button>
  <div x-show="open">Content</div>
</div>

<!-- ❌ WRONG — no x-data context -->
<button @click="doSomething()">This won't work</button>
```

### HTMX Fragment Pattern

```html
<!-- Parent template -->
<div id="feature-list"
     hx-get="{{ url_for('feature.list_fragment') }}"
     hx-trigger="load"
     hx-target="#feature-list"
     hx-swap="innerHTML">
  Loading...
</div>

<!-- Route handler -->
@bp.route("/feature/fragments/list")
def list_fragment():
    items = list_items()
    return render_template("feature/_fragment_list.html", items=items)
```

---

## Performance Rules

### Use ORM For
- Simple CRUD: `Model.query.get(id)`, `Model.query.filter_by(...).all()`
- Single-table reads/writes
- No complex joins

### Use Raw SQL For
- Multi-table joins with aggregations
- Reporting queries (dashboards)
- Bulk operations where ORM overhead matters

```python
from app_db import get_sql_engine
from sqlalchemy import text

with get_sql_engine().connect() as conn:
    rows = conn.execute(text("""
        SELECT t.id, t.title, COUNT(c.id) AS count
        FROM tickets t
        LEFT JOIN comments c ON c.ticket_id = t.id
        GROUP BY t.id
    """)).mappings().all()
```

### Always Paginate
```python
page = request.args.get("page", 1, type=int)
pagination = Ticket.query.paginate(page=page, per_page=50)
```

### Prevent N+1
```python
from sqlalchemy.orm import joinedload

tickets = (
    ServiceDeskTicket.query
    .options(joinedload(ServiceDeskTicket.assignee))
    .all()
)
```

---

## Frontend: Forms, Modals, Validation

### Form Submission Rules
1. Always include `{{ csrf_token() }}` as hidden input
2. Use `@click` with Alpine.js to show/hide modals
3. Redirect on successful submission
4. Reopen modal on validation error with `open=<modalId>` query param

### Modal Pattern (using app-modal component)
```html
<!-- Button to open modal (needs x-data parent) -->
<div x-data="{}">
  <button @click="AppModal.open('editModal')" class="btn btn-primary">Edit</button>
</div>

<!-- Modal definition -->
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

---

## Debugging Hotspots

| Issue | Where to Look |
|-------|--------------|
| 400 on POST form | Missing `{{ csrf_token() }}` |
| 302 redirect on protected route | `@login_required` / `@role_required` — check session, role |
| DB column missing | Add nullable column to `models.py`, restart |
| Modal doesn't open | Missing `x-data` on parent, or typo in `AppModal.open('id')` |
| Combobox not working | Missing `x-data` on form containing combobox |
| HTMX fragment returns full page | Check `hx-target` selector, `hx-swap` value |
| File upload rejected | Check extension allowlist, `MAX_ATTACHMENT_UPLOAD_BYTES` |

---

## Common Git Workflow

```bash
# Create feature branch
git checkout -b feature/my-feature

# After changes, create commit
git add flask_app/ app_db/ templates/
git commit -m "feature: add new feature

- Created app_db helper
- Added blueprint routes
- Created templates

Fixes #123"

# Push and create PR
git push -u origin feature/my-feature
gh pr create --title "feature: add new feature" --body "Description"
```

---

## Minimal Safe Refactoring Checklist

Before refactoring, complete this:

- [ ] Write SPEC with explicit goals and non-goals
- [ ] List every call site for code being changed
- [ ] Make the minimal change (rename, extract, move)
- [ ] Update all call sites in the same commit
- [ ] Run full test suite
- [ ] Do not combine with feature work

---

## Verification Checklist (Before Marking Done)

- [ ] Feature works in browser (manual test)
- [ ] All inputs are validated
- [ ] Error messages are user-friendly
- [ ] Permissions are enforced (`@role_required`)
- [ ] Audit logging is in place (if security-relevant)
- [ ] No hardcoded role strings
- [ ] Tests pass: `pytest tests/ -v`
- [ ] Code quality: `ruff check .`, `ruff format . --check`
- [ ] Compiles: `python3 -m compileall -q app_db flask_app`
- [ ] SPEC updated with verification evidence
- [ ] Status marked Done in SPEC

---

## AGENTS.md is the Source of Truth

This guide is a summary. For deep dives on architecture, file maps, and workflow details, consult **AGENTS.md** at the repository root.

Key sections in AGENTS.md:
- Project structure and file map
- Blueprint list and high-signal routes
- Database models and relationships
- Roles and permissions system
- UI and security rules
- Testing commands and fixtures

---

## Implemented Features

### Client-Side DateTime Formatting for Notifications

**Location:** `docs/features/client-datetime-notifications/`

Notifications now display dates and times in the user's local browser timezone instead of server timezone.

**Key Changes:**
- `flask_app/routes/notifications.py` - Modified `_format_notification_dates()` to output ISO format
- `static/js/utils.js` - NEW client-side datetime formatting utility
- `templates/base.html` - Added utils.js include
- `templates/notifications/_panel_list.html` - Updated to use `data-datetime` attribute
- `templates/notifications/index.html` - Updated to use `data-datetime` attribute

**How to Use in New Code:**
```html
<span data-datetime="{{ timestamp_iso }}">{{ timestamp_iso }}</span>
```

**Documentation:** See `docs/features/client-datetime-notifications/README.md` for complete reference.

### Dynamic RBAC System (Role-Based Access Control)

**Location:** See SPEC-RBAC-001 in `docs/SPECS.md`

Administrators can now manage role permissions dynamically through a web UI without code deployments.

**Architecture:**
- **Database Layer** (`app_db/rbac.py`) — 11 system capabilities, custom role support, atomic updates
- **ORM Models** (`app_db/models.py`) — `RBACCapability` and `RBACRoleCapability` tables
- **Admin Routes** (`flask_app/routes/admin_rbac.py`) — 4 endpoints: view matrix, create/delete roles, update capabilities
- **User Roles Integration** (`app_db/user_roles.py`) — All 11 permission helpers delegate to DB with frozenset fallback

**Key Features:**
- Admin role is indestructible and unrestricted
- Custom roles can be created and deleted (with user count guards)
- Capabilities are atomic per-role updates
- All changes are audit-logged
- Backward compatible: DB failures fall back to hardcoded frozensets
- Responsive UI matrix with Alpine.js modals

**How to Use in New Code:**
```python
# Query role capabilities
from app_db.rbac import get_role_capabilities
caps = get_role_capabilities("editor")  # Returns frozenset of capability keys

# Check if role has capability (in routes/templates)
if can_manage_docs(role):  # Already delegates to DB
    # ...

# Admin UI: navigate to /admin/rbac to manage permissions
```

**Files:**
- Core: `app_db/rbac.py`, `flask_app/routes/admin_rbac.py`
- UI: `templates/admin/rbac.html`, `static/css/rbac.css`
- Tests: `tests/unit/test_rbac.py`, `tests/integration/test_admin_rbac.py`
- Spec: SPEC-RBAC-001 in `docs/SPECS.md`

---

Last Updated: 2026-04-16
