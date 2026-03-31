# TrueOps Architecture Overview

This document summarizes the current repository architecture as implemented.

## 1) Runtime topology
- `run.py` orchestrates two processes:
  - Flask gateway (`flask_server.py`) on `FLASK_PORT` (default `5001`)
  - Streamlit app (`streamlit_app.py`) on `STREAMLIT_PORT` (default `8501`)
- `/analytics` is served by Flask (`flask_app/routes/iframe_app_streamlit.py`) and embeds Streamlit:
  - debug/dev: `http://localhost:<STREAMLIT_PORT>`
  - production: `/streamlit/` proxy path

## 2) Application layers and boundaries

### Flask gateway (`flask_app/`)
- Factory: `flask_app/__init__.py`
  - initializes extensions (DB, CSRF, limiter, login manager)
  - sets security headers and error handlers
  - injects permission flags into template context
  - registers all blueprints
- Routing layer: `flask_app/routes/*.py`
  - each business domain has a dedicated blueprint

### Data/domain layer (`app_db/`)
- Core entities: `app_db/models.py`
- Role and capability source of truth: `app_db/user_roles.py`
- Domain helpers (query/business logic):
  - `app_db/change_management.py`
  - `app_db/service_desk.py`
  - `app_db/docs.py`
  - `app_db/notifications.py`
  - `app_db/organizations.py`
  - `app_db/shift_scheduler.py`
  - `app_db/shift_scheduler_rules.py`
  - `app_db/personal_notes.py`
  - `app_db/user_contacts.py`
  - `app_db/app_settings.py`

### Presentation layer (`templates/`, `static/css/`)
- Server-rendered Jinja templates with Alpine + HTMX enhancement
- Shared shell/layout: `templates/base.html`
- Feature templates mirror blueprint domains
- CSS modular architecture in `static/css/` with design tokens in `variables.css`

### Analytics layer (`streamlit_pages/`)
- Streamlit multipage definitions in `streamlit_app.py`
- Pages:
  - `streamlit_pages/ops_reporting.py`
  - `streamlit_pages/service_desk_analytics.py`

## 3) Route surface and service boundaries

Key route modules and responsibilities:
- `health.py`: `/health`
- `home.py`: `/`, todo/notepad fragments
- `auth.py`: `/login`, `/signup`, `/logout`, `/account`, legacy `/profile` + `/change-password`, `/auth-check`
- `admin.py`: `/admin`, admin settings/user management fragments
- `docs.py`: docs index/tag/view/editor/upload/attachments/admin housekeeping
- `change_management.py`: list/create/view/edit/delete/comments/approvals/status/attachments
- `service_desk.py`: list/create/view/edit/delete/assign/comments/status/attachments
- `notifications.py`: badge/list fragments, read/read-all, go-to-link, index
- `organizations.py`: organizations CRUD + list fragment
- `shift_scheduler.py`: schedule index/config/templates/assignment/auto-assign/fragments/api

## 4) Data flow patterns

### Auth/session flow
1. Request hits Flask route
2. `@login_required` protects private surfaces
3. user loaded via `login_manager.user_loader`
4. role/capability checks use helpers (`role_required`, `admin_required`, `can_*`, `is_*`)

### CRUD flow (common)
1. GET route renders form/list template
2. POST route validates input and permissions
3. domain helper in `app_db/<feature>.py` performs writes
4. route returns redirect/fragment and flash feedback
5. optional notification + audit events emitted

### Fragment/interaction flow
- HTMX endpoints return partial templates (`_list_fragment`, `_badge`, `_panel_list`, scheduler fragments)
- Alpine handles local interaction state (modals, toggles, date/time widget, dropdown behavior)

## 5) Security model
- Auth: Flask-Login (`@login_required`)
- Authorization: decorators in `flask_app/routes/permissions.py` + role helpers in `app_db/user_roles.py`
- CSRF: Flask-WTF token injection; forms include CSRF hidden input
- Rate limiting: Flask-Limiter on sensitive endpoints (auth/account)
- Audit logging: `app_db/audit.py` and usage in auth/admin/profile flows
- Security headers and error handling configured centrally in app factory

## 6) Testing strategy
- `tests/conftest.py` provides app/client/login fixtures
- Unit tests (`tests/unit/`): pure logic and helper behavior
- Integration tests (`tests/integration/`): route behavior and permission flow
- Coverage targets configured in `pytest.ini`
- Existing verification baseline:
  - `pytest tests/ -v`
  - `ruff check .`
  - `ruff format . --check`
  - `python3 -m compileall -q app_db flask_app flask_server.py scripts`

## 7) Conventions that shape maintainability
- Keep route files focused on HTTP/request orchestration
- Keep business logic in `app_db` helpers
- Keep templates server-first and progressively enhanced
- Keep roles/capabilities centralized (no duplicated role literals)
- Keep CSS tokenized and modular; avoid inline styling
