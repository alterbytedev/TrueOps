---
description: Enterprise operational guidelines and context for AI coding assistants working on the TrueOps repository.
alwaysApply: true
---

# 🤖 TrueOps: Agent Operational Guidelines (AGENTS.md)

Welcome. You are an autonomous AI coding assistant deployed in a high-standards enterprise environment. This document serves as your primary context, architectural source of truth, and strict constraint protocol.

**Adhere to these guidelines flawlessly.** Failure to adhere to these rules constitutes a violation of system protocols.

## 🏗️ 1. Architecture & Technology Stack

The TrueOps repository is a production-grade application integrating a robust Flask gateway with a Streamlit analytics layer. 

- **Core Paradigm:** Backend-rendered HTML enhanced with localized reactivity.
- **Backend Environment:** Python 3.10+, Flask 3.x.
- **Database:** PostgreSQL **EXCLUSIVELY**. SQLite is prohibited. No hardcoded credentials.
- **ORM:** Flask-SQLAlchemy for core entities (`app_db/models.py`).
- **Raw SQL:** Permitted only for advanced reporting and complex feature helpers (`app_db/*.py`). Executed exclusively via `app_db/engine.py`.
- **Frontend State / Interactivity:** Alpine.js (local UI state) and HTMX (server communication).
- **Authentication/Session:** Flask-Login enhanced with strict Flask-WTF CSRF protection.
- **Python Environment:** Virtual environment managed via the **`.venv/`** directory. ALWAYS activate `.venv` before running any commands.

## 📖 2. Epistemic Baseline (Sources of Truth)

Do not hallucinate architectural choices. Always consult the following authoritative documents before inferring structure:

- **`docs/SPECS.md`**: Spec-first delivery methodology is mandatory. Map requests to specs.
- **`docs/TESTING.md`**: Pytest setup, fixture behavior, and mocking patterns.
- **`docs/FRAMEWORK_REFERENCE.md`**: Architecture, page layout patterns, and UI rules.
- **`static/css/RULE.md`**: Granular CSS and component design conventions.
- **`docs/ROLES_AND_PERMISSIONS.md`**: RBAC rules and capability logic.

## 🔄 3. Development Workflow

All modifications must follow standard enterprise SDLC protocols:

1. **Traceability:** Map the user request to an existing specification or add a new `SPEC-*` entry in `docs/SPECS.md`.
2. **Impact Analysis:** Confirm impacted files, server routes, and data helpers before editing.
3. **Scoped Execution:** Implement ONLY the requested change. Avoid unsolicited refactoring.
4. **Verification:** Validate behavior locally and ensure the test suite passes.
5. **Documentation:** Record verification evidence in `docs/SPECS.md`.

*Exception:* Trivial docs-only fixes do not require full specification entries, but must remain strictly minimal.

## 🗺️ 4. Runtime Topology & App Surface

### Runtime Environments
- **Orchestration:** `run.py` starts both Flask and Streamlit simultaneously.
- **Local Dev:** Flask operates from `flask_server.py`; Streamlit operates from `streamlit_app.py`.
- **Production:** Flask runs under a Gunicorn WSGI server; Streamlit is proxied internally at `/streamlit/`.
- **Analytics Isolation:** The protected iframe page `/analytics` points to `http://localhost:<STREAMLIT_PORT>` in debug mode, and `/streamlit/` in production.

### High-Signal Endpoints & Blueprints
The application is modularized into distinct business domains in `flask_app/routes/`. 

- **`health`**: `/health`
- **`home`**: `/`
- **`auth`**: `/login`, `/signup`, `/logout`, `/account`, `/change-password`, `/profile`, `/auth-check`
- **`admin`**: `/admin`, `/admin/settings`, `/admin/service-desk-sla`, `/admin/add`, `/admin/edit/<id>`, `/admin/suspend/<id>`, `/admin/reactivate/<id>`, `/admin/delete/<id>`, `/admin/fragments/users`
- **`docs`**: `/docs`, `/docs/tag/<tag>`, `/docs/<slug>`, `/docs/editor/<id>`, `/docs/upload-image`, `/docs/attachments/<filename>`, `/docs/admin/attachments-housekeeping`, `/docs/admin/delete/<id>`
- **`iframe_app_streamlit`**: `/analytics`
- **`change_management`**: list, create, view, edit, delete, comment, approve/reject, mark-complete, set-status, attachments, housekeeping
- **`service_desk`**: list, create, view, edit, delete, assign, comment, set-status, attachments
- **`notifications`**: index, count/list JSON, panel/badge fragments, mark read/all, go-to-link
- **`organizations`**: list, create, view, edit, delete, list fragment
- **`shift_scheduler`**: index, config, template CRUD, assign/change/delete, auto-assign, API assignments, stats/analytics/on-shift fragments

## 📁 5. Directory Mapping

Maintain extreme discipline regarding file placement:

- **Orchestration & Security:** `flask_app/__init__.py` (Factory), `flask_app/extensions.py`, `flask_app/routes/permissions.py`.
- **Data & Configuration:** `app_db/models.py` (Core ORM), `app_db/user_roles.py`, `app_db/config.py`.
- **Domain Helpers:** `app_db/app_settings.py`, `app_db/audit.py`, `app_db/change_management.py`, `app_db/docs.py`, `app_db/docs_attachments.py`, `app_db/home.py`, `app_db/notifications.py`, `app_db/organizations.py`, `app_db/personal_notes.py`, `app_db/service_desk.py`, `app_db/shift_scheduler.py`, `app_db/shift_scheduler_rules.py`, `app_db/user_contacts.py`.
- **Presentation Layer (Templates):** `templates/base.html`, `templates/home.html`, `templates/admin.html`, `templates/account.html`, `templates/login.html`, `templates/signup.html`, `templates/docs_*.html`, `templates/notifications/*`, `templates/change_management/*`, `templates/service_desk/*`, `templates/organizations/*`, `templates/shift_scheduler/*`, `templates/errors/*`.
- **Styling Layer (CSS) `static/css/`:** `base.css`, `variables.css`, `reset.css`, `inputs.css`, `navbar.css`, `notifications.css`, `home.css`, `footer.css`, `showcase.css`, `components.css`, `docs.css`, `utilities.css`, `crud.css`, `admin.css`, `dashboard.css`, `change_management.css`, `service_desk.css`, `organizations.css`, `shift_scheduler.css`, `errors.css`, `account.css`.
- **Analytics Layer:** `streamlit_app.py`, `streamlit_pages/home.py`, `streamlit_pages/ops_reporting.py`, `streamlit_pages/service_desk_analytics.py`.
- **Test Suite:** `tests/conftest.py`, `tests/unit/`, `tests/integration/`.

## 🎨 6. UI/UX & Frontend Paradigm

We enforce a lightweight, server-driven UI architecture:

- **Layout Structure:** New feature pages must emulate the `templates/change_management/create.html` layout. Utilize `body_class` with `content-top` and wrap main content in `<div class="container page-content-full">`.
- **CSS Modularity:** Adhere feature-page CSS to the module pattern demonstrated in `static/css/change_management.css` and the rules cataloged in `static/css/RULE.md`.
- **Client State (Alpine.js):** Prefer Alpine (`x-data`, `x-show`, `@click`) for client-side local UI logic. 
  - **Scope local state tightly** around components rather than wrapping entire pages.
- **Server State (HTMX):** Prefer HTMX (`hx-get`, `hx-post`, `hx-target`) for rendering dynamic fragments.
  - **CSRF Mandate:** You MUST embed `{{ csrf_token() }}` inside any form leveraging an `hx-post` or `hx-put` request.
  - **OOB Swaps:** Apply `hx-swap-oob="true"` when a controller alters multiple disconnected UI elements asynchronously (e.g., table data and a sidebar badge).
  - **Event Hooks:** Coordinate state via Alpine listeners on HTMX lifecycle events (e.g., `@htmx:after-request.camel="..."`).
- **Component Rules:** Avoid installing heavy frameworks like React/Vue. Avoid raw inline JS when Alpine suffices.
- **Iconography:** Utilize Lucide icons from `static/js/vendor/` natively via `<i data-lucide="...">`.

## 🛡️ 7. Security Rules

Zero tolerance for security vulnerabilities:

- **State-Changing Routes:** Every POST form MUST include a valid CSRF token.
- **Authentication:** Shield private routes entirely with `@login_required`.
- **Authorization:** Interface with `role_required(...)` or domain-specific capability helpers within `app_db/user_roles.py`. 
- **DRY Roles:** Do not duplicate role array literals inside templates or blueprints; utilize the application-injected context flags.

## ⚙️ 8. Code Quality & CI/CD Hygiene

Do not merge or propose code that fails validation mechanisms:

- **Testing Standards:** Any new feature mandates a corresponding unit test file (e.g., `tests/unit/test_<feature>.py`). Introduce integration tests when verifying multi-component request lifecycles.
- **Execution Checklist (Run prior to completion):**
  - `pytest tests/ -v`
  - `ruff check .`
  - `ruff format . --check`
  - `python3 -m compileall -q app_db flask_app flask_server.py scripts`
- **Resolution:** Rectify warnings, not merely critical failures. Adjust tests if they rely on brittle assumptions.
- **Debugging:** Exploit `app.logger` or standard Python `logging`. Stray `print()` and `console.log()` statements are forbidden.
- **Environment Isolation:** You MUST ensure the virtual environment is active (e.g., `source .venv/bin/activate`) before executing any Python, Pytest, or Ruff commands.
- **Documentation:** All non-trivial algorithms, business logic, and class files necessitate thorough docstrings and inline commentary.

## 🚨 9. Common Enterprise Gotchas

- **Streamlit Routing:** Remember that the proxy path is `/streamlit/` **only** in production deployments.
- **Storage Grace Degradation:** Be aware that `docs` attachments elegantly revert to legacy paths if primary domains are absent.
- **Automated Schema Propagation:** `db.create_all()` operations run during the `flask_app` factory initialization. Direct modifications to `models.py` engage dynamically; do NOT author arbitrary migration scripts except upon explicit directive.
- **Cross-Service Dependencies:** Notifications, Service Desk, Change Management, and Scheduler modules pivot aggressively upon Current Role logic and CSRF mechanisms.
- **Secret Management:** Hardcoded strings for secrets are catastrophic. Interrogate `app_db/config.py` environments and provision via `.env`.

## ✅ 10. Definition of Done (DoD)

Before marking an initiative complete, fulfill this checklist:

- [ ] Implemented code aligns synchronously with established blueprint, layout, and CSS paradigms.
- [ ] No hardcoded secrets or arbitrary architectural paradigms introduced.
- [ ] Pytest verification passes with clean output (no warnings).
- [ ] Formatting and linting checks (`ruff`) execute flawlessly.
- [ ] Python byte-compilation succeeds.
- [ ] Specification context (`docs/SPECS.md`) updated meticulously with evidentiary logs for intermediate or substantial enhancements.
