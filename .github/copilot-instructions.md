# TrueOps Copilot Instructions

These instructions are repository-specific. Follow them before generating or editing code.

## 1) Required context before editing
- Read `AGENTS.md` first for architecture/security constraints.
- Use these as source of truth for implementation style:
  - `docs/SPECS.md`
  - `docs/FRAMEWORK_REFERENCE.md`
  - `docs/TESTING.md`
  - `docs/ROLES_AND_PERMISSIONS.md`
  - `static/css/RULE.md`
- Prefer existing patterns over introducing new abstractions.

## 2) Stack and architecture constraints
- Backend: Flask app-factory (`flask_app/__init__.py`) with blueprint routes in `flask_app/routes/`.
- Data layer: PostgreSQL + Flask-SQLAlchemy models in `app_db/models.py`; domain helpers in `app_db/*.py`.
- Frontend: Server-rendered Jinja templates + Alpine.js for local state + HTMX for server-driven fragments.
- Analytics: Streamlit pages under `streamlit_pages/`, embedded via `/analytics` iframe route.
- Security controls must remain active: Flask-Login, Flask-WTF CSRF, rate limiting, audit logs.

## 3) Naming and coding conventions
- Python: `snake_case` functions/variables, `PascalCase` classes, type hints on public functions.
- Routes: keep existing route style and blueprint organization (no route dumping into unrelated files).
- Templates/CSS: kebab-case class names with feature prefixes (`change-mgmt-*`, `service-desk-*`, `docs-*`, `home-*`).
- Roles: never hardcode role arrays in templates/routes; use helpers from `app_db/user_roles.py` and injected template flags.

## 4) File placement rules
- Route handlers: `flask_app/routes/<feature>.py`
- Domain data logic/query helpers: `app_db/<feature>.py`
- ORM entities/columns: `app_db/models.py`
- Shared template macros/components: `templates/components/`
- Feature templates: `templates/<feature>/...` or established top-level template files already used by that feature
- Feature styles: `static/css/<feature>.css` and import in `static/css/base.css` when adding a new module
- Tests:
  - Unit logic: `tests/unit/test_<module>.py`
  - Route/permission integration: `tests/integration/test_<feature>.py`

## 5) Preferred abstractions and reuse
- Use existing permission decorators/helpers:
  - `@login_required`
  - `role_required(...)` / `admin_required(...)`
  - `can_*` / `is_*` helpers from `app_db.user_roles`
- Reuse existing UI primitives:
  - buttons: `btn`, `btn-primary`, `btn-secondary`, `btn-ghost`, `btn-danger`
  - forms: `form-group`, `form-label`, `form-control`
  - panels/cards: `crud-panel`, `card`, feature card classes
  - macros: `templates/components/modal.html`, `templates/components/combobox.html`
- Reuse design tokens from `static/css/variables.css`; avoid one-off style values.

## 6) Forbidden anti-patterns
- Do not introduce SQLite paths or SQLite-specific assumptions.
- Do not bypass CSRF for state-changing forms.
- Do not bypass authorization checks on protected routes.
- Do not add inline `style="..."` blocks or duplicate CSS utilities already in `static/css/`.
- Do not add React/Vue or other heavy frontend frameworks.
- Do not use `print()`/`console.log()` for production behavior.
- Do not write unparameterized raw SQL.

## 7) Testing expectations
- Follow `docs/TESTING.md` fixture patterns (`client`, `logged_in_admin_client`, etc.).
- Add tests for behavior changes:
  - unit tests for pure helper logic
  - integration tests for route/view/permission behavior
- Baseline verification commands when code changes:
  - `pytest tests/ -v`
  - `ruff check .`
  - `ruff format . --check`
  - `python3 -m compileall -q app_db flask_app flask_server.py scripts`

## 8) Safe refactor rules
- Keep route contracts, template names, and endpoint names stable unless explicitly requested.
- Preserve status enums, role semantics, and workflow transitions already encoded in `app_db` helpers.
- Refactor one layer at a time (route, helper, template) and verify after each meaningful step.
- When editing a feature, inspect adjacent files first (route + helper + template + CSS + tests).

## 9) UI/UX consistency rules

### Design consistency
- Match existing page structures:
  - CRUD standard: breadcrumb → header card → main/sidebar grid (`templates/change_management/create.html`)
  - Settings standard: breadcrumb → header → aside nav + main (`templates/account.html`)
- Keep `body_class` and container structure consistent (`content-top`, `container page-content-full`).

### Component reuse
- Reuse existing component and utility classes before adding new ones.
- If a UI pattern appears repeatedly, adapt existing feature patterns instead of inventing new markup structure.

### Form UX standards
- Always show clear labels and preserve existing hint/error phrasing style.
- Keep server-side validation feedback via flash/toast patterns already used in `base.html`.
- Preserve current post-submit loops: redirect + success feedback for successful writes.

### Accessibility
- Keep semantic structure (`nav`, `main`, `section`, `aside`) and ARIA labels used in templates.
- Keep icon semantics: decorative Lucide icons should be `aria-hidden="true"`.
- Preserve focus-visible behavior and avoid removing keyboard interactions for Alpine/HTMX components.

### UI state handling
- For async/fragments, follow existing HTMX patterns (`hx-get`, `hx-post`, `hx-target`, `hx-swap`, `hx-trigger`).
- Preserve loading/empty/error states already used in list fragments and panel components.
- For Alpine state, scope `x-data` narrowly to the interactive component.
