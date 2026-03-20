---
description: 
alwaysApply: true
---

# AGENTS.md

Fast execution guide for this repo. Use for orientation, change playbooks, and verification.

## 1) Mission

- **App type**: Flask auth gateway + Streamlit dashboard wrapper
- **Primary DB**: PostgreSQL only
- **Auth/session**: Flask-Login + Flask-WTF CSRF
- **ORM**: Flask-SQLAlchemy (`User`, `DocumentationPage`, `ChangeRequest`, `Organization`, `UserNotepad`, `UserNotification`, `UserTodoItem`)
- **SQL access**: ORM for core entities; raw SQL for feature/reporting helpers
- **Python**: 3.10+
- **Documentation**: All non-trivial functions and complex logic MUST be documented with clear, professional comments.

### 1.1) Delivery Mode (Spec-Driven)

For non-trivial changes, work spec-first:

- **Spec file**: `docs/SPECS.md`
- **Rule**: plan → implement → verify → record evidence

Minimum agent behavior:
1. Map request to an existing spec or create a `SPEC-*` entry in `docs/SPECS.md`
2. Confirm files/routes/tables impacted before editing
3. Implement only what is in scope
4. Verify against acceptance criteria
5. Record verification evidence in the spec

### 1.2) Layout Consistency

All new Flask feature pages **must follow** [templates/change_management/create.html](templates/change_management/create.html):

- `body_class` includes `content-top`; content in `<div class="container page-content-full">`
- Structure: breadcrumb, card header (icon + title + subtitle), two-column grid (main + sticky sidebar), footer with actions
- Responsive: collapse at `@media (max-width: 960px)`
- **Content width**: Full-width only. Container `max-width: 100%`, `padding: var(--content-padding)`; nested containers have padding removed. See §8.5 "Feature page CSS pattern" and [static/css/change_management.css](static/css/change_management.css) lines 667–698.

### 1.3) Testing Mandatory (Strict)

- **New features**: Every new feature MUST include a new unit test file (e.g., `tests/unit/test_<feature>.py`).
- **Integration tests**: Add integration tests only if needed for complex multi-component flows.
- **Quality over quantity**: Prioritize important tests (critical paths, key business logic) over a high volume of low-value tests.
- **Zero tolerance**: Run `pytest tests/ -v` and ensure **zero failures** and **zero warnings**.
- **Adjustment**: If a test fails or triggers a warning, you MUST adjust either the feature code or the test itself (if the test logic is incorrect) until the output is completely clean.

### 1.4) Linting & Formatting Mandatory (Strict)

- **Standard**: Use `ruff` for both linting and formatting.
- **Rule**: Run `ruff check .` and `ruff format . --check` and ensure **zero errors**.
- **Zero tolerance**: No linting errors or formatting inconsistencies are allowed. You MUST fix all issues reported by `ruff` before finishing the task.

---

## 2) System Snapshot

### Runtime

- `run.py` starts **two processes**:
  - Flask (`flask_server.py`) on `FLASK_PORT` (default `5001`)
  - Streamlit (`streamlit_app.py`) on `STREAMLIT_PORT` (default `8501`)
- `--prod` mode: Streamlit behind `/streamlit/` (Nginx proxy)
- `/` is login-protected; `/iframe-app-streamlit` embeds Streamlit (dev: localhost:8501, prod: `/streamlit/`)

### Core stack

- Flask 3.x, Flask-Login, Flask-WTF (CSRF), Flask-SQLAlchemy, Flask-Limiter
- SQLAlchemy engine (`app_db/engine.py`) for raw SQL
- Streamlit multipage (`streamlit_app.py`)
- HTMX for server-driven partials (notifications panel)

---

## 3) Repo Map

| Area | Contents |
|------|----------|
| `flask_app/` | App factory (`__init__.py`), extensions (`login_manager`, `csrf`, `limiter`), blueprints in `routes/` |
| `flask_app/routes/` | `auth`, `admin`, `home`, `docs`, `health`, `iframe_app_streamlit`, `change_management`, `service_desk`, `notifications`, `organizations`, `shift_scheduler`; `permissions.py` |
| `app_db/` | `db`, models, `config`, `engine`, `user_roles`, `app_settings`, `docs`, `docs_attachments`, `change_management`, `service_desk`, `audit`, `home`, `personal_notes`, `notifications`, `organizations`, `shift_scheduler` |
| `lib/` | `rest_client.py`, `markdown_utils.py`, `version.py` — stateless, framework-agnostic |
| `templates/` | `base.html`, `home.html`, `login.html`, `signup.html`, `admin.html`, `change_password.html`, `docs_*.html`, `iframe_app_streamlit.html`, `components/modal.html`, `change_management/`, `service_desk/`, `notifications/`, `organizations/`, `shift_scheduler/`, `errors/` |
| `static/css/` | `base.css` imports: `variables`, `reset`, `inputs`, `navbar`, `notifications`, `home`, `footer`, `showcase`, `components`, `docs`, `utilities`, `crud`, `admin`, `dashboard`, `change_management`, `service_desk`, `errors` |
| `streamlit_pages/` | `home.py`, `ops_reporting.py`, `service_desk_analytics.py` — registered in `streamlit_app.py` (Reporting: IT Ops Reporting; Service Desk: Service Desk Analytics) |
| `scripts/` | `manage_admin.py`, `kill_ports.py`, `docs_attachments_housekeeping.py` |

**Lucide Icons**: Local in `static/js/vendor/`, loaded in `base.html`; use `<i data-lucide="icon-name" aria-hidden="true"></i>`. See [lucide.dev/icons](https://lucide.dev/icons).

**Alpine.js**: Local in `static/js/vendor/`; used for navbar (toggle, dropdowns), notifications panel (open/close state only; panel content is loaded with HTMX), and home page (todo, undo toast, on-call scroll). **Prefer Alpine for new interactive UI** so JavaScript stays maintainable: behavior lives next to markup (`x-data`, `@click`, `x-show`), and patterns are reusable. See §8 "Alpine.js" playbook below.

**HTMX**: Local in `static/js/vendor/`; used for notifications panel (list, badge, mark-all). See §8 "HTMX" playbook below.

---

## 4) Read-First Order

1. `flask_app/__init__.py`
2. `app_db/__init__.py`
3. `flask_app/routes/auth.py`
4. `flask_app/routes/admin.py`
5. `flask_app/routes/change_management.py` or `service_desk.py` (for feature work)
6. `templates/base.html`
7. `run.py`
8. `docs/FRAMEWORK_REFERENCE.md` (templates/CSS) + `static/css/RULE.md`

---

## 5) Route & Blueprint Inventory

### Active blueprints

`health`, `home`, `auth`, `admin`, `docs`, `iframe_app_streamlit`, `change_management`, `service_desk`, `notifications`, `organizations`, `shift_scheduler`

### Routes (high-level)

| Blueprint | Routes |
|-----------|--------|
| `health` | `GET /health` (unauthenticated; JSON; DB check) |
| `home` | `/` (login required) |
| `auth` | `/login`, `/signup`, `/logout`, `/change-password`, `/auth-check` |
| `admin` | `/admin`, `/admin/settings`, `/admin/add`, `/admin/edit/<id>`, `/admin/suspend/<id>`, `/admin/reactivate/<id>`, `/admin/delete/<id>` (POST) |
| `docs` | `/docs`, `/docs/<slug>`, `/docs/tag/<tag>`, `/docs/editor/<id>`, `/docs/upload-image`, `/docs/attachments/<filename>`, `/docs/admin/attachments-housekeeping`, `/docs/admin/delete/<id>` |
| `iframe_app_streamlit` | `/iframe-app-streamlit` (protected) |
| `change_management` | `/change-management`, `/change-management/fragments/list`, `/change-management/create`, `/<id>`, `/edit/<id>`, `/delete/<id>`, `/delete-attachment/<id>`, `/comment/<id>`, `/<id>/comment/<id>/delete`, `/approve1/<id>`, `/approve2/<id>`, `/reject1/<id>`, `/reject2/<id>`, `/mark-complete/<id>`, `/set-status/<id>`, `/attachments/<filename>`, `/admin/attachments-housekeeping` |
| `service_desk` | `/service-desk`, `/service-desk/fragments/list`, `/service-desk/create`, `/<ticket_id>`, `/edit/<id>`, `/delete/<id>`, `/assign/<id>`, `/comment/<id>`, `/<ticket_id>/comment/<id>/delete`, `/set-status/<id>`, `/attachments/<filename>` |
| `notifications` | `/notifications/` (index), `/notifications/count` (JSON), `/notifications/list` (JSON), `/notifications/fragments/panel-list` (HTML), `/notifications/fragments/badge` (HTML), `/notifications/<id>/read` (POST), `/notifications/read-all` (POST; returns HTML when HX-Request), `/notifications/<id>/go` (GET redirect) |
| `organizations` | `/organizations`, `/organizations/fragments/list`, `/organizations/create`, `/<org_id>`, `/edit/<org_id>`, `/delete/<org_id>` |
| `shift_scheduler` | `/shift-scheduler`, `/assign`, `/assignment/<id>/change`, `/auto-assign`, `/api/assignments`, `/fragments/stats`, `/fragments/analytics`, `/fragments/on-shift` |

---

## 6) Environment Contract

**Database**: `DATABASE_URL` **or** `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `DB_NAME`

**Required**: `SECRET_KEY` (required in prod; recommended in dev)

**Optional**: `FLASK_PORT` (5001), `STREAMLIT_PORT` (8501)

**Non-negotiables**: No SQLite. No hardcoded credentials.

---

## 7) Standard Commands

| Action | Command |
|--------|---------|
| Install | `pip install -r requirements.txt` |
| Run (dev) | `python3 run.py` |
| Run (prod) | `python3 run.py --prod` |
| Create admin | `python3 scripts/manage_admin.py create <username> <email> <password>` |
| List users | `python3 scripts/manage_admin.py list` |
| Free ports | `python3 scripts/kill_ports.py` |
| Docs housekeeping (dry-run) | `python3 scripts/docs_attachments_housekeeping.py --include-legacy` |
| Docs housekeeping (apply) | `python3 scripts/docs_attachments_housekeeping.py --apply --include-legacy` |
| Tests | `pip install -r requirements-dev.txt && pytest` — see [docs/TESTING.md](TESTING.md) |

### Database Migrations

```bash
# Apply all pending migrations
flask db upgrade

# Create a new migration with a message
flask db migrate -m "description"
```

### Tests (pytest shortcuts)

```bash
# Unit tests only
pytest tests/unit/

# Integration tests only
pytest tests/integration/

# Fast: stop on first failure
pytest tests/ -v
```

### Code Quality (Lint / Format / Type Check)

```bash
# Lint
ruff check .
ruff check . --fix

# Format
ruff format .

# Type check
mypy .

# Pre-commit hooks
make hooks
```

### Compile Check (Fast Sanity Before Commit)

```bash
python3 -m compileall -q app_db flask_app flask_server.py scripts
```

---

## 8) Change Playbooks

### Add a protected Flask route

1. Add endpoint in `flask_app/routes/<feature>.py`; add tests per [docs/TESTING.md](TESTING.md)
2. Use `@login_required`
3. Add template in `templates/<feature>/` or reuse
4. Use `url_for("<blueprint>.<endpoint>")` in redirects/templates
5. New blueprint: import and register in `flask_app/__init__.py`
6. **Layout**: `body_class` = `content-top`; wrap in `container page-content-full`. See §8.5.

### Add a CRUD feature

1. `flask_app/routes/<feature>.py` + `app_db/<feature>.py`
2. ORM for core entities; raw SQL for reporting
3. Templates in `templates/<feature>/`; nav link in `base.html`
4. **Layout**: §8.5

### Add a Streamlit page

1. Add `streamlit_pages/<name>.py` with `import streamlit as st`
2. In `streamlit_app.py`: `st.Page("streamlit_pages/<name>.py", title="...", icon="...")` and add to `st.navigation({...})`
3. Keep business logic in `app_db`/Flask

### Lucide Icons

- Loaded in `base.html` from `static/js/vendor/`. Usage: `<i data-lucide="icon-name" aria-hidden="true"></i>`
- Sizing: `.docs-back`, `.docs-inline-action` (docs.css); `.app-modal-danger-icon` (components.css)

### Alpine.js (interactive UI — prefer for new features)

Use Alpine.js for **new** toggles, dropdowns, panels, inline lists, and other small interactive bits so JavaScript stays readable and maintainable.

- **Where it’s used today**: Navbar (mobile menu, dropdowns), notifications panel (open/close state only; panel content is loaded with HTMX), home (todo list, undo toast, on-call scroll). Modals still use global `AppModal.open/close`; no change there.
- **Pattern**: Put `x-data` on a root element (or a function like `window.myComponent` returning state + methods). Use `data-*` attributes for server-generated URLs/CSRF; read them in `x-init` or from `$el.dataset`. Use `x-for` for lists, `x-show`/`x-transition` for visibility, `@click`/`@submit.prevent` for actions. Call `lucide.createIcons({ nodes: [el] })` in `$nextTick` after rendering dynamic content that includes icons.
- **Do not**: Add large inline `<script>` blocks for UI behavior; prefer Alpine + small optional init script. Do not hardcode routes in JS; pass them via `url_for(...)` in data attributes or a config script.
- **Reference**: [templates/base.html](templates/base.html) (nav, notifications), [templates/home.html](templates/home.html) (todo, undo toast, on-call).

### HTMX (server-driven partials)

Use HTMX for server-driven content updates: load a fragment and swap it in, or POST and replace content.

- **When to use**: Prefer HTMX for "fetch HTML and put it here" and "POST then replace content." Use Alpine for local UI state (dropdown open/close, toggles); use HTMX for server-driven content. Both can coexist on the same page.
- **Where it's used today**: Navbar notifications (panel list, badge, mark-all).
- **Pattern**: Fragment routes return HTML partials. Use `hx-get`/`hx-post`, `hx-swap`, `hx-trigger` (e.g. `load`, `every 30s` for polling). For CSRF on POST, use a form with hidden `csrf_token` input or `hx-headers` with `X-CSRFToken`. After swapping content that contains Lucide icons, call `lucide.createIcons({ nodes: [el] })` (e.g. in `htmx:afterSwap`).
- **Alpine + HTMX together**: When both are used on one widget, Alpine owns open/close state and triggers; HTMX loads or updates content. Use `htmx:afterSwap` to refresh dependent elements (e.g. badge) and run `lucide.createIcons` on the swapped node.
- **Reference**: [templates/base.html](templates/base.html) (notifications block), [flask_app/routes/notifications.py](flask_app/routes/notifications.py) (fragment endpoints), [templates/notifications/_panel_list.html](templates/notifications/_panel_list.html), [templates/notifications/_badge.html](templates/notifications/_badge.html).

### Performance & minimal JS

- **Script order**: Load HTMX before Alpine so `htmx.trigger()` from Alpine works; load Alpine with `defer` so the DOM is ready. Lucide after Alpine.
- **HTMX triggers**: Use `hx-trigger="load"` for one-off fetches; use `every Ns` only where needed (e.g. badge). Prefer loading list content when the user opens a panel over polling the list.
- **Alpine**: Use `x-cloak` (and `[x-cloak]{ display: none !important }` in CSS) for content that would flash before Alpine runs. Avoid broad `x-effect` on large trees.
- **One component per widget**: Prefer one Alpine `x-data` root per logical widget (e.g. one for the notifications dropdown, one for the todo list); avoid unnecessary nesting.
- **Forms**: For simple submit use normal form POST or HTMX; use Alpine + fetch only when you need optimistic UI or client-side state (e.g. todo add/toggle).
- **No new vanilla UI**: For new UI behavior (toggles, dropdowns, inline actions), use Alpine or HTMX. Do not add new `onclick`/`addEventListener`-based UI logic in templates.

---

## 8.5) Page Layout & UI/UX Standards

**Reference**: [templates/change_management/create.html](templates/change_management/create.html)

**Layout Harmony Rule**: Component sizes, spacing, and alignment must be visually balanced. Same hierarchy level → matching padding, font size, borders.

### Canonical HTML skeleton

```html
{% extends "base.html" %}
{% block title %}Feature Name{% endblock %}
{% block body_class %}content-top <feature>-page{% endblock %}

{% block content %}
<div class="container page-content-full">
    <div class="<feature>-wrapper">
        <nav class="<feature>-breadcrumb" aria-label="Breadcrumb">
            <a href="..." class="<feature>-back">
                <i data-lucide="arrow-left" aria-hidden="true"></i>
                Back to List
            </a>
        </nav>
        <div class="<feature>-card">
            <header class="<feature>-header">
                <div class="<feature>-header-icon" aria-hidden="true"><i data-lucide="icon-name"></i></div>
                <div>
                    <h1 class="<feature>-title">Page Title</h1>
                    <p class="<feature>-subtitle">Brief description.</p>
                </div>
            </header>
            <div class="<feature>-grid">
                <div class="<feature>-main">
                    <section class="<feature>-section">
                        <h2 class="<feature>-section-title"><i data-lucide="icon" aria-hidden="true"></i> Section</h2>
                        <!-- form-group / content -->
                    </section>
                </div>
                <aside class="<feature>-sidebar"><!-- metadata --></aside>
            </div>
            <footer class="<feature>-footer">
                <div class="<feature>-actions">
                    <button type="submit" class="btn btn-primary">Submit</button>
                    <a href="..." class="btn btn-secondary">Cancel</a>
                </div>
            </footer>
        </div>
    </div>
</div>
{% endblock %}
```

**Reference pages**: `change_management/create.html` (form), `change_management/view.html` (detail), `change_management/index.html` (list), `home.html` (dashboard)

### Feature page CSS pattern (required)

In `static/css/<feature>.css`, add for each page type (index, create, edit, view):

1. **Container**: `body.<feature>-<type>-page .container` → `max-width: 100%`, `width: 100%`, `padding-left/right: var(--content-padding)`
2. **Nested container**: `body.<feature>-<type>-page .container .container` → remove double padding (`padding/margin: 0`, `max-width: 100%`)
3. **Wrapper**: `.<feature>-<type>-page .<feature>-wrapper` → `max-width: 100%`; base wrapper has `padding: 0 var(--content-padding) 2rem`

Copy from [static/css/change_management.css](static/css/change_management.css) lines 667–698.

### Form / view anatomy

**Form (create/edit)**: Breadcrumb → card header (icon + title + subtitle) → two-column grid → form sections (uppercase title, icon, `border-bottom`) → form groups (`form-group` > `form-label` + `form-control`) → sticky sidebar → footer (`border-top`, actions)

**View**: Toolbar (back + Edit/Delete) → two-column grid → hero (title, badges, `<dl>`) → body sections (`<h2>` with left border) → action forms

### Spacing & grid

| Element | Value |
|---------|-------|
| Sections | `margin-bottom: 2rem` |
| Form groups | `margin-bottom: 1.25rem` |
| Card padding (desktop) | `1.75rem 2rem` to `2rem` |
| Card padding (mobile ≤960px) | `1.25rem 1.5rem` |
| Card style | `border-radius: var(--radius-xl)`, `box-shadow: var(--shadow-md)`, `border: 1px solid var(--border)` |
| Section title | `0.8125rem`, uppercase, `letter-spacing: 0.05em` |

**Grid**: `grid-template-columns: 1fr minmax(280px, 360px)`; sidebar `position: sticky; top: 1rem`; collapse to single column at `960px`.

**Buttons**: `min-height: 2.75rem`, `display: inline-flex`, `align-items: center`; mobile: stack vertically, `width: 100%`.

### Typography

| Role | Size | Weight |
|------|------|--------|
| Page title | `1.375rem` | `600` |
| Subtitle | `0.9375rem` | normal |
| Section title | `0.8125rem` | `600` |
| Form label | `0.875rem` | `500` |
| Body | `0.9375rem` | normal |
| Badge | `0.75rem` | `500` |

### Layout harmony checklist

1. Component size harmony — sibling elements match
2. Alignment consistency — labels/inputs align
3. Proportional spacing — section gap > item gap
4. Visual weight balance — main column heavier than sidebar
5. Consistent card styling
6. Responsive collapse at 960px
7. Design tokens only (`variables.css`); no hardcoded colors
8. Icon consistency within groups

---

## 9) ORM vs Raw SQL

**ORM** (`app_db/models.py`): Core entities, standard CRUD, reusable semantics.

**Raw SQL** (`app_db/<feature>.py` + `engine.py`): Reporting, complex queries (joins/aggregations), feature-scoped tables.

**Always**: DB URI from `app_db/config.py`; keep heavy DB logic out of routes/templates.

---

## 10) Security & Template Rules

**Forms**: Every POST form must include `{{ csrf_token() }}`:
```html
<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
```

**Auth**: Flask-Login session; `@login_required` for protected pages; `role_required("admin", ...)` for admin-only. Inactive users (`is_active=False`) cannot log in; sessions invalidated on next request.

---

## 11) Compatibility & Refactor Guardrails

**Imports**: Use `app_db` for models and DB helpers. Legacy `models.py` / `flask_app/models.py` — if present, migrate to `app_db`.

**Refactors**: Update all `url_for(...)` when renaming blueprints/endpoints. Keep `README.md`, `AGENTS.md`, `docs/DEPLOYMENT.md`, `docs/FRAMEWORK_REFERENCE.md` aligned.

**Minimal framework**: See `docs/CLEAN_FRAMEWORK.md` to strip demo features.

---

## 12) Known Gotchas

- Streamlit proxy: `/streamlit/` in prod
- Missing CSRF token breaks form submissions
- `db.create_all()` runs in app factory; don't rely on it for raw SQL tables
- Docs uploads: `uploads/attachments/docs`; `/docs/attachments/<filename>` falls back to legacy `uploads/attachments/changemanagement`
- Rate limiting: 429 triggers redirect; default `200 per minute` (Flask-Limiter)
- Roles: `viewer`, `operator`, `editor`, `change_approver_1`, `change_approver_2`, `admin`, `auditor`, `requestor` — see [docs/ROLES_AND_PERMISSIONS.md](ROLES_AND_PERMISSIONS.md)
- Sign up: Disabled via Admin Panel → Site settings; `/signup` redirects to login when off
- Notifications panel list loads on first open via HTMX; badge polls every 30s. CSRF required for mark-all (HTMX sends via form or header).
- **HTMX fragments and `hx-push-url`**: Endpoints returning HTML partials (like `/fragments/list`) must check for the `HX-Request` header. If absent (e.g., a direct browser reload on a pushed URL), redirect back to the main page while preserving all query parameters. This ensures the user never accidentally views an unstyled HTML chunk without `base.html`.
- **Alpine.js `x-data` JSON Escaping**: When passing Jinja strings into a double-quoted `x-data="{...}"` attribute using `|tojson`, you **must** append `|forceescape` (e.g., `{{ variable|tojson|forceescape }}`). Otherwise, values containing double quotes (or empty strings rendered as `""`) will prematurely close the HTML attribute, causing Alpine to fail with invalid syntax errors.

---

## 13) Done Checklist

**Compile check**:
```bash
python3 -m compileall -q app_db flask_app flask_server.py scripts
```

**Code Quality**:
- ✅ `ruff check .` passes with zero issues
- ✅ `ruff format . --check` passes (code is formatted correctly)

**Tests**: `pytest tests/ -v`
- ✅ New unit test file created for the feature (e.g., `tests/unit/test_<feature>.py`)
- ✅ Integration tests added if needed
- ✅ Coverage focused on critical logic and important edge cases
- ✅ **Zero failures** and **Zero warnings** in `pytest` output

Test hygiene: keep `pytest` output warning-free. If you see SQLAlchemy `LegacyAPIWarning` about `Query.get()`, fix production code to use `db.session.get(Model, pk)` / `Session.get(...)` (do not suppress warnings in tests).

**Templates/CSS**: Follow `docs/FRAMEWORK_REFERENCE.md`, `static/css/RULE.md`, §8.5. Use design tokens; no inline styles; touch targets ≥44px; `aria-hidden` on decorative icons.

**Visual checklist** (template/CSS changes):
- ✅ `body_class` includes `content-top <feature>-page`
- ✅ Content in `container page-content-full`
- ✅ Design-system classes (`btn`, `form-control`, `card`, etc.)
- ✅ Form groups: `form-group` > `form-label` + `form-control`
- ✅ Buttons: `min-height: 2.75rem`
- ✅ Cards: `border-radius`, `box-shadow`, `border`
- ✅ Two-column collapse at 960px; sidebar sticky on desktop
- ✅ Consistent spacing; no inline `style`

**Routing/features**: Verify `url_for` matches; nav links resolve; protected routes enforce login; POST forms have CSRF.

**Interactive JS**: Prefer Alpine.js for local UI state (toggles, dropdowns, panels); prefer HTMX for server-driven content (load fragment, POST and swap). Keep behavior next to markup; pass URLs/CSRF via data attributes or forms; avoid large inline script blocks; use `x-cloak` (and `[x-cloak]` in CSS) where content would flash before Alpine runs. See §8 "Alpine.js", "HTMX", and "Performance & minimal JS" playbooks.

**Specs**: Map deliverables to `SPEC-*`; satisfy acceptance criteria; record evidence.
