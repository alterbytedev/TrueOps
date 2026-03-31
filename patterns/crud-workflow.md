# Pattern: CRUD Feature Workflow

## When to Use
When adding a complete create/read/update/delete feature with an index list, detail view, create form, edit form, and delete action. Examples: organizations, change requests, service desk tickets, shift templates.

## Required Files

| File | Role |
|------|------|
| `app_db/<feature>.py` | DB helper functions |
| `app_db/models.py` | ORM model (if new table) |
| `flask_app/routes/<feature>.py` | Blueprint + route handlers |
| `flask_app/__init__.py` | Blueprint registration |
| `templates/<feature>/index.html` | List view |
| `templates/<feature>/create.html` | Create form |
| `templates/<feature>/view.html` | Detail view |
| `templates/<feature>/edit.html` | Edit form |
| `static/css/<feature>.css` | Feature CSS |
| `static/css/base.css` | CSS import registration |
| `tests/unit/test_<feature>.py` | Unit tests for helper logic |
| `tests/integration/test_<feature>.py` | HTTP + permission tests |

## Safest Insertion Points

- DB helper: `app_db/<feature>.py` (new file, no dependencies on other feature modules).
- ORM model: add to `app_db/models.py` after existing models.
- Blueprint: `flask_app/routes/<feature>.py` (new file).
- Registration: 2 lines added to `flask_app/__init__.py` (import + `register_blueprint()`).
- CSS: new file + one `@import` line in `base.css`.

## Step-by-Step Implementation

### Step 1: DB Helper (`app_db/<feature>.py`)

```python
"""<Feature> data access helpers."""
from __future__ import annotations

from app_db.base import db
from app_db.models import <Model>

VALID_STATUSES = ("draft", "active", "archived")


def list_items(status: str | None = None) -> list[<Model>]:
    q = <Model>.query.order_by(<Model>.created_at.desc())
    if status:
        q = q.filter_by(status=status)
    return q.all()


def get_item_by_id(item_id: int) -> <Model> | None:
    return <Model>.query.get(item_id)


def create_item(*, title: str, user_id: int) -> <Model>:
    item = <Model>(title=title, created_by=user_id)
    db.session.add(item)
    db.session.commit()
    return item


def update_item(item_id: int, *, title: str) -> <Model> | None:
    item = get_item_by_id(item_id)
    if item is None:
        return None
    item.title = title
    db.session.commit()
    return item


def delete_item(item_id: int) -> bool:
    item = get_item_by_id(item_id)
    if item is None:
        return False
    db.session.delete(item)
    db.session.commit()
    return True
```

### Step 2: ORM Model (`app_db/models.py`)

```python
class <Model>(db.Model):
    __tablename__ = "<feature>_items"

    id: int = db.Column(db.Integer, primary_key=True)
    title: str = db.Column(db.String(200), nullable=False)
    status: str = db.Column(db.String(32), nullable=False, default="draft")
    created_by: int = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now())
    updated_at = db.Column(db.DateTime(timezone=True), onupdate=db.func.now(), nullable=True)
```

### Step 3: Blueprint (`flask_app/routes/<feature>.py`)

```python
"""<Feature> blueprint."""
from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app_db.<feature> import (
    create_item, delete_item, get_item_by_id, list_items, update_item,
)
from flask_app.routes.permissions import role_required

bp = Blueprint("<feature>", __name__)

_READ_ROLES = ("viewer", "operator", "editor", "admin")
_WRITE_ROLES = ("editor", "admin")


@bp.route("/<feature>")
@login_required
@role_required(*_READ_ROLES)
def index():
    items = list_items()
    return render_template("<feature>/index.html", items=items)


@bp.route("/<feature>/create", methods=["GET", "POST"])
@login_required
@role_required(*_WRITE_ROLES)
def create():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        if not title:
            flash("Title is required.")
            return redirect(url_for("<feature>.create"))
        create_item(title=title, user_id=current_user.id)
        flash("Item created.")
        return redirect(url_for("<feature>.index"))
    return render_template("<feature>/create.html")


@bp.route("/<feature>/<int:item_id>")
@login_required
@role_required(*_READ_ROLES)
def view(item_id: int):
    item = get_item_by_id(item_id)
    if item is None:
        flash("Item not found.")
        return redirect(url_for("<feature>.index"))
    return render_template("<feature>/view.html", item=item)


@bp.route("/<feature>/<int:item_id>/edit", methods=["GET", "POST"])
@login_required
@role_required(*_WRITE_ROLES)
def edit(item_id: int):
    item = get_item_by_id(item_id)
    if item is None:
        flash("Item not found.")
        return redirect(url_for("<feature>.index"))
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        if not title:
            flash("Title is required.")
            return redirect(url_for("<feature>.edit", item_id=item_id))
        update_item(item_id, title=title)
        flash("Item updated.")
        return redirect(url_for("<feature>.view", item_id=item_id))
    return render_template("<feature>/edit.html", item=item)


@bp.route("/<feature>/<int:item_id>/delete", methods=["POST"])
@login_required
@role_required(*_WRITE_ROLES)
def delete(item_id: int):
    delete_item(item_id)
    flash("Item deleted.")
    return redirect(url_for("<feature>.index"))
```

### Step 4: Register Blueprint

In `flask_app/__init__.py`:
```python
from flask_app.routes.<feature> import bp as <feature>_bp
# ...
app.register_blueprint(<feature>_bp)
```

### Step 5: Templates

`templates/<feature>/index.html`:
```html
{% extends "base.html" %}
{% block body_class %}content-top <feature>-index-page{% endblock %}
{% block content %}
<div class="container page-content-full">
  <div class="crud-panel">
    <div class="crud-panel-header">
      <h1 class="crud-panel-title"><i data-lucide="list" aria-hidden="true"></i> Items</h1>
      <a href="{{ url_for('<feature>.create') }}" class="btn btn-primary">New Item</a>
    </div>
    <div class="crud-panel-body">
      {% for item in items %}
        <div class="<feature>-row">
          <a href="{{ url_for('<feature>.view', item_id=item.id) }}">{{ item.title }}</a>
        </div>
      {% else %}
        <p class="crud-panel-empty">No items yet.</p>
      {% endfor %}
    </div>
  </div>
</div>
{% endblock %}
```

`templates/<feature>/create.html`:
```html
{% extends "base.html" %}
{% block body_class %}content-top <feature>-create-page{% endblock %}
{% block content %}
<div class="container page-content-full">
  <form method="POST" action="{{ url_for('<feature>.create') }}">
    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
    <div class="form-group">
      <label class="form-label" for="title">Title</label>
      <input class="form-control" type="text" name="title" id="title" required>
    </div>
    <button type="submit" class="btn btn-primary">Create</button>
    <a href="{{ url_for('<feature>.index') }}" class="btn btn-secondary">Cancel</a>
  </form>
</div>
{% endblock %}
```

### Step 6: CSS Module

`static/css/<feature>.css`:
```css
/* <Feature> styles — namespace: <feature>- */

.<feature>-row {
  padding: 0.75rem 1rem;
  border-bottom: 1px solid var(--border);
  transition: var(--transition);
}
.<feature>-row:hover { background: var(--accent-hover); }
```

Register in `static/css/base.css`:
```css
@import url('./<feature>.css');
```

## Meaningful Testing Scope

**Unit tests** (`tests/unit/test_<feature>.py`):
- Test `list_items()` with status filter vs no filter.
- Test `get_item_by_id()` with valid and invalid IDs.
- Test `create_item()` writes to DB (if integration test DB is available).

**Integration tests** (`tests/integration/test_<feature>.py`):
- `GET /<feature>` requires login → 302 for anonymous.
- `GET /<feature>` returns 200 for permitted role.
- `POST /<feature>/create` forbidden for unauthorized role.
- `POST /<feature>/create` succeeds with valid data for admin.
- `POST /<feature>/<id>/delete` requires correct role.

## Debugging Checkpoints

1. Blueprint not registering: check `flask_app/__init__.py` import and `register_blueprint()`.
2. 302 on route: check `@login_required` + `@role_required` roles match the test user's role.
3. CSRF 400: check form has `<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">`.
4. Template not found: verify `templates/<feature>/page.html` path spelling.
5. Column not found: restart app after adding nullable column to model.

## Rollback Path

All CRUD additions are additive (new blueprint, new templates, new CSS, new nullable columns).
Rollback: remove blueprint registration from `__init__.py`, delete route/template/CSS files.
DB column (nullable): safe to leave or drop manually — no existing data depends on it.

## Common Mistakes

- Forgetting `{{ csrf_token() }}` in the POST form → 400 CSRF error.
- Using non-nullable column in new ORM model → `db.create_all()` can't add it safely.
- Not registering blueprint → 404 on all routes.
- Using `style=""` in templates → violates CSS policy.
- Writing role checks inline in the view → use `@role_required(...)` instead.

## Extension Points

- Add pagination to `list_items()` query and index template.
- Add HTMX fragment for live-reload list without page refresh.
- Add file attachment support following `change_management.py` attachment pattern.
- Add comment thread following `service_desk.py` comment pattern.
- Add notification dispatch on create/status change following `notifications.py` pattern.
