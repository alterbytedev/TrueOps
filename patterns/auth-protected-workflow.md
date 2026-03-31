# Pattern: Auth-Protected Route Workflow

## When to Use
When adding any new Flask route that requires the user to be logged in and/or have a specific role. This covers the vast majority of routes in this application.

## Required Files

| File | Role |
|------|------|
| `flask_app/routes/<feature>.py` | Blueprint + decorated route |
| `app_db/user_roles.py` | Role constants (read-only for existing roles) |
| `flask_app/routes/permissions.py` | Decorator source (do not modify) |
| `tests/integration/test_<feature>.py` | Permission boundary tests |

## Safest Insertion Points

- New route: add to existing blueprint file or create a new one.
- New role capability: add a named frozenset to `app_db/user_roles.py` only.
- New permission boundary test: `tests/integration/test_permissions.py` or feature-specific test file.

## Step-by-Step Implementation

### Step 1: Choose the Correct Role Set

Consult `app_db/user_roles.py` for existing capability frozensets:

```python
# Common capability sets (copy the frozenset, don't duplicate inline)
from app_db.user_roles import (
    ROLES_SERVICE_DESK_STAFF,   # operator, editor, change_approver_1/2, admin
    ROLES_CHANGE_FULL_CRUD,     # admin, change_approver_1, change_approver_2
    ROLES_CAN_MANAGE_DOCS,      # editor, change_approver_1/2, admin, operator
    ROLES_SHIFT_MANAGE,         # admin, change_approver_1, change_approver_2
    ROLES_CAN_VIEW_ADMIN,       # admin, auditor
)
```

If no existing set fits, add a new named frozenset to `user_roles.py`. Never inline the role list in the route file.

### Step 2: Decorator Stack Order

The order matters — decorators are applied bottom-up:

```python
@bp.route("/path")           # 1st: register route
@login_required              # 2nd: must be authenticated
@role_required("admin", "editor")  # 3rd: must have role
def my_view():
    ...
```

### Step 3: Basic Route Patterns

```python
# Public read (login required, any role)
@bp.route("/path")
@login_required
def public_read():
    data = query_something()
    return render_template("feature/page.html", data=data)


# Role-restricted read
@bp.route("/path")
@login_required
@role_required("editor", "admin")
def restricted_read():
    data = query_something()
    return render_template("feature/page.html", data=data)


# Admin-only write
@bp.route("/path", methods=["POST"])
@login_required
@admin_required()
def admin_write():
    # process form...
    flash("Done.")
    return redirect(url_for("feature.index"))


# HTMX fragment (still requires @login_required)
@bp.route("/path/fragments/list")
@login_required
@role_required("viewer", "operator", "editor", "admin")
def list_fragment():
    items = list_items()
    return render_template("feature/_fragment_list.html", items=items)
```

### Step 4: Programmatic Authorization (Inside the View)

When ownership or business logic affects access:

```python
@bp.route("/tickets/<int:ticket_id>/edit", methods=["GET", "POST"])
@login_required
@role_required("operator", "editor", "admin")
def edit(ticket_id: int):
    ticket = get_ticket_by_id(ticket_id)
    if ticket is None:
        flash("Ticket not found.")
        return redirect(url_for("service_desk.index"))

    # Additional ownership check inside the view
    if not _can_edit(ticket, current_user):
        flash("You do not have permission to edit this ticket.")
        return redirect(url_for("service_desk.view", ticket_id=ticket_id))

    # continue...
```

Use private helpers like `_can_edit(resource, user)` for ownership logic.
Define them at the top of the blueprint file, prefixed with `_`.

### Step 5: Navigation Guard in Templates

```html
{% if current_user.role in ["admin", "editor"] %}
<a href="{{ url_for('feature.create') }}">New Item</a>
{% endif %}
```

For complex capability checks, use the context variables injected by the app factory:
```html
{% if can_manage_docs %}
<a href="{{ url_for('docs.editor_new') }}">New Doc</a>
{% endif %}
```

## Meaningful Testing Scope

```python
def test_route_requires_login(client):
    response = client.get("/feature/path")
    assert response.status_code == 302

def test_route_accessible_to_permitted_role(logged_in_admin_client):
    response = logged_in_admin_client.get("/feature/path")
    assert response.status_code == 200

def test_route_forbidden_to_viewer(app, client):
    with client.session_transaction() as sess:
        sess["_user_id"] = "2"  # viewer
    response = client.get("/feature/path")
    assert response.status_code in (302, 403)

def test_post_route_requires_login(client):
    response = client.post("/feature/create", data={"title": "test"})
    assert response.status_code == 302

def test_post_route_forbidden_to_unauthorized(app, client):
    with client.session_transaction() as sess:
        sess["_user_id"] = "2"  # viewer (not in allowed roles)
    response = client.post("/feature/create", data={"title": "test"})
    assert response.status_code == 302
```

## Debugging Checkpoints

1. **302 on a route you expect to work:** Check user session role vs the roles in `@role_required`.
2. **Anonymous user reaching a protected page:** Verify `@login_required` is in the decorator stack.
3. **Admin getting 302:** Verify `@admin_required()` vs `@role_required("admin")` — both should work but check spelling.
4. **Role check not working:** Check `normalize_role()` is applied — the decorator normalizes, but raw `user.role` from DB may have casing differences.
5. **Wrong redirect after deny:** `role_required` redirects to `home.index` — this is the intended behavior.

## Rollback Path

All route additions are additive. To remove a route:
1. Remove the route handler function from the blueprint.
2. Remove any navigation links in templates that point to it.
3. If the blueprint was new: remove the `register_blueprint()` call from `__init__.py`.
No DB changes required for route-only rollback.

## Common Mistakes

- Stacking decorators in wrong order (route → login → role is correct).
- Using `@role_required("admin")` without `@login_required` first.
- Writing inline role checks (`if current_user.role == "admin":`) instead of using `@role_required`.
- Duplicating role arrays in the blueprint instead of using capability frozensets from `user_roles.py`.
- HTMX fragment route missing `@login_required` (fragment must be protected even if the parent page is).

## Extension Points

- Add `@limiter.limit("10 per minute")` from `flask_app/extensions.py` for rate-limited endpoints.
- Add `log_audit()` calls for security-relevant mutations.
- Add `dispatch_notifications()` for cross-user events.
