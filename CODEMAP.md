# CODEMAP.md — TrueOps Module & Architecture Map

This file is the authoritative architectural map of the TrueOps repository.
Read this before writing any code. It prevents duplication, misplacement, and regressions.

---

## 1. Repository Structure Overview

```
TrueOps/
├── run.py                        # Entrypoint: launches Flask + Streamlit subprocesses
├── flask_server.py               # Flask WSGI entry: calls create_app()
├── wsgi.py                       # Gunicorn WSGI entry (production)
├── streamlit_app.py              # Streamlit multipage root
│
├── flask_app/                    # Flask application package
│   ├── __init__.py               # Application factory: create_app()
│   ├── extensions.py             # Extension singletons (login_manager, csrf, limiter)
│   ├── logging_config.py         # Logging setup (DEBUG/INFO/WARNING/ERROR)
│   └── routes/                   # One blueprint per business domain
│       ├── permissions.py        # @role_required, @admin_required decorators
│       ├── health.py             # /health check
│       ├── home.py               # / dashboard
│       ├── auth.py               # Login, signup, logout, account, profile
│       ├── admin.py              # Admin panel, user CRUD, settings, SLA
│       ├── change_management.py  # Change request lifecycle
│       ├── service_desk.py       # Ticket lifecycle
│       ├── docs.py               # Internal wiki / knowledge base
│       ├── notifications.py      # In-app notifications (fragments + JSON)
│       ├── organizations.py      # Customer/internal org management
│       ├── shift_scheduler.py    # Shift scheduling and config
│       └── iframe_app_streamlit.py # Analytics iframe proxy
│
├── app_db/                       # Data access layer
│   ├── base.py                   # SQLAlchemy db instance (Flask-SQLAlchemy)
│   ├── engine.py                 # Raw SQL engine singleton (get_sql_engine())
│   ├── config.py                 # DB URI builder from env vars
│   ├── models.py                 # Core ORM models (User, Organization, ChangeRequest, etc.)
│   ├── user_roles.py             # Role constants, RBAC capability frozensets, helpers
│   ├── audit.py                  # AuditLog model + log_audit() function
│   ├── app_settings.py           # App-wide settings (key/value store)
│   ├── change_management.py      # Change request helpers + orphan file cleanup
│   ├── service_desk.py           # Ticket helpers, SLA logic
│   ├── docs.py                   # Docs CRUD helpers
│   ├── docs_attachments.py       # Docs attachment helpers
│   ├── home.py                   # Dashboard/home data queries
│   ├── notifications.py          # Notification dispatch + query helpers
│   ├── organizations.py          # Organization CRUD helpers
│   ├── personal_notes.py         # User personal notes helpers
│   ├── shift_scheduler.py        # Shift data helpers
│   ├── shift_scheduler_rules.py  # Shift auto-assign rule logic
│   └── user_contacts.py          # User contact info helpers
│
├── templates/                    # Jinja2 templates
│   ├── base.html                 # Base layout (navbar, footer, scripts)
│   ├── home.html                 # / dashboard
│   ├── admin.html                # Admin panel root
│   ├── account.html              # User account/profile
│   ├── login.html / signup.html  # Auth pages
│   ├── docs_*.html               # Docs pages
│   ├── components/               # Shared Jinja2 macros (combobox, etc.)
│   ├── change_management/        # Change request templates
│   ├── service_desk/             # Ticket templates
│   ├── notifications/            # Notification fragments
│   ├── organizations/            # Org templates
│   ├── shift_scheduler/          # Scheduler templates
│   ├── home/                     # Home fragment templates
│   ├── admin/                    # Admin fragment templates
│   ├── docs/                     # Docs fragment templates
│   └── errors/                   # 403/404/429/500 templates
│
├── static/
│   ├── css/                      # CSS modules (see Section 6)
│   ├── js/vendor/                # Lucide, Alpine.js, HTMX
│   └── fonts/ images/ vendor/
│
├── streamlit_pages/              # Streamlit multipage modules
│   ├── home.py                   # Streamlit dashboard home
│   ├── ops_reporting.py          # Operations reporting
│   └── service_desk_analytics.py # Service desk analytics
│
├── lib/                          # Small utilities (non-domain)
│   ├── markdown_utils.py         # markdown_to_safe_html() via bleach
│   ├── rest_client.py            # Generic REST HTTP client wrapper
│   └── version.py                # App version string
│
├── tests/
│   ├── conftest.py               # Shared fixtures (app, client, logged_in_admin_client)
│   ├── unit/                     # Isolated logic tests (no DB, no HTTP)
│   └── integration/              # HTTP + route + permission tests
│
├── uploads/                      # File upload storage
│   ├── attachments/              # Docs attachments
│   ├── change_management/        # CM attachments (.trash/ inside)
│   └── service_desk/             # SD attachments (.trash/ inside)
│
├── scripts/                      # Operational scripts (not importable as modules)
├── docs/                         # Engineering documentation
├── migration/                    # DB migration artifacts (ad-hoc)
└── nginx/                        # Nginx config for production proxy
```

---

## 2. Dominant Architecture Flow

Every feature in this codebase follows this exact request → response flow:

```
HTTP Request
    │
    ▼
Blueprint route handler  (flask_app/routes/<feature>.py)
    │  @login_required  @role_required(...)
    │
    ▼
Permission check  (flask_app/routes/permissions.py)
    │  → abort/redirect on failure
    │
    ▼
app_db helper function  (app_db/<feature>.py)
    │  ORM query  OR  raw SQL via get_sql_engine()
    │
    ▼
PostgreSQL (via Flask-SQLAlchemy or psycopg2 engine)
    │
    ▼
Template render  (templates/<feature>/page.html)
    │  extends base.html
    │  Alpine.js local state
    │  HTMX partial swaps
    │
    ▼
HTTP Response
```

**Cross-cutting concerns injected at the route level:**
- CSRF validation: automatic via `flask_wtf` on all POST routes.
- Notifications: dispatched inside the same route context that triggers the event.
- Audit logging: called explicitly via `log_audit()` in security-relevant handlers.

---

## 3. Feature / Module Boundaries

| Domain | Routes File | DB Helper | Templates Dir | CSS Module |
|--------|------------|-----------|---------------|------------|
| Authentication | `auth.py` | `models.py` (User) | `account.html`, `login.html`, `signup.html` | `account.css` |
| Admin Panel | `admin.py` | `models.py` (User), `app_settings.py`, `audit.py` | `admin/`, `admin.html` | `admin.css` |
| Change Management | `change_management.py` | `change_management.py` | `change_management/` | `change_management.css` |
| Service Desk | `service_desk.py` | `service_desk.py` | `service_desk/` | `service_desk.css` |
| Documentation | `docs.py` | `docs.py`, `docs_attachments.py` | `docs/`, `docs_*.html` | `docs.css` |
| Organizations | `organizations.py` | `organizations.py` | `organizations/` | `organizations.css` |
| Notifications | `notifications.py` | `notifications.py` | `notifications/` | `notifications.css` |
| Shift Scheduler | `shift_scheduler.py` | `shift_scheduler.py`, `shift_scheduler_rules.py` | `shift_scheduler/` | `shift_scheduler.css` |
| Analytics | `iframe_app_streamlit.py` | — | `iframe_app_streamlit.html` | `dashboard.css` |
| Home Dashboard | `home.py` | `home.py` | `home/`, `home.html` | `home.css` |

---

## 4. Core ORM Models (`app_db/models.py`)

| Model | Table | Purpose |
|-------|-------|---------|
| `User` | `user` | Authenticated user; holds `role`, `organization_id` |
| `Organization` | `organizations` | Internal / external org anchor |
| `ChangeRequest` | `change_requests` | Change request entity |
| `ChangeRequestAttachment` | `change_request_attachments` | Multi-file attachments for CRs |
| `ChangeRequestComment` | `change_request_comments` | Comment thread on CRs |
| `ChangeRequestCommentAttachment` | `change_request_comment_attachments` | Comment attachments |
| `ChangeRequestActivity` | `change_request_activity` | Activity/audit trail for CRs |
| `ServiceDeskTicket` | `service_desk_tickets` | Service desk ticket entity |
| `AuditLog` | `audit_logs` | Immutable security event log (in `audit.py`) |

**Schema evolution rule:** Add only **nullable** columns to existing models. `db.create_all()` in the factory picks them up automatically. Never drop or rename columns without an explicit migration plan.

---

## 5. RBAC Model (`app_db/user_roles.py`)

| Role | Key Capabilities |
|------|-----------------|
| `viewer` | Read-only access to allowed pages |
| `requestor` | Create/view own service desk tickets; limited nav |
| `operator` | Service desk staff; can assign/resolve tickets |
| `editor` | Manage docs; service desk staff |
| `change_approver_1` | Stage-1 change approval; shift manage |
| `change_approver_2` | Stage-2 change approval; shift manage |
| `admin` | Full access; user CRUD; settings |
| `auditor` | Read-only admin panel; audit log access |

**Capability frozensets** (use these — never duplicate inline):
- `ROLES_SERVICE_DESK_STAFF` — can assign/resolve/close tickets
- `ROLES_CHANGE_FULL_CRUD` — full change request CRUD + approval
- `ROLES_CAN_MANAGE_DOCS` — create/edit docs
- `ROLES_SHIFT_MANAGE` — configure and assign shifts
- `ROLES_CAN_VIEW_ADMIN` — access admin panel

**Always use** `role_required(...)` from `permissions.py` in route decorators.
**Never** hardcode role strings in templates or route logic outside `user_roles.py`.

---

## 6. CSS Architecture (`static/css/`)

| File | Purpose |
|------|---------|
| `variables.css` | Design tokens only (colors, radii, shadows, transitions) |
| `reset.css` | Browser normalization |
| `base.css` | Root import — registers all modules in cascade order |
| `inputs.css` | Uniform default styling for `input`, `textarea`, `select` |
| `utilities.css` | Shared utilities (`flex-*`, spacing, `.scrollbar-thin`, `[x-cloak]`) |
| `components.css` | Shared UI components (`btn`, `badge`, `modal`, `card`, `crud-panel`) |
| `navbar.css` | Top navigation bar |
| `footer.css` | Footer layout |
| `home.css` | Home dashboard |
| `admin.css` | Admin panel |
| `account.css` | User account/profile pages |
| `change_management.css` | Change request pages |
| `service_desk.css` | Service desk ticket pages |
| `docs.css` | Docs/wiki pages |
| `organizations.css` | Organization pages |
| `notifications.css` | Notification panel and badge |
| `shift_scheduler.css` | Shift scheduler pages |
| `dashboard.css` | Analytics iframe page |
| `crud.css` | Generic CRUD table/form shared styles |
| `errors.css` | Error pages |

**Rule:** New feature CSS → new `static/css/<feature>.css` module, import in `base.css`.
**Never** use inline `style=""`. All values via `var(--token)` from `variables.css`.

---

## 7. Reusable Utilities & Abstractions

| Utility | Location | Use When |
|---------|----------|----------|
| `get_sql_engine()` | `app_db/engine.py` | Raw SQL queries (complex joins, aggregations) |
| `build_database_uri()` | `app_db/config.py` | Constructing the DB connection string |
| `log_audit()` | `app_db/audit.py` | Any security-relevant mutation |
| `role_required()` | `flask_app/routes/permissions.py` | Route-level RBAC guards |
| `admin_required()` | `flask_app/routes/permissions.py` | Admin-only route guard |
| `normalize_role()` | `app_db/user_roles.py` | Normalize raw role strings before comparison |
| `get_role_display_name()` | `app_db/user_roles.py` | Human-readable role label for UI |
| `markdown_to_safe_html()` | `lib/markdown_utils.py` | Render user markdown safely (bleach-escaped) |
| `secure_filename()` | `werkzeug.utils` | Sanitize uploaded file names |
| `dispatch_notifications()` | `app_db/notifications.py` | Fan-out in-app notifications on events |
| `_MockUser` | `tests/conftest.py` | Mock authenticated user in integration tests |

---

## 8. Safe Extension Points

These locations are safe to extend without modifying core modules:

| Extension | Where to Add |
|-----------|-------------|
| New feature blueprint | `flask_app/routes/<feature>.py` + register in `flask_app/__init__.py` |
| New DB helper module | `app_db/<feature>.py` |
| New templates | `templates/<feature>/` |
| New CSS module | `static/css/<feature>.css` + `@import` in `base.css` |
| New Streamlit page | `streamlit_pages/<name>.py` + register in `streamlit_app.py` |
| New nullable ORM column | Add to model in `app_db/models.py` (auto-applied on startup) |
| New unit test | `tests/unit/test_<feature>.py` |
| New integration test | `tests/integration/test_<feature>.py` |
| New role capability check | Named frozenset in `app_db/user_roles.py` + helper function |

---

## 9. Stability-Sensitive Files (Touch With Extreme Care)

| File | Why It's Sensitive | Safe Change Type |
|------|-------------------|-----------------|
| `flask_app/__init__.py` | App factory; registers all extensions and blueprints | Add new blueprint import + `register_blueprint()` only |
| `flask_app/extensions.py` | Singletons used across the entire app | No changes unless adding a new approved extension |
| `app_db/models.py` | ORM schema; affects DB structure | Add nullable columns only; never drop/rename |
| `app_db/user_roles.py` | RBAC source of truth | Add new role or capability set; never remove |
| `app_db/engine.py` | Shared DB engine singleton | No changes needed |
| `app_db/config.py` | DB URI construction | No changes unless adding new env var support |
| `tests/conftest.py` | Shared test fixtures | Add new fixtures only; do not modify `_MockUser` or `app` fixture |

---

## 10. Failure-Prone Workflows & Debugging Hotspots

| Workflow | Common Failure Mode | Debugging Approach |
|----------|--------------------|--------------------|
| CSRF validation | Missing `{{ csrf_token() }}` in POST forms | Check 400 response body; verify form includes token |
| Role authorization | Wrong role in `role_required()` call | Check `user_roles.py` capability sets |
| DB schema mismatch | Column exists in model but not DB | Restart app — `db.create_all()` adds missing columns |
| File upload security | Extension not in allowlist; path traversal | Check `ALLOWED_ATTACHMENT_EXTENSIONS`; use `secure_filename()` |
| Notification dispatch | Called outside request context | Must be in same Flask request context as triggering event |
| Streamlit iframe 404 | Wrong proxy path in template | Dev: `localhost:<port>`; Prod: `/streamlit/` |
| HTMX fragment returning full page | Missing `hx-target` or wrong swap | Check `hx-target` selector and `hx-swap` value |
| Organization null constraint | New user missing `organization_id` | `enforce_organization_not_null()` runs at startup |
| Orphan upload files | Attachment deleted from DB but file remains | Use `.trash/` soft-delete pattern; run housekeeping route |

---

## 11. Logging Entry Points

| Logger | Location | Use For |
|--------|----------|---------|
| `app.logger` / `current_app.logger` | Any route or app-context helper | Request-level events, route errors |
| `logging.getLogger(__name__)` | Any module | Module-level diagnostics |
| `app_db/audit.py::log_audit()` | Security mutations | User CRUD, role change, password change, settings |
| `flask_app/logging_config.py` | App startup | Configures handlers, levels, formatters |

Log levels: `DEBUG` (diagnostics), `INFO` (significant state changes), `WARNING` (unexpected-but-handled), `ERROR` (caught exceptions).

---

## 12. Duplication Prevention Map

Before adding any new code, check here first:

| If you need... | Use this — don't create a new one |
|----------------|----------------------------------|
| Role check in a route | `@role_required(...)` from `permissions.py` |
| Role display label | `get_role_display_name()` from `user_roles.py` |
| Capability set | Named frozenset from `user_roles.py` |
| Raw SQL execution | `get_sql_engine()` from `engine.py` |
| DB URI | `build_database_uri()` from `config.py` |
| Audit entry | `log_audit()` from `audit.py` |
| Safe file name | `secure_filename()` from `werkzeug.utils` |
| Markdown rendering | `markdown_to_safe_html()` from `lib/markdown_utils.py` |
| Notification dispatch | `dispatch_notifications()` from `notifications.py` |
| Test mock user | `_MockUser` from `tests/conftest.py` |
| Shared form styles | `form-group`, `form-label`, `form-control` from `components.css` |
| Shared button styles | `btn btn-primary`, `btn btn-secondary`, etc. from `components.css` |
| Shared table/CRUD styles | `crud-panel`, `crud-panel-title` from `crud.css` |

---

## 13. Recommended Feature Insertion Path

When adding a **new business feature**, follow this exact order:

1. Add SPEC entry in `docs/SPECS.md`.
2. Add DB helper file `app_db/<feature>.py` (or add functions to existing one).
3. If new ORM model needed: add nullable model to `app_db/models.py`.
4. Add blueprint `flask_app/routes/<feature>.py`.
5. Register blueprint in `flask_app/__init__.py`.
6. Add templates `templates/<feature>/`.
7. Add CSS module `static/css/<feature>.css` + import in `base.css`.
8. Add tests `tests/unit/test_<feature>.py` and/or `tests/integration/test_<feature>.py`.
9. If Streamlit page needed: add `streamlit_pages/<name>.py` and register in `streamlit_app.py`.
10. Update `docs/SPECS.md` with verification evidence.
