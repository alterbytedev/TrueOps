# AGENTS.md

## 1) Mission
Use this file as the fast execution guide for this repo.

- App type: Flask auth gateway + Streamlit dashboard wrapper
- Primary DB: PostgreSQL only
- Auth/session: Flask-Login + Flask-WTF CSRF
- ORM: Flask-SQLAlchemy (`User`, `DocumentationPage`)
- SQL access pattern: ORM for core entities, raw SQL for feature/reporting helpers
- Python target: 3.10+

## 1.1) Delivery Mode (Spec-Driven)
Work in spec-first mode for any non-trivial change.

- Shared spec file: `docs/SPECS.md`
- Rule: plan -> implement -> verify -> update spec evidence
- If scope changes, update `docs/SPECS.md` first, then code

Minimum agent behavior:
1. Map request to an existing spec or create a new `SPEC-*` entry in `docs/SPECS.md`.
2. Confirm files/routes/tables impacted before editing.
3. Implement only what is in scope for that spec.
4. Verify against spec acceptance criteria.
5. Record verification evidence in the spec change log/evidence section.

---

## 2) System Snapshot

### Runtime shape
- `run.py` starts **two processes**:
  - Flask app (`flask_server.py`) on `FLASK_PORT` (default `5001`)
  - Streamlit app (`streamlit_app.py`) on `STREAMLIT_PORT` (default `8501`)
- In `--prod` mode, Streamlit is served behind `/streamlit/` (Nginx proxies to it).
- Home route (`/`) is login-protected; `/iframe-app-streamlit` serves the page that embeds the Streamlit iframe (dev: localhost:8501, prod: `/streamlit/`).

### Core stack
- Flask 3.x
- Flask-Login
- Flask-WTF (`csrf` + per-form token)
- Flask-SQLAlchemy
- SQLAlchemy engine (`app_db/engine.py`) for raw SQL
- Streamlit multipage navigation (`streamlit_app.py`)

---

## 3) Repo Map (What lives where)

- `flask_app/`
  - `__init__.py`: app factory, extension setup, blueprint registration, CSRF error handling (import/register blueprints here)
  - `extensions.py`: extension instances (`login_manager`, `csrf`)
  - `routes/`: blueprints per feature
  - `routes/__init__.py`: package marker (required for `from flask_app.routes.<module> import bp`)
  - `routes/permissions.py`: decorators `role_required`, `admin_required` (not a blueprint)
  - `routes/auth.py`, `admin.py`, `home.py`, `docs.py`, `example_crud.py`, `example_api_form.py`, `iframe_app_streamlit.py`: blueprints
- `app_db/`
  - `__init__.py`: re-exports `db`, `User`, `DocumentationPage`, `get_sql_engine`, `build_database_uri`, role helpers, etc.
  - `base.py`: shared SQLAlchemy instance (`db`)
  - `config.py`: DB URI builder from env
  - `models.py`: ORM models (`User`, `DocumentationPage`)
  - `user_roles.py`: role constants/normalization + startup role-column ensure/backfill
  - `app_settings.py`: key-value app settings (e.g. `allow_signup`); admin-only writes
  - `docs.py`: docs query + persistence helpers
  - `docs_attachments.py`: docs attachment reference scan + orphan housekeeping helpers
  - `engine.py`: shared SQL engine for raw SQL features
  - `example_crud.py`: feature table bootstrap helper; `ensure_example_crud_table()` creates `example_crud_items` on first use
- `lib/`
  - Reusable utilities and integrations used by Flask routes, Streamlit pages, or scripts when needed.
  - **Prefer putting here:** REST/HTTP API clients (`rest_client.py`), external service helpers (Slack, email, Stripe), pure utility functions (formatting, parsing, validation), third-party SDK wrappers.
  - **Keep elsewhere:** Database logic → `app_db/`; Flask routes/blueprints → `flask_app/`; feature-specific business logic tightly coupled to one feature → `app_db/<feature>.py` or the route itself.
  - **Design:** Keep modules stateless and framework-agnostic where possible. Avoid importing Flask or Streamlit; use parameters or env vars for config. Makes code testable and reusable across routes, pages, and scripts.
  - Current: `rest_client.py` — REST API helpers (e.g. JSONPlaceholder); server-side only; secrets via env vars.
- `templates/`: Jinja pages (extend `base.html`; no inline styles). Includes `base.html`, `home.html`, `login.html`, `signup.html`, `admin.html`, `docs_index.html`, `docs_view.html`, `docs_editor.html`, `example_crud.html`, `example_form.html`, `example_api_form.html`, `iframe_app_streamlit.html`, `change_password.html`, `components/modal.html`. **Lucide Icons** loaded via CDN in `base.html`; use `<i data-lucide="icon-name"></i>` (see [lucide.dev/icons](https://lucide.dev/icons)).
- `static/css/`: Modular stylesheets. `base.css` is the entry point that imports `variables.css`, `reset.css`, `inputs.css`, `navbar.css`, `home.css`, `footer.css`, `showcase.css`, `components.css`, `docs.css`, `utilities.css`, `crud.css`, `admin.css`, `dashboard.css`. See `docs/FRAMEWORK_REFERENCE.md` Part II — Design System and `static/css/RULE.md` for CSS contribution guidelines.
- `static/images/`: Static assets (logos, images). Referenced from templates.
- `streamlit_pages/`: Streamlit page modules (e.g. `home.py`, `example/*.py`). Registered in `streamlit_app.py` via `st.Page(...)` and `st.navigation(...)`.
- `scripts/`: `manage_admin.py`, `kill_ports.py`, `docs_attachments_housekeeping.py`
- Root entrypoints:
  - `run.py`: starts Flask + Streamlit (use `--prod` for production)
  - `flask_server.py`: Flask app
  - `streamlit_app.py`: Streamlit multipage app

---

## 4) Read-First Order (Orientation path)
Read these in order when starting a task:

1. `flask_app/__init__.py`
2. `app_db/__init__.py`
3. `flask_app/routes/auth.py`
4. `flask_app/routes/admin.py`
5. `flask_app/routes/example_crud.py`
6. `flask_app/routes/docs.py`
7. `templates/base.html`
8. `run.py`
9. `docs/FRAMEWORK_REFERENCE.md` (when adding or changing templates/CSS — Part II Design System, Part III Base CSS)
10. `static/css/RULE.md` (when adding or changing CSS — contribution guidelines)

---

## 5) Route & Blueprint Inventory

### Active blueprints
- `home`
- `auth`
- `admin`
- `example_crud`
- `example_api_form`
- `docs`
- `iframe_app_streamlit`

### Route groups (high-level)
- `home`
  - `/` (requires login)
- `auth`
  - `/login`
  - `/signup`
  - `/logout`
  - `/change-password`
  - `/auth-check`
- `admin`
  - `/admin`
  - `/admin/settings`
  - `/admin/add`
  - `/admin/edit/<user_id>`
  - `/admin/delete/<user_id>`
- `example_crud`
  - `/example-crud`
  - `/example-crud/create`
  - `/example-form` (GET: form page, POST: create item)
  - `/example-crud/edit/<item_id>`
  - `/example-crud/delete/<item_id>`
- `example_api_form`
  - `/example-api-form` (GET/POST: form submits to JSONPlaceholder API via backend)
- `docs`
  - `/docs`
  - `/docs/<slug>`
  - `/docs/tag/<tag>`
  - `/docs/editor/<doc_id>` (GET/POST)
  - `/docs/upload-image` (POST)
  - `/docs/attachments/<filename>`
  - `/docs/admin/attachments-housekeeping` (POST)
  - `/docs/admin/delete/<doc_id>` (POST)
- `iframe_app_streamlit`
  - `/iframe-app-streamlit` (protected; embeds Streamlit in iframe)

---

## 6) Environment Contract

Use either:
- `DATABASE_URL`

Or all of:
- `DB_USER`
- `DB_PASSWORD`
- `DB_HOST`
- `DB_PORT`
- `DB_NAME`

Also:
- `SECRET_KEY`:
  - Required in production (`FLASK_DEBUG=False`)
  - Strongly recommended in development
- Optional runtime ports:
  - `FLASK_PORT` (default `5001`)
  - `STREAMLIT_PORT` (default `8501`)

### Non-negotiables
- Do not reintroduce SQLite configuration.
- Do not hardcode credentials or secrets.

---

## 7) Standard Commands

- Install deps:
  - `pip install -r requirements.txt`
- Run app (dev):
  - `python3 run.py`
- Run app (prod wiring):
  - `python3 run.py --prod`
- Create/promote admin:
  - `python3 scripts/manage_admin.py create <username> <email> <password>`
- List users:
  - `python3 scripts/manage_admin.py list`
- Free Flask/Streamlit ports (Linux/macOS):
  - `python3 scripts/kill_ports.py`
- Docs attachments housekeeping (dry-run default):
  - `python3 scripts/docs_attachments_housekeeping.py --include-legacy`
- Docs attachments housekeeping apply (move orphans to trash):
  - `python3 scripts/docs_attachments_housekeeping.py --apply --include-legacy`
- Run tests:
  - `pip install -r requirements-dev.txt && pytest`
  - Tests focus on core auth/config/permissions; see [TESTING.md](TESTING.md) for layout and how to add tests.

---

## 8) Change Playbooks

### Add a protected Flask route
1. Add endpoint in `flask_app/routes/<feature>.py`.
   - When adding a new feature, add tests per [TESTING.md](TESTING.md).
2. Use `@login_required` for protected access.
3. Add template in `templates/<feature>/...` or reuse existing pages.
4. Use explicit `url_for("<blueprint>.<endpoint>")` in redirects/templates.
5. If new blueprint: **import** at top of `flask_app/__init__.py` (e.g. `from flask_app.routes.my_feature import bp as my_feature_bp`) and **register** inside `create_app()` with `app.register_blueprint(my_feature_bp)`.
6. **Layout**: For full-width feature pages (forms, content), use `class="container page-content-full"` with `{% block body_class %}content-top{% endblock %}`. See §13 Done Checklist and `.page-content-full` in `crud.css`.

### Add a CRUD feature
1. Create `flask_app/routes/<feature>.py` with a dedicated blueprint.
2. Put DB logic in `app_db/<feature>.py`.
3. ORM for core entities; raw SQL for reporting/complex queries.
4. Add template(s) in `templates/` (e.g. `templates/<feature>.html` or `templates/<feature>/` for multi-file features).
5. Add nav link in `templates/base.html` if user-facing.

### Add a Streamlit page
1. Add module under `streamlit_pages/` (e.g. `streamlit_pages/my_page.py`). Include `import streamlit as st`.
2. In `streamlit_app.py`: add `my_page = st.Page("streamlit_pages/my_page.py", title="My Page", icon="...")` and add `my_page` to one of the lists in `st.navigation({...})`.
3. Keep business logic in `app_db`/Flask helpers, not in the Streamlit view.

### Full-width feature page layout
For form/content pages that need full width on PC and responsive on mobile:
1. Add `{% block body_class %}content-top{% endblock %}` to the template.
2. Wrap content in `<div class="container page-content-full">`.
3. Use design system classes inside (e.g. `card`, `form-compact`, `crud-panel`). See `templates/example_api_form.html` for reference.
4. Content width is controlled by tokens in `variables.css` (`--content-max`, `--content-reading-max`, `--content-narrow-max`, `--content-padding`); pages stay wide on PC and responsive on phone/tablet.

### Use Lucide Icons
- **Loaded in**: `templates/base.html` (CDN, v0.460.0); `lucide.createIcons()` runs on `DOMContentLoaded`.
- **Usage**: `<i data-lucide="icon-name" aria-hidden="true"></i>` where `icon-name` is the Lucide identifier (e.g. `arrow-left`, `pencil`, `trash-2`).
- **Browse**: [lucide.dev/icons](https://lucide.dev/icons)
- **Sizing**: For inline icons, use parent classes `.docs-back` or `.docs-inline-action` (styled in `docs.css`). For modals, use `.app-modal-danger-icon` (in `components.css`). See `docs/FRAMEWORK_REFERENCE.md` §10.7.

---

## 9) ORM vs Raw SQL Decision Rule

Use ORM (`app_db/models.py`) when:
- Modeling core domain entities.
- Doing standard CRUD/filtering.
- Needing reusable model semantics.

Use raw SQL (`app_db/<feature>.py` + `engine.py`) when:
- Building reporting/analytics paths.
- Query shape is complex (joins/aggregations/windows).
- Table is feature-scoped and not worth full ORM model overhead.

Always:
- Source DB URI from `app_db/config.py` only.
- Keep heavy DB logic out of routes/templates.

---

## 10) Security & Template Rules

### Forms
Every HTML `POST` form must include:
```html
<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
```

### Auth and authorization
- Login state is managed by Flask-Login session.
- Admin-only behavior is enforced by role-based checks (`role_required("admin", ...)`).
- Protect non-public pages with `@login_required`.

---

## 11) Compatibility & Refactor Guardrails

### Legacy compatibility files
- `models.py`
- `flask_app/models.py`

For new code, import from `app_db`.

### Safe refactor rules
- If renaming blueprints or endpoints, update **all** `url_for(...)` usages.
- Keep docs aligned when structure changes:
  - `README.md` (root)
  - `AGENTS.md`, `DEPLOYMENT.md`, `FRAMEWORK_REFERENCE.md` (in docs/)
- To remove all demo features (example CRUD, docs, iframe-app-streamlit, Streamlit examples) and get a minimal framework, follow **`CLEAN_FRAMEWORK.md`** (in this folder).

---

## 12) Known Gotchas

- Streamlit proxy behavior differs by mode (`/streamlit/` in prod).
- Missing CSRF token in templates will break form submissions.
- `db.create_all()` runs in app factory; avoid relying on it for non-ORM raw SQL tables.
- Docs uploads now write to `uploads/attachments/docs`; `/docs/attachments/<filename>` also falls back to legacy `uploads/attachments/changemanagement`.
- User roles are `viewer`, `editor`, `approval1`, `approval2`, `admin`; role is the single source for authorization checks.
- Sign up can be disabled by admin via **Admin Panel → Site settings** (“Allow new sign ups” toggle); when disabled, `/signup` redirects to login and the Sign Up nav link is hidden.

---

## 13) Done Checklist (before handing off)

Run:
```bash
python3 -m compileall -q app_db flask_app flask_server.py scripts models.py
```

Recommended if available:
- `pytest`

When changing templates/CSS, follow `docs/FRAMEWORK_REFERENCE.md` (Design System & Base CSS) and `static/css/RULE.md`:
- **Content width tokens** (in `variables.css`): Use `--content-max` (1280px) for wide pages (index, CRUD, home); `--content-reading-max` (960px) for reading/editor prose; `--content-narrow-max` (720px) for narrow forms. Use `--content-padding` for horizontal padding. Keeps page width consistent across PC (wide) and responsive on phone/tablet.
- **Full-width feature pages**: Use `class="container page-content-full"` on the main content wrapper and `{% block body_class %}content-top{% endblock %}` for full-width, responsive layout. Reusable for forms, content pages, etc. Defined in `crud.css`. Avoid narrow wrappers (e.g. 640px) that feel cramped on PC.
- **Design tokens**: Use tokens from `variables.css`; avoid hardcoded colors, shadows, radii; use `var(--transition)` for transitions. Tokens include `--accent-hover`, `--destructive-hover`, `--primary-darker`, `--radius-pill`, `--radius-xl`, `--shadow-sm/md/lg`.
- **Class consistency**: Prefer shared classes (`btn`, `btn-primary`, `form-control`, `crud-panel`) over feature-specific variants; use `docs-btn` only in docs section. Reuse `action-btn` for table row actions (admin, CRUD).
- **Utilities and reuse**: Prefer shared utilities (e.g. `.scrollbar-thin`); reuse existing classes (`btn`, `form-control`, `crud-panel-title`, etc.); extract repeated patterns into base classes when structure appears 3+ times
- **File organization**: Add styles to the appropriate module in `static/css/`; create new modules only when feature-scoped; add new imports in `base.css` if needed; keep one media query block per breakpoint at end of each file
- **Module rules**: `variables.css` — tokens only; `utilities.css` — reusable utilities only; feature files (`home.css`, `docs.css`, etc.) — use `home-*`, `docs-*` prefixes
- **No inline styles**: No inline `<style>` blocks in templates; no `style="..."` on elements — use classes from the design system

When changing docs/routing/features, verify:
- Route names + blueprint names match all `url_for(...)`
- Nav links still resolve
- Protected routes enforce login
- POST forms include CSRF token

Also verify against `docs/SPECS.md`:
- Every delivered item maps to a `SPEC-*`.
- Acceptance criteria checkboxes are satisfied.
- Verification evidence is recorded before marking spec `Done`.
