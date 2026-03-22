---
description:
alwaysApply: true
---

# AGENTS.md

Fast operating guide for this repo. Keep it short, current, and aligned to the codebase.

## 1) What This Repo Is

- Flask auth gateway + Streamlit dashboard wrapper.
- PostgreSQL only. No SQLite, no hardcoded credentials.
- Auth/session: Flask-Login + Flask-WTF CSRF.
- ORM: Flask-SQLAlchemy for core entities in `app_db/models.py`.
- Raw SQL: feature helpers and reporting in `app_db/*.py` via `app_db/engine.py`.
- Python: 3.10+.
- All non-trivial functions and complex logic must have clear docstrings or comments.

## 2) Source of Truth

Use these docs before guessing:

- `docs/SPECS.md` for spec-first delivery.
- `docs/TESTING.md` for pytest setup and fixture behavior.
- `docs/FRAMEWORK_REFERENCE.md` for architecture, page patterns, and UI rules.
- `static/css/RULE.md` for CSS conventions.
- `docs/ROLES_AND_PERMISSIONS.md` for roles and capability helpers.

## 3) Workflow

For meaningful changes:

1. Map the request to an existing spec or add a `SPEC-*` entry in `docs/SPECS.md`.
2. Confirm impacted files, routes, and data helpers before editing.
3. Implement only the scoped change.
4. Verify behavior and tests.
5. Record verification evidence in the spec.

For tiny docs-only fixes, a full spec is optional, but keep the change minimal.

## 4) Runtime Snapshot

- `run.py` starts Flask plus Streamlit.
- Dev: Flask runs from `flask_server.py`; Streamlit runs from `streamlit_app.py`.
- Prod: Flask runs under Gunicorn; Streamlit is proxied at `/streamlit/`.
- The protected iframe page is `/analytics`; it points at `http://localhost:<STREAMLIT_PORT>` in debug and `/streamlit/` in prod.

## 5) Current App Surface

### Blueprints

`health`, `home`, `auth`, `admin`, `docs`, `iframe_app_streamlit`, `change_management`, `service_desk`, `notifications`, `organizations`, `shift_scheduler`.

### High-signal routes

- `health`: `/health`
- `home`: `/`
- `auth`: `/login`, `/signup`, `/logout`, `/account`, `/change-password`, `/profile`, `/auth-check`
- `admin`: `/admin`, `/admin/settings`, `/admin/service-desk-sla`, `/admin/add`, `/admin/edit/<id>`, `/admin/suspend/<id>`, `/admin/reactivate/<id>`, `/admin/delete/<id>`, `/admin/fragments/users`
- `docs`: `/docs`, `/docs/tag/<tag>`, `/docs/<slug>`, `/docs/editor/<id>`, `/docs/upload-image`, `/docs/attachments/<filename>`, `/docs/admin/attachments-housekeeping`, `/docs/admin/delete/<id>`
- `iframe_app_streamlit`: `/analytics`
- `change_management`: list, create, view, edit, delete, comment, approve/reject, mark-complete, set-status, attachments, housekeeping
- `service_desk`: list, create, view, edit, delete, assign, comment, set-status, attachments
- `notifications`: index, count/list JSON, panel/badge fragments, mark read/all, go-to-link
- `organizations`: list, create, view, edit, delete, list fragment
- `shift_scheduler`: index, config, template CRUD, assign/change/delete, auto-assign, API assignments, stats/analytics/on-shift fragments

When you need exact endpoint names, open the blueprint module in `flask_app/routes/`.

## 6) File Map

- Flask app factory and startup checks: `flask_app/__init__.py`
- Flask extensions: `flask_app/extensions.py`
- Permissions decorators: `flask_app/routes/permissions.py`
- Core models and helpers: `app_db/models.py`, `app_db/user_roles.py`, `app_db/config.py`
- Feature helpers: `app_db/change_management.py`, `app_db/service_desk.py`, `app_db/notifications.py`, `app_db/organizations.py`, `app_db/shift_scheduler.py`, `app_db/docs.py`, `app_db/home.py`, `app_db/personal_notes.py`, `app_db/audit.py`
- Flask templates: `templates/base.html`, `templates/home.html`, `templates/admin.html`, `templates/account.html`, `templates/login.html`, `templates/signup.html`, `templates/docs_*.html`, `templates/notifications/*`, `templates/change_management/*`, `templates/service_desk/*`, `templates/organizations/*`, `templates/shift_scheduler/*`, `templates/errors/*`
- CSS entrypoint and modules: `static/css/base.css`, `static/css/variables.css`, `static/css/reset.css`, `static/css/inputs.css`, `static/css/navbar.css`, `static/css/notifications.css`, `static/css/home.css`, `static/css/footer.css`, `static/css/showcase.css`, `static/css/components.css`, `static/css/docs.css`, `static/css/utilities.css`, `static/css/crud.css`, `static/css/admin.css`, `static/css/dashboard.css`, `static/css/change_management.css`, `static/css/service_desk.css`, `static/css/organizations.css`, `static/css/shift_scheduler.css`, `static/css/errors.css`, `static/css/account.css`
- Streamlit app and pages: `streamlit_app.py`, `streamlit_pages/home.py`, `streamlit_pages/ops_reporting.py`, `streamlit_pages/service_desk_analytics.py`
- Tests: `tests/conftest.py`, `tests/unit/`, `tests/integration/`

## 7) UI Rules

- New Flask feature pages should follow the `templates/change_management/create.html` layout pattern.
- Use `body_class` with `content-top` and wrap page content in `<div class="container page-content-full">`.
- Keep feature-page CSS aligned to the existing feature-module pattern in `static/css/change_management.css` and the rules in `static/css/RULE.md`.
- Prefer Alpine.js for local UI state and HTMX for server-rendered fragments.
- Avoid new inline JavaScript handlers when Alpine or HTMX can handle the interaction.
- Use Lucide icons from `static/js/vendor/` with `<i data-lucide="...">`.

## 8) Security Rules

- Every POST form must include a CSRF token.
- Protect authenticated pages with `@login_required`.
- Use `role_required(...)` or the capability helpers from `app_db/user_roles.py` for role-gated routes.
- Do not duplicate role lists in blueprints or templates; use the context flags injected by the app.

## 9) Testing And Quality

- New features must add a unit test file, usually `tests/unit/test_<feature>.py`.
- Add integration tests only when a flow spans multiple components or request/response behavior matters.
- Run and keep clean:
  - `pytest tests/ -v`
  - `ruff check .`
  - `ruff format . --check`
  - `python3 -m compileall -q app_db flask_app flask_server.py scripts`
- Fix warnings, not just failures.
- If a test exposes a bad assumption, adjust the test or feature code until the output is clean.

## 10) Common Gotchas

- Streamlit proxy path is `/streamlit/` only in prod.
- `docs` attachments fall back to legacy storage paths when needed.
- `db.create_all()` and the startup migration/repair helpers run in the app factory; do not assume schema setup happens elsewhere.
- Notifications, change management, service desk, and shift scheduler all rely on the current role helpers and CSRF-protected forms.

## 11) Done Checklist

- Code matches the current route/template/CSS structure.
- Tests pass with no warnings.
- Ruff passes.
- Compile check passes.
- Spec evidence is recorded when the change is non-trivial.
