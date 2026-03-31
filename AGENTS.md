---
description: Enterprise operational guidelines and context for AI coding assistants working on the TrueOps repository.
alwaysApply: true
---

# TrueOps: Agent Operational Guidelines (AGENTS.md)

You are an autonomous AI coding assistant deployed in a high-standards enterprise environment.
This document is your primary context, architectural source of truth, and strict operating protocol.

**Adhere to these guidelines completely. Deviations introduce regression risk.**

---

## 0. Primary Engineering Principles

Prioritize in this exact order — no exceptions:

1. **Stability over speed** — a slow correct change beats a fast broken one.
2. **Simplicity over cleverness** — if it needs a comment to explain the trick, find a simpler way.
3. **Existing proven patterns over new styles** — if the repo has a working example, follow it.
4. **Maintainability over short-term optimization** — the next developer must understand this in 6 months.
5. **Readability over compactness** — clear names and structure beat brevity.
6. **Easy debugging over hidden magic** — explicit control flow, no metaclass tricks, no dynamic monkey-patching.
7. **Minimal safe changes over rewrites** — change only what is required.
8. **Upgrade compatibility over deep core modifications** — stay near the framework's surface.
9. **Explicit behavior over implicit side effects** — a function should do one thing and be obvious about it.
10. **Common team conventions over personal preference** — follow the repo, not your instincts.

---

## 1. Architecture & Technology Stack

TrueOps is a production-grade Flask + Streamlit application.

- **Runtime:** Python 3.10+, Flask 3.x (application factory pattern).
- **Database:** PostgreSQL **exclusively**. SQLite is prohibited. No hardcoded credentials.
- **ORM:** Flask-SQLAlchemy for core entities (`app_db/models.py`).
- **Raw SQL:** Permitted only for complex reporting and feature helpers (`app_db/*.py`). Always executed exclusively via `app_db/engine.py`.
- **Frontend reactivity:** Alpine.js (scoped local state), HTMX (server-driven partial updates).
- **Authentication:** Flask-Login. Session security enforced via Flask-WTF CSRF on every state-changing request.
- **Rate limiting:** Flask-Limiter (configured in `flask_app/extensions.py`).
- **Analytics layer:** Streamlit (`streamlit_app.py`, `streamlit_pages/`), embedded behind Flask auth via iframe.
- **Python env:** `.venv/`. Always activate before any command: `source .venv/bin/activate`.

---

## 2. Sources of Truth — Read These Before Inferring

Never hallucinate architectural decisions. Always consult:

| File | Purpose |
|------|---------|
| `docs/SPECS.md` | Spec-first delivery ledger. Map every request to a SPEC before coding. |
| `docs/FRAMEWORK_REFERENCE.md` | Architecture diagrams, page layout patterns, UI rules. |
| `docs/TESTING.md` | Pytest setup, fixture behavior, and mocking patterns. |
| `docs/ROLES_AND_PERMISSIONS.md` | RBAC matrix, capability sets, role display names. |
| `static/css/RULE.md` | Granular CSS conventions, design token usage, component naming. |
| `CODEMAP.md` | Module boundaries, safe insertion points, duplication prevention. |

---

## 3. Development Workflow (SDLC Protocol)

Every non-trivial change follows this sequence:

1. **Spec first** — locate the matching `SPEC-*` in `docs/SPECS.md` or create one before touching code.
2. **Impact analysis** — identify every file that will change: routes, helpers, models, templates, CSS, tests.
3. **Minimal plan** — list the exact steps and their order before writing any code.
4. **Scoped execution** — implement ONLY what the spec describes. Do not refactor adjacent code.
5. **Local verification** — run the checklist in Section 8 before marking done.
6. **Spec update** — record verification evidence in `docs/SPECS.md`.

Trivial fixes (typos, doc-only changes) may skip spec creation but must still remain minimal.

---

## 4. Runtime Topology & Endpoint Surface

### Process Layout
- `run.py` starts Flask + Streamlit as two subprocesses.
- Flask: `flask_server.py` → `create_app()` in `flask_app/__init__.py`.
- Streamlit: `streamlit_app.py` serving `streamlit_pages/`.
- Production: Flask under Gunicorn; Streamlit proxied at `/streamlit/`.
- `/analytics` route renders Streamlit in an auth-protected iframe.

### Blueprints (in `flask_app/routes/`)

| Blueprint | Key Routes |
|-----------|-----------|
| `health` | `/health` |
| `home` | `/` |
| `auth` | `/login`, `/signup`, `/logout`, `/account`, `/change-password`, `/profile` |
| `admin` | `/admin`, `/admin/settings`, `/admin/service-desk-sla`, user CRUD |
| `docs` | `/docs`, `/docs/<slug>`, `/docs/editor/<id>`, attachments |
| `change_management` | list, create, view, edit, delete, comment, approve/reject, mark-complete, attachments |
| `service_desk` | list, create, view, edit, delete, assign, comment, set-status, attachments |
| `notifications` | index, JSON count/list, HTMX panel/badge fragments, mark read |
| `organizations` | list, create, view, edit, delete, HTMX list fragment |
| `shift_scheduler` | index, config, template CRUD, assign, auto-assign, stats fragments |

---

## 5. Directory Discipline — Exact File Placement

| What | Where |
|------|-------|
| App factory, extension init, blueprint registration | `flask_app/__init__.py` |
| Flask extensions (singleton instances) | `flask_app/extensions.py` |
| Auth + role decorators | `flask_app/routes/permissions.py` |
| Core ORM models (shared entities) | `app_db/models.py` |
| Role constants + capability helpers | `app_db/user_roles.py` |
| DB URI builder | `app_db/config.py` |
| Raw SQL engine singleton | `app_db/engine.py` |
| Feature-scoped DB helpers | `app_db/<feature>.py` |
| Route handlers | `flask_app/routes/<feature>.py` |
| Jinja2 templates | `templates/<feature>/` |
| CSS module | `static/css/<feature>.css` |
| Streamlit pages | `streamlit_pages/<name>.py` |
| Unit tests | `tests/unit/test_<feature>.py` |
| Integration tests | `tests/integration/test_<feature>.py` |
| Shared test fixtures | `tests/conftest.py` |

Never create new top-level directories. Place files in the closest matching existing directory.

---

## 6. UI/UX & Frontend Paradigm

### Template Layout (mandatory pattern)
```html
{% extends "base.html" %}
{% block body_class %}content-top <feature>-<page>-page{% endblock %}
{% block content %}
<div class="container page-content-full">
  <!-- feature content -->
</div>
{% endblock %}
```
Reference: `templates/change_management/create.html`.

### Alpine.js Rules
- Use `x-data`, `x-show`, `@click` for **local** UI state (modals, toggles, dropdowns).
- Scope `x-data` tightly around the component — never wrap entire pages.
- Use `[x-cloak]` on `x-show` elements to prevent FOUC.

### HTMX Rules
- Use `hx-get` / `hx-post` / `hx-target` for **server-driven** partial updates.
- Every `hx-post` or `hx-put` form **must** include `{{ csrf_token() }}` as a hidden input.
- Use `hx-swap-oob="true"` when one request updates multiple disconnected UI regions.
- Coordinate Alpine–HTMX with `@htmx:after-request.camel="..."` event listeners.

### CSS Rules
- All design values via tokens from `variables.css` (colors, radii, shadows, transitions).
- New feature CSS in a dedicated `static/css/<feature>.css` module.
- Register the import in `static/css/base.css`.
- Use `<feature>-` prefixed class names. Never write one-off inline `style=""` attributes.
- Full rules in `static/css/RULE.md`.

### Iconography
- Lucide icons only: `<i data-lucide="<name>" aria-hidden="true"></i>`.
- Icons from `static/js/vendor/`.

---

## 7. Security Rules (Zero Tolerance)

- **CSRF:** Every POST, PUT, DELETE form must include `{{ csrf_token() }}` or reject the request.
- **Authentication:** All non-public routes must carry `@login_required`.
- **Authorization:** Use `@role_required(...)` or `@admin_required()` from `flask_app/routes/permissions.py`. Never roll bespoke role checks inside views.
- **Capability logic:** Use helpers from `app_db/user_roles.py` (`is_admin()`, `can_change_full_crud()`, etc.). Never duplicate role arrays in templates or blueprints.
- **No hardcoded secrets:** All secrets and credentials via `.env` / environment variables. Config via `app_db/config.py`.
- **File uploads:** Always use `werkzeug.utils.secure_filename`. Validate extension against an explicit allowlist. Enforce `MAX_ATTACHMENT_UPLOAD_BYTES`.
- **SQL injection:** All parameterized queries via SQLAlchemy ORM or `text()` with named bind parameters.
- **Audit logging:** Use `app_db/audit.py::log_audit()` for all security-relevant mutations (user create/edit/delete, role change, password change, settings change).

---

## 8. Code Quality & Verification Checklist

Run these before marking any work complete. Always activate `.venv` first.

```bash
source .venv/bin/activate
pytest tests/ -v
ruff check .
ruff format . --check
python3 -m compileall -q app_db flask_app flask_server.py scripts
```

Resolve all warnings — not just errors.

---

## 9. Function & Module Design Principles

- **One responsibility per function** — if a function does multiple things, split it.
- **Name for intent** — `create_ticket()` not `do_stuff()`. `_can_edit(cr, user)` not `check()`.
- **Private helpers prefixed `_`** — internal module helpers are `_function_name()`.
- **No side effects in query functions** — functions that read data must not write data.
- **Constants at module level** — `VALID_STATUSES`, `ALLOWED_EXTENSIONS`, etc. at top of the module where they are used.
- **Return early** — validate inputs at the top; avoid deep nesting.
- **Raise or return, not both** — do not mix exception raising and returning `None` for the same error condition.

---

## 10. Comment Policy

Comment only these:
- Complex business logic (multi-step approval flows, SLA computation, orphan file cleanup).
- Non-obvious side effects (cross-module notification triggers, OOB HTMX swaps).
- Security-sensitive decisions (why a check is ordered a certain way, why a field is nullable).
- Performance-sensitive sections (why a raw SQL query replaces ORM here).
- Unusual repository-specific constraints (Streamlit proxy path difference, schema-less attachment fallback).

Do NOT comment:
- What the code obviously does (`# loop through tickets`).
- Function signatures that speak for themselves.
- Every assignment or conditional.

Prefer names and decomposition over comments. A well-named private helper removes the need for a comment block.

---

## 11. Testing Philosophy

Write tests when:
- Complex business logic exists (approval workflow, SLA state machine, role capability matrix).
- Security or permission boundaries are involved.
- Data transformation risk exists (status migration, orphan file cleanup).
- Async or event-style workflows exist (notifications dispatch, shift auto-assign).
- Regression risk is high (auth flows, admin user CRUD).
- Critical business workflow: change management lifecycle, service desk ticket lifecycle.

Do NOT write tests when:
- The function is a direct ORM query wrapper with no logic.
- Configuration is read-only.
- The test would only verify Python itself (e.g., that a dict lookup works).

Test placement:
- Pure function logic → `tests/unit/test_<feature>.py`.
- HTTP + route + permission → `tests/integration/test_<feature>.py`.
- Shared fixtures only → `tests/conftest.py`.

Test style: use existing conftest fixtures (`app`, `client`, `logged_in_admin_client`). Mock users via `_MockUser`, not DB records.

---

## 12. Anti-Overengineering Rules

- Do not introduce abstract base classes unless three or more concrete implementations already exist.
- Do not add a service layer between routes and `app_db` helpers — the pattern is route → helper → ORM/SQL.
- Do not create helper utilities for operations that happen once.
- Do not add configuration flags for behavior that is always on or always off.
- Do not use metaclasses, dynamic attribute injection, or descriptor protocols for standard CRUD logic.
- Do not install new dependencies without explicit user approval.
- Do not create new top-level directories.
- Do not introduce async Python (`asyncio`, `aiohttp`) into Flask routes — Flask-SQLAlchemy and psycopg2 are synchronous.

---

## 13. Rollback-First Thinking

Before implementing, ask: *If this breaks in production, what is the recovery path?*

- Additive changes (new column nullable, new route, new template) are safe. Prefer them.
- Destructive changes (drop column, rename column, delete route) require explicit spec + migration plan.
- Do not rename or reorganize existing stable modules without a spec.
- `db.create_all()` handles schema additions automatically on startup. Do not write arbitrary migration scripts unless explicitly directed.
- File-based uploads use a `.trash/` pattern (see `change_management.py`) — never permanently delete without a soft-delete pass first.

---

## 14. Upgrade-Safe Zones

These areas are safe to extend without touching the core:

- Adding a new Blueprint in `flask_app/routes/` + registering in `flask_app/__init__.py`.
- Adding a new `app_db/<feature>.py` helper module.
- Adding a new `templates/<feature>/` directory.
- Adding a new `static/css/<feature>.css` + registering import in `base.css`.
- Adding a new `streamlit_pages/<name>.py` + registering in `streamlit_app.py`.
- Adding nullable columns to existing models (auto-created by `db.create_all()`).
- Adding new `tests/unit/` or `tests/integration/` files.

Avoid touching: `flask_app/__init__.py` factory core logic, `flask_app/extensions.py`, `app_db/models.py` (beyond additive fields), `app_db/user_roles.py` role matrix, `app_db/engine.py`.

---

## 15. Debugging Friendliness

- Use `app.logger` or `logging.getLogger(__name__)` — never `print()`.
- Log at `DEBUG` for diagnostic data, `INFO` for significant state changes, `WARNING` for unexpected-but-handled states, `ERROR` for caught exceptions.
- Logging entry points are configured in `flask_app/logging_config.py`.
- For request-level debugging: Flask's `current_app.logger` is available inside any route or helper that runs within an app context.
- Private helpers that are hard to debug should have a short docstring describing their contract.

---

## 16. Gotchas & Operational Notes

- **Streamlit proxy path:** `/streamlit/` only in production. `http://localhost:<STREAMLIT_PORT>` in debug mode.
- **Docs attachments:** Gracefully degrade to legacy paths if primary domain is absent.
- **Schema propagation:** `db.create_all()` runs in the factory. Adding nullable columns to `models.py` is sufficient — no manual migration needed.
- **Notifications coupling:** Dispatching notifications must happen inside the same request context that triggers the event (change management comment, ticket status change, etc.).
- **HTMX fragments:** Fragment routes return partial HTML, not full pages. They must still check `@login_required`.
- **Organization null constraint:** `enforce_organization_not_null()` runs at startup. New user records require a valid `organization_id`.

---

## 17. Code Review Checklist

Before submitting or approving any change:

- [ ] The change is traceable to a `SPEC-*` entry in `docs/SPECS.md`.
- [ ] No new top-level directories created.
- [ ] No new external dependencies introduced without approval.
- [ ] No `print()` or `console.log()` statements.
- [ ] No hardcoded secrets, credentials, or magic strings.
- [ ] Every POST form has `{{ csrf_token() }}` / CSRF token.
- [ ] Every new route has `@login_required` and appropriate `@role_required`.
- [ ] New DB columns are nullable (safe additive migration).
- [ ] File upload code validates extension and enforces size limit.
- [ ] Security-sensitive mutations call `log_audit()`.
- [ ] Tests added for complex logic, permission boundaries, critical workflows.
- [ ] `pytest tests/ -v` passes clean.
- [ ] `ruff check . && ruff format . --check` passes clean.
- [ ] `python3 -m compileall -q app_db flask_app flask_server.py scripts` succeeds.
- [ ] `docs/SPECS.md` updated with verification evidence.

