# Skill: Auth Boundary Check

## Goal
Audit and harden the authentication and authorization boundaries on a set of routes to ensure every route is properly protected and role/permission logic is correct.

## When to Use
- A new blueprint was added and its routes need auth review.
- A role or capability was changed and its downstream effects need verification.
- A security audit finds unprotected routes.
- A user reported being able to access a resource they shouldn't.
- Before releasing a new feature that involves user-specific data.

## Prerequisites
- `.venv` activated: `source .venv/bin/activate`.
- Access to `app_db/user_roles.py` for the role/capability matrix.
- Access to `flask_app/routes/permissions.py` for available decorators.
- Know the RBAC matrix in `docs/ROLES_AND_PERMISSIONS.md`.

## Core Auth Components

### Decorator Chain (Every Protected Route)
```python
@bp.route("/admin/users")
@login_required          # Step 1: Must be authenticated
@admin_required()        # Step 2: Must have admin capability
def admin_users():
    ...
```

Or for role-based access:
```python
@bp.route("/change-requests")
@login_required
@role_required("admin", "manager", "operator")  # Specific roles only
def change_requests_index():
    ...
```

### Available Decorators (`flask_app/routes/permissions.py`)
- `@login_required` — Flask-Login: must be authenticated.
- `@admin_required()` — Must have admin capability from `is_admin()` in `user_roles.py`.
- `@role_required(*roles)` — Must have one of the listed roles.

**Never roll custom role checks inside a view function.** Always use these decorators.

## Exact Workflow Steps

### 1. List All Routes in the Blueprint

```bash
# Enumerate all route definitions in a blueprint
grep -n "@bp.route\|@login_required\|@admin_required\|@role_required" \
  flask_app/routes/<feature>.py
```

Build a mental (or written) table:

| Route | Method | login_required | role/admin check | Expected Protection Level |
|-------|--------|---------------|-----------------|--------------------------|
| `/admin/users` | GET | ✅ | `@admin_required()` | Admin only |
| `/tickets` | GET | ✅ | `@role_required("admin","operator")` | Admin + Operator |
| `/health` | GET | ❌ | ❌ | Public (intentionally open) |

### 2. Identify Gaps

**Scenario A: Missing `@login_required`**
```python
# BROKEN — no auth check
@bp.route("/users/<int:user_id>/delete", methods=["POST"])
def delete_user(user_id):
    ...
```

**Fix:**
```python
@bp.route("/users/<int:user_id>/delete", methods=["POST"])
@login_required
@admin_required()
def delete_user(user_id):
    ...
```

**Scenario B: Ownership check missing**
```python
# BROKEN — any logged-in user can view any ticket
@bp.route("/tickets/<int:ticket_id>")
@login_required
def view_ticket(ticket_id):
    ticket = get_ticket(ticket_id)  # No ownership or role check
    return render_template(...)
```

**Fix — check ownership or admin override:**
```python
@bp.route("/tickets/<int:ticket_id>")
@login_required
def view_ticket(ticket_id):
    ticket = get_ticket(ticket_id)
    if ticket is None:
        abort(404)
    # Ownership check: must own the ticket or be admin/operator
    if ticket.created_by != current_user.id and not is_admin(current_user):
        abort(403)
    return render_template(...)
```

### 3. Check HTMX Fragment Routes

Fragment routes are often forgotten in auth reviews:

```python
# BROKEN — fragment route missing @login_required
@bp.route("/notifications/badge")
def notifications_badge():
    return render_template("components/notifications_badge.html", ...)
```

**Fix:**
```python
@bp.route("/notifications/badge")
@login_required  # Required even for partial responses
def notifications_badge():
    ...
```

### 4. Verify Role Constants

```bash
# Find role constants
cat app_db/user_roles.py
```

Check that every `@role_required(...)` decorator uses the exact strings from `user_roles.py`. Role comparison is typically string-based.

```python
# BAD — role string mismatch
@role_required("Admin", "Manager")  # Won't match if roles are stored as "admin", "manager"

# GOOD — matches role constants
@role_required("admin", "manager")
```

### 5. Write Permission Boundary Tests

```python
def test_admin_route_rejects_non_admin(logged_in_client):
    """Non-admin user cannot access admin-only route."""
    response = logged_in_client.get("/admin/users")
    # Should redirect to login or return 403
    assert response.status_code in (302, 403)


def test_admin_route_allows_admin(logged_in_admin_client):
    """Admin user can access admin route."""
    response = logged_in_admin_client.get("/admin/users")
    assert response.status_code == 200


def test_unauthenticated_redirects_to_login(client):
    """Unauthenticated request to protected route redirects to login."""
    response = client.get("/admin/users")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]
```

### 6. Verify CSRF on All State-Changing Routes

```bash
# Find all POST/DELETE routes without csrf_token in form
grep -rn "methods=\[\"POST\"\]\|methods=\[\"DELETE\"\]" flask_app/routes/<feature>.py
```

Then check the corresponding template:
```bash
grep -rn "csrf_token\|hx-headers" templates/<feature>/
```

Every POST form must have:
```html
<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
```

HTMX POST requests must include:
```html
<form hx-post="/path" hx-headers='{"X-CSRFToken": "{{ csrf_token() }}"}'>
```

### 7. Run Permission-Focused Tests

```bash
pytest tests/integration/test_<feature>.py -v -k "auth or permission or role or login"
```

Also run the full suite to verify no regressions:
```bash
pytest tests/ -v
```

## Repository Auth Reference

| Route type | Required decorators | Notes |
|-----------|--------------------|----|
| Public page | none | `/health`, `/login`, `/signup` only |
| Any user page | `@login_required` | |
| Admin-only page | `@login_required` + `@admin_required()` | |
| Role-specific | `@login_required` + `@role_required(...)` | Use role names from `user_roles.py` |
| HTMX fragment | `@login_required` + appropriate role | Never skip for fragments |
| DELETE/state-change | `@login_required` + role + CSRF check | All state-change routes |

## Done Criteria

- [ ] Every non-public route has `@login_required`.
- [ ] Restricted routes have `@admin_required()` or `@role_required(...)`.
- [ ] Every state-changing (POST/DELETE) route has CSRF protection.
- [ ] HTMX fragment routes have auth decorators.
- [ ] Ownership checks exist where data is user-scoped.
- [ ] Role strings in decorators match constants in `user_roles.py`.
- [ ] Permission boundary integration tests pass.
- [ ] `pytest tests/ -v` passes clean.
