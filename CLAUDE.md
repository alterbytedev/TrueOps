# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Primary Reference

**Read `AGENTS.md` first.** It contains the authoritative repo map, route inventory, change playbooks, UI/UX standards, security rules, and known gotchas. This file summarizes orientation; AGENTS.md has the details.

---

## Commands

```bash
# Dev setup
pip install -r requirements.txt
pip install -r requirements-dev.txt   # testing/linting tools

# Run (dev: Flask on 5001 + Streamlit on 8501)
python3 run.py

# Run (prod: Gunicorn + Streamlit, expects Nginx)
python3 run.py --prod

# Database migrations
flask db upgrade
flask db migrate -m "description"

# Tests
pytest                      # all tests with coverage
pytest tests/unit/          # unit tests only
pytest tests/integration/   # integration tests only
pytest -x -q                # fast, stop on first failure

# Code quality
ruff check .                # lint
ruff check . --fix          # auto-fix lint
ruff format .               # format
mypy .                      # type check

# Compile check (fast sanity before committing)
python3 -m compileall -q app_db flask_app flask_server.py scripts

# Admin user management
python3 scripts/manage_admin.py create <username> <email> <password>
python3 scripts/manage_admin.py list

# Makefile shortcuts (wraps the above)
make run / make test / make lint / make lint-fix / make format / make type-check / make check
```

Pre-commit hooks: `make hooks` (runs `ruff check --fix` + `ruff format` on commit).

---

## Architecture

**Type**: Flask authentication gateway + embedded Streamlit dashboards.

**Runtime**: `run.py` spawns two subprocesses — Flask (`flask_server.py`, port 5001) and Streamlit (`streamlit_app.py`, port 8501). In production, Nginx reverse-proxies both; Streamlit is gated via `/auth-check` (`nginx auth_request`).

**Database**: PostgreSQL only (no SQLite). ORM: Flask-SQLAlchemy (`app_db/models.py`). Migrations: Alembic via Flask-Migrate. Raw SQL via `app_db/engine.py` for reporting/complex queries.

**Layer map**:

| Layer | Location | Role |
|-------|----------|------|
| App factory + extensions | `flask_app/__init__.py`, `flask_app/extensions.py` | Creates Flask app, registers blueprints, configures login, CSRF, rate-limiter |
| Route blueprints | `flask_app/routes/` | One file per feature; `permissions.py` provides auth decorators (not a blueprint) |
| DB models & helpers | `app_db/` | ORM models in `models.py`; feature-scoped CRUD + raw SQL helpers in `app_db/<feature>.py` |
| Stateless utilities | `lib/` | `rest_client.py`, `markdown_utils.py`, `version.py` — no Flask/DB deps |
| Templates | `templates/` | Jinja2; `base.html` is the root layout; `_*.html` files are HTMX partials |
| CSS | `static/css/` | `base.css` imports all modules; design tokens in `variables.css` |
| Streamlit pages | `streamlit_pages/` | Registered in `streamlit_app.py`; business logic stays in `app_db`/Flask |

**Auth**: Session-based (Flask-Login). Roles: `viewer`, `operator`, `editor`, `change_approver_1`, `change_approver_2`, `admin`, `auditor`, `requestor`. Use `@login_required` and `role_required(...)` from `flask_app/routes/permissions.py`.

**Frontend pattern**: Alpine.js for local UI state (toggles, dropdowns, panels); HTMX for server-driven content swaps (notification panel, list fragments). Lucide icons via local vendor bundle (`static/js/vendor/`). No inline `style="..."` — use design-system classes only.

**Key feature modules**: Change Management (2-stage approval workflow), Service Desk (IT ticketing), Shift Scheduler, Docs (Markdown + attachments), Notifications (real-time HTMX badge + panel), Personal Notes/Todos, Admin Panel.

---

## Environment

Provide either `DATABASE_URL` (`postgresql+psycopg2://user:pass@host:port/db`) **or** all five `DB_*` variables (`DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `DB_NAME`). Also set `SECRET_KEY` (required in production).

---

## Key Conventions

- **Every POST form** must include `<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">`.
- **New feature pages**: extend `base.html`, set `body_class` to `content-top <feature>-page`, wrap content in `<div class="container page-content-full">`. Follow the canonical skeleton in `AGENTS.md §8.5` (breadcrumb → card header → two-column grid → footer). Reference template: `templates/change_management/create.html`.
- **CSS**: Use design tokens from `variables.css`; add feature CSS to `static/css/<feature>.css` and import it in `base.css`. See `static/css/RULE.md`.
- **New blueprint**: register it in `flask_app/__init__.py`; add nav link in `templates/base.html`.
- **ORM vs raw SQL**: ORM for core entities; raw SQL (`app_db/engine.py`) for reporting and complex joins.
- **Spec-driven workflow**: for non-trivial changes, create a `SPEC-*` entry in `docs/SPECS.md` before implementing. See `AGENTS.md §1.1`.
