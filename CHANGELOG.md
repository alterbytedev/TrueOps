# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

---

## [1.1.2] — 2026-03-31

### Fixed

- Minor bug fixes and dependency updates.
- Small performance improvements in change management listing.

---

## [1.1.1] — 2026-03-16

### Added

- Allow multiple attachments per change request while keeping the upload UI backwards compatible.

### Changed

- Remove `AGENTS.md` from the docs directory and centralize all references around the consolidated root-level copy.
- Polish the Change Management UI card layout, headers, and responsive grid so it matches the refreshed design harmony.
- Refine change request status handling and approval copy to align with the reworked nomenclature while keeping legacy guidance updated.

---

## [1.1.0] — 2026-03-13

### Added

**Code Quality**
- `pyproject.toml` with Ruff linter/formatter configuration (replaces ad-hoc style checks)
- Type hints (`from __future__ import annotations`) across `app_db/`, `flask_app/`, and `lib/`
- `validate_password()` helper in `app_db/models.py` — enforces uppercase, lowercase, digit rules
- Docstrings on all public functions in `app_db/`, `flask_app/`, and `lib/`
- `flask_app/logging_config.py` — structured logging with rotating file support in production

**Security**
- `Flask-Limiter` rate limiting on `/login` (10/min), `/signup` (5/min), `/change-password` (5/min)
- Security headers via `@app.after_request`: `X-Content-Type-Options`, `X-XSS-Protection`,
  `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy`, `Strict-Transport-Security` (prod only)
- Session hardening: `SESSION_COOKIE_HTTPONLY=True`, `SESSION_COOKIE_SAMESITE=Lax`,
  `SESSION_COOKIE_SECURE=True` (prod), `PERMANENT_SESSION_LIFETIME=8h`
- `app_db/audit.py` — `AuditLog` ORM model and `log_audit()` helper for security event recording
- Audit events wired into login, signup, logout, password change, user create/edit/delete, settings change
- `flask_app/routes/health.py` — unauthenticated `/health` endpoint (JSON; checks DB connectivity)
- 429 rate-limit error handler with user-friendly flash message

**Migrations**
- `Flask-Migrate` (Alembic) integration; `Migrate(app, db)` initialised in `create_app()`
- `flask db upgrade` / `flask db migrate` now available for schema change management

**Error Pages**
- `templates/errors/404.html` — custom 404 page with "Go Home" and "Go Back" buttons
- `templates/errors/500.html` — custom 500 page with "Go Home" and "Try Again" buttons
- `@app.errorhandler(404)`, `@app.errorhandler(500)`, `@app.errorhandler(429)` registered in factory
- `static/css/errors.css` — styles for error pages (imported via `base.css`)

**Tests**
- `tests/unit/test_models.py` — User password hashing, role setting, ChangeRequest display_id, validate_password
- `tests/unit/test_markdown_utils.py` — markdown rendering and XSS sanitization
- `tests/integration/test_auth.py` — login, signup, logout, change-password, auth-check flows
- `tests/integration/test_admin.py` — admin access control, viewer denial
- `tests/integration/test_error_pages.py` — 404 handling and `/health` endpoint
- Coverage now includes `app_db.models`, `lib.markdown_utils`, `flask_app.routes.auth`, `flask_app.routes.admin`

**Developer Experience**
- `Makefile` with targets: `install`, `install-dev`, `run`, `run-prod`, `test`, `lint`, `format`,
  `type-check`, `check`, `migrate`, `admin`, `clean`, and more
- `.pre-commit-config.yaml` — Ruff lint + format hooks on every commit
- `.env.example` — fully documented environment variable template
- `requirements-dev.txt` updated with `ruff>=0.4.0`, `mypy>=1.8.0`, `pre-commit>=3.6.0`

**Documentation**
- `CONTRIBUTING.md` — beginner-friendly setup guide, code style rules, PR checklist
- `docs/TUTORIAL.md` — end-to-end walkthrough: Flask page → CRUD feature → Streamlit page → tests
- `CHANGELOG.md` — this file
- Admin panel UI updated with a read-only Audit Log table (last 100 events)

### Changed

- `run.py` — replaced `print()` with Python `logging` module; added docstrings
- `app_db/models.py` — added type hints, docstrings, `validate_password()`, `__repr__()` methods
- `app_db/config.py` — added docstrings and `from __future__ import annotations`
- `app_db/engine.py` — added type hints and docstrings
- `app_db/__init__.py` — exports `AuditLog`, `log_audit`, `get_recent_audit_logs`, `validate_password`
- `flask_app/__init__.py` — integrated Migrate, Limiter, logging, security headers, session config,
  error handlers, request timing logger
- `flask_app/extensions.py` — added `limiter = Limiter(...)` instance
- `flask_app/routes/auth.py` — password validation uses `validate_password()`; audit logging wired in
- `flask_app/routes/admin.py` — audit logging on user create/edit/delete/settings; audit log in template
- `flask_app/routes/permissions.py` — added type hints and full docstring
- `requirements.txt` — added `Flask-Migrate>=4.0.0`, `Flask-Limiter>=3.5.0`
- `pytest.ini` — delegates to `pyproject.toml [tool.pytest.ini_options]`

---

## [1.0.0] — Initial Release

### Added

- Flask authentication gateway with Flask-Login and Flask-WTF CSRF
- PostgreSQL-backed user management with roles: `viewer`, `editor`, `approval1`, `approval2`, `admin`
- Admin panel: add, edit, delete users; toggle self-service signup
- Streamlit dashboard embedded via Flask-protected iframe
- Change management module with two-stage approval workflow
- Documentation system with markdown editor and file attachments
- Example CRUD feature (raw SQL pattern)
- Example API form (server-side external API call)
- Multipage Streamlit navigation with CRUD examples (table view, pagination, data editor)
- Role-based access decorators: `@role_required`, `@admin_required`
- `scripts/manage_admin.py` — CLI for creating/listing admin users
- `scripts/kill_ports.py` — free Flask/Streamlit ports
- `scripts/docs_attachments_housekeeping.py` — orphan attachment cleanup
- Unit and integration tests (config, user_roles, rest_client, permissions)
- Production deployment: Gunicorn + Nginx + systemd (see `docs/DEPLOYMENT.md`)
- Full documentation suite: `README.md`, `AGENTS.md`, `docs/FRAMEWORK_REFERENCE.md`,
  `docs/DEPLOYMENT.md`, `docs/TESTING.md`, `docs/SPECS.md`, `docs/CLEAN_FRAMEWORK.md`,
  `docs/PROMPTING_GUIDE.md`

[Unreleased]: https://github.com/ramadlana/TrueOps/compare/v1.1.0...HEAD
[1.1.0]: https://github.com/ramadlana/TrueOps/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/ramadlana/TrueOps/releases/tag/v1.0.0
