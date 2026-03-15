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

## 1.2) Layout Consistency
Every new Flask feature page (forms, detail views, dashboards, CRUD screens) **must follow the layout and responsive rhythm of** [templates/change_management/create.html](templates/change_management/create.html).

- Page width: `body_class` must include `content-top`, and the main content must sit inside `<div class="container page-content-full">`.
- Structure: breadcrumb/back link, card header (icon + title + subtitle), two-column grid (main column + sticky sidebar), and a footer with action buttons.
- Responsiveness: collapse the grid to a single column and stack the action buttons at `@media (max-width: 960px)`.

Refer to §8.5 for the canonical HTML skeleton, spacing tokens, and visual quality checklist that enforce these dimensions.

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
  - `routes/auth.py`, `admin.py`, `home.py`, `docs.py`, `example_crud.py`, `example_api_form.py`, `iframe_app_streamlit.py`, `markdown_viewer.py`: blueprints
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
- `templates/`: Jinja pages (extend `base.html`; no inline styles). Includes `base.html`, `home.html`, `login.html`, `signup.html`, `admin.html`, `docs_index.html`, `docs_view.html`, `docs_editor.html`, `example_crud.html`, `example_form.html`, `example_api_form.html`, `iframe_app_streamlit.html`, `markdown_viewer.html`, `change_password.html`, `components/modal.html`. **Lucide Icons** loaded via CDN in `base.html`; use `<i data-lucide="icon-name"></i>` (see [lucide.dev/icons](https://lucide.dev/icons)).
- `static/css/`: Modular stylesheets. `base.css` is the entry point that imports `variables.css`, `reset.css`, `inputs.css`, `navbar.css`, `home.css`, `footer.css`, `showcase.css`, `components.css`, `docs.css`, `utilities.css`, `crud.css`, `admin.css`, `dashboard.css`. `markdown_viewer.css` is loaded per-page for the markdown viewer. See `docs/FRAMEWORK_REFERENCE.md` Part II — Design System and `static/css/RULE.md` for CSS contribution guidelines.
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
- `change_management`
- `service_desk`
- `markdown_viewer`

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
  - `/admin/suspend/<user_id>` (POST; set is_active=False)
  - `/admin/reactivate/<user_id>` (POST; set is_active=True)
  - `/admin/delete/<user_id>` (POST; alias for suspend)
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
- `change_management`
  - `/change-management` (protected; list change requests)
  - `/change-management/create` (GET/POST)
  - `/change-management/<id>` (view detail)
  - `/change-management/edit/<id>` (GET/POST)
  - `/change-management/delete/<id>` (POST)
  - `/change-management/approve1/<id>` (POST)
  - `/change-management/approve2/<id>` (POST)
  - `/change-management/reject1/<id>` (POST; change_approver_1/admin when status is draft; requires rejection_reason)
  - `/change-management/reject2/<id>` (POST; change_approver_2/admin when status is approved_first_approval; requires rejection_reason; reverts to draft)
  - `/change-management/mark-complete/<id>` (POST; creator, admin, change_approver_1, change_approver_2 when status is approved_second_approval)
  - `/change-management/set-status/<id>` (POST; admin only)
  - `/change-management/attachments/<filename>` (serve PDF)
  - `/change-management/admin/attachments-housekeeping` (GET/POST; admin only)
- `service_desk`
  - `/service-desk`
  - `/service-desk/create`
  - `/service-desk/<int:ticket_id>`
  - `/service-desk/edit/<int:ticket_id>`
  - `/service-desk/delete/<int:ticket_id>`
  - `/service-desk/assign/<int:ticket_id>`
  - `/service-desk/comment/<int:ticket_id>`
  - `/service-desk/set-status/<int:ticket_id>`
  - `/service-desk/attachments/<path:filename>`
- `markdown_viewer`
  - `/markdown/<path:filepath>` (protected; renders .md files from repo)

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
6. **Layout**: For full-width feature pages (forms, content), use `class="container page-content-full"` with `{% block body_class %}content-top{% endblock %}`. Page width must match `templates/home.html` for comfortable viewing on PC and phone — see "Page width (match home)" below.

### Add a CRUD feature
1. Create `flask_app/routes/<feature>.py` with a dedicated blueprint.
2. Put DB logic in `app_db/<feature>.py`.
3. ORM for core entities; raw SQL for reporting/complex queries.
4. Add template(s) in `templates/` (e.g. `templates/<feature>.html` or `templates/<feature>/` for multi-file features).
5. Add nav link in `templates/base.html` if user-facing.
6. **Page width (match home)**: Use the same layout as `templates/home.html` — `{% block body_class %}content-top{% endblock %}` and wrap content in `class="container page-content-full"` so width is comfortable on PC and phone. See "Full-width feature page layout" below.

### Add a Streamlit page
1. Add module under `streamlit_pages/` (e.g. `streamlit_pages/my_page.py`). Include `import streamlit as st`.
2. In `streamlit_app.py`: add `my_page = st.Page("streamlit_pages/my_page.py", title="My Page", icon="...")` and add `my_page` to one of the lists in `st.navigation({...})`.
3. Keep business logic in `app_db`/Flask helpers, not in the Streamlit view.

### Full-width feature page layout (match home.html)
**Every new Flask feature page** must use the same page width as `templates/home.html` for comfortable viewing on PC and phone. **See §8.5 for complete layout standards, HTML skeleton, and visual quality checklist.**
1. Add `{% block body_class %}content-top{% endblock %}` to the template.
2. Wrap content in `<div class="container page-content-full">` (or use the same pattern as home: a wrapper with `max-width: min(var(--content-max), 96vw)` and responsive padding).
3. Use design system classes inside (e.g. `card`, `form-compact`, `crud-panel`). See `templates/example_api_form.html` for reference.
4. **Content-type-specific width** (choose the right token):
   - `--content-max` (1280px): dashboards, CRUD lists, home, multi-column layouts.
   - `--content-reading-max` (960px): long-form prose, docs viewer, articles (optimal line length ~45–75 chars).
   - `--content-narrow-max` (720px): narrow forms, single-column wizards.
5. Avoid narrow wrappers (e.g. 640px) that feel cramped on PC.

### Use Lucide Icons
- **Loaded in**: `templates/base.html` (CDN, v0.460.0); `lucide.createIcons()` runs on `DOMContentLoaded`.
- **Usage**: `<i data-lucide="icon-name" aria-hidden="true"></i>` where `icon-name` is the Lucide identifier (e.g. `arrow-left`, `pencil`, `trash-2`).
- **Browse**: [lucide.dev/icons](https://lucide.dev/icons)
- **Sizing**: For inline icons, use parent classes `.docs-back` or `.docs-inline-action` (styled in `docs.css`). For modals, use `.app-modal-danger-icon` (in `components.css`). See `docs/FRAMEWORK_REFERENCE.md` §10.7.

---

## 8.5) Page Layout & UI/UX Standards

**Goal**: Every generated page must look professional — well-aligned, visually harmonious, and polished. No messy layouts, no misaligned components, no inconsistent sizing. The canonical reference implementation is [templates/change_management/create.html](templates/change_management/create.html); every new feature page must match its page width, component layout, and responsiveness (breadcrumb + card header, two-column grid, responsive collapse at 960px).

> **IMPORTANT — Layout Harmony Rule**: Always check that component sizes, spacing, and positioning are visually balanced across the entire page. Elements at the same hierarchy level must have matching padding, font sizes, border styles, and alignment. If something looks "off" or cramped, fix it before shipping. The page must look like a professionally designed product, not a rough prototype.

### Canonical HTML skeleton (copy-paste for every new feature page)

```html
{% extends "base.html" %}
{% block title %}Feature Name{% endblock %}
{% block body_class %}content-top <feature>-page{% endblock %}

{% block content %}
<div class="container page-content-full">
    <div class="<feature>-wrapper">
        <!-- Breadcrumb / back link -->
        <nav class="<feature>-breadcrumb" aria-label="Breadcrumb">
            <a href="..." class="<feature>-back">
                <i data-lucide="arrow-left" aria-hidden="true"></i>
                Back to List
            </a>
        </nav>

        <!-- Card container -->
        <div class="<feature>-card">
            <header class="<feature>-header">
                <div class="<feature>-header-icon" aria-hidden="true">
                    <i data-lucide="icon-name"></i>
                </div>
                <div>
                    <h1 class="<feature>-title">Page Title</h1>
                    <p class="<feature>-subtitle">Brief description.</p>
                </div>
            </header>

            <!-- Body: two-column grid -->
            <div class="<feature>-grid">
                <div class="<feature>-main">
                    <section class="<feature>-section">
                        <h2 class="<feature>-section-title">
                            <i data-lucide="icon" aria-hidden="true"></i>
                            Section Name
                        </h2>
                        <!-- form-group / content here -->
                    </section>
                </div>
                <aside class="<feature>-sidebar">
                    <!-- Sidebar card with metadata -->
                </aside>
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

**Reference pages** (study before building):
- **Form pages**: `templates/change_management/create.html` (gold standard for create/edit)
- **Detail pages**: `templates/change_management/view.html` (gold standard for view/detail)
- **Dashboard pages**: `templates/home.html` (gold standard for multi-section layout)

### Form page anatomy (create / edit)

Mandatory structure in this order:
1. **Breadcrumb nav** — back link + separator + current page label
2. **Card with header** — icon (48×48, dark bg) + title (h1) + subtitle
3. **Two-column grid** — main form sections left, metadata sidebar right
4. **Form sections** — each with uppercase section title, icon, `border-bottom` divider
5. **Form groups** — `form-group` > `form-label` + `form-control` (+ optional `form-hint`)
6. **Sidebar card** — sticky, with its own section title and form groups
7. **Footer** — `border-top` divider, action buttons (primary + secondary)

### View / detail page anatomy

Mandatory structure:
1. **Toolbar** — back link left, action buttons (Edit, Delete) right
2. **Two-column grid** — main content card left, sidebar (PDF/attachment) right
3. **Hero area** — title + status/severity badges + metadata grid (`<dl>`)
4. **Body sections** — each `<h2>` with left border accent (`border-left: 3px`)
5. **Action buttons** — approve/reject forms at bottom, inside card

### Spacing & alignment rhythm

Consistent spacing prevents messy layouts:

| Element | Spacing | Token/value |
|---|---|---|
| Sections (siblings) | `margin-bottom` | `2rem` |
| Form groups within section | `margin-bottom` | `1.25rem` |
| Last child in group | `margin-bottom` | `0` (use `:last-child`) |
| Card padding (desktop) | `padding` | `1.75rem 2rem` to `2rem` |
| Card padding (mobile ≤960px) | `padding` | `1.25rem 1.5rem` |
| Card appearance | | `border-radius: var(--radius-xl)`, `box-shadow: var(--shadow-md)`, `border: 1px solid var(--border)` |
| Section title style | | `0.8125rem`, uppercase, `letter-spacing: 0.05em`, `border-bottom: 1px solid var(--border)`, icon optional |

### Two-column grid pattern

```css
/* Form pages (create/edit) */
.<feature>-grid {
    display: grid;
    grid-template-columns: 1fr minmax(280px, 360px);
    gap: 2rem;
    align-items: start;
}

/* View/detail pages */
.<feature>-layout {
    display: grid;
    grid-template-columns: 1fr minmax(280px, 380px);
    gap: 1.5rem;
    align-items: start;
}

/* Sidebar — sticky on desktop */
.<feature>-sidebar {
    position: sticky;
    top: 1rem;
}

/* Mobile — collapse to single column */
@media (max-width: 960px) {
    .<feature>-grid,
    .<feature>-layout {
        grid-template-columns: 1fr;
    }
    .<feature>-sidebar {
        position: static;
    }
}
```

### Button alignment & sizing

- All action buttons: `margin-top: 0`, `min-height: 2.75rem`, `display: inline-flex`, `align-items: center`, `justify-content: center`, `gap: 0.5rem`
- Button groups: `display: flex; gap: 0.75rem; flex-wrap: wrap; align-items: center`
- Footer actions: separated by `border-top: 1px solid var(--border)` with `padding-top: 1.5rem`
- **Mobile (≤960px)**: stack buttons vertically with `flex-direction: column` and `width: 100%`
- Minimum touch target: `min-height: 2.75rem` (44px)

### Typography hierarchy

| Role | Size | Weight | Style |
|---|---|---|---|
| Page title (in card header) | `1.375rem` | `600` | `letter-spacing: -0.025em` |
| Subtitle | `0.9375rem` | normal | `color: var(--muted-foreground)` |
| Section title | `0.8125rem` | `600` | uppercase, `letter-spacing: 0.05em`, muted color |
| Form label | `0.875rem` | `500` | `color: var(--foreground)` |
| Body text | `0.9375rem` | normal | `line-height: 1.65` |
| Hint / meta text | `0.8125rem` | normal | `color: var(--muted-foreground)` |
| Badge / tag | `0.75rem` | `500` | `text-transform: capitalize` |

### Layout harmony & professional appearance

**These rules are non-negotiable** — every page must pass this visual check:

1. **Component size harmony**: Elements at the same level must have matching dimensions. If one card has `padding: 1.5rem`, all sibling cards must too. If one button is `min-height: 2.75rem`, all buttons in the same group must be.
2. **Alignment consistency**: All labels left-align. All inputs left-align to the same edge. All section titles use the same font size, weight, and spacing. No element should be visually "out of line" with its siblings.
3. **Proportional spacing**: The gap between sections should always be larger than the gap between items within a section. Never use equal gaps at both levels — it makes the page feel flat.
4. **Visual weight balance**: A two-column layout should not have one side visually heavier than the other. The main column should contain the bulk of content; the sidebar should be lighter (metadata, settings).
5. **Consistent card styling**: All cards on the same page must use the same `border-radius`, `box-shadow`, `border`, and `background`. Mix-and-match card styles make the page look messy.
6. **Whitespace rhythm**: Pad generously inside cards (`1.75rem–2rem`) and between sections (`2rem`). Cramped pages look unprofessional. When in doubt, add more whitespace.
7. **Responsive collapse**: At `960px`, multi-column layouts must collapse to single-column. Sidebar goes below main content. Buttons stack vertically. Test both widths.
8. **No orphan elements**: Every visible element should be inside a card or a clearly defined section. Floating elements outside containers look broken.
9. **Color consistency**: Use only design tokens from `variables.css`. Never hardcode hex values. Status colors (`--status-success`, `--status-warning`, `--destructive`) must be used consistently for the same semantic meaning.
10. **Icon consistency**: If one section title has an icon, all section titles should. Icons must be the same size within a group (`1rem` for section titles, `24px` for card header icons).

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
- **Inactive Users**: Users with `is_active=False` (Suspended) are blocked from logging in and their active sessions are invalidated on next request.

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
- User roles are `viewer`, `operator`, `editor`, `change_approver_1`, `change_approver_2`, `admin`, `auditor`, `requestor`; see [docs/ROLES_AND_PERMISSIONS.md](ROLES_AND_PERMISSIONS.md) for the permission matrix and naming convention.
- Sign up can be disabled by admin via **Admin Panel → Site settings** (“Allow new sign ups” toggle); when disabled, `/signup` redirects to login and the Sign Up nav link is hidden.

---

## 13) Done Checklist (before handing off)

Run:
```bash
python3 -m compileall -q app_db flask_app flask_server.py scripts models.py
```

Recommended if available:
- `pytest`

When changing templates/CSS, follow `docs/FRAMEWORK_REFERENCE.md` (Design System & Base CSS), `static/css/RULE.md`, and **§8.5 Page Layout & UI/UX Standards**:
- **Page width (match home.html)**: Every new Flask feature page must use the same width pattern as `templates/home.html` — comfortable on PC (wide) and phone (responsive). Use `max-width: min(var(--content-max), 96vw)` and responsive padding (`clamp(1rem, 3vw, 1.5rem)` or `--content-padding`). See `.home-page` in `home.css` for reference.
- **Content width tokens** (in `variables.css`): Choose by content type — `--content-max` (1280px) for dashboards/CRUD; `--content-reading-max` (960px) for long-form prose; `--content-narrow-max` (720px) for narrow forms. Use `--content-padding` for horizontal padding. Keeps page width consistent across PC (wide) and responsive on phone/tablet.
- **Full-width feature pages**: Use `class="container page-content-full"` on the main content wrapper and `{% block body_class %}content-top{% endblock %}` for full-width, responsive layout. Ensure `.page-content-full` (in `crud.css`) matches the home page width behavior. Avoid narrow wrappers (e.g. 640px) that feel cramped on PC.
- **Touch targets (mobile)**: Buttons and tappable links should have minimum 44×44px hit area on mobile. Use `min-height`/`min-width` or padding to achieve this; `--input-height: 2.5rem` (40px) is close — prefer 2.75rem+ for primary actions on touch-first pages.
- **Safe area insets**: For notched devices (iPhone X+), add `padding-left: env(safe-area-inset-left)` and `padding-right: env(safe-area-inset-right)` to full-bleed containers when content touches viewport edges. Use `padding-inline: env(safe-area-inset-left) env(safe-area-inset-right)` where supported.
- **Accessibility**: Use design tokens `--focus-ring` and `--ring-offset` for focus states; ensure interactive elements have visible focus outlines. Use `aria-hidden="true"` on decorative icons; pair icons with text or `aria-label` where needed. See Lucide usage in §8.
- **Design tokens**: Use tokens from `variables.css`; avoid hardcoded colors, shadows, radii; use `var(--transition)` for transitions. Tokens include `--accent-hover`, `--destructive-hover`, `--primary-darker`, `--radius-pill`, `--radius-xl`, `--shadow-sm/md/lg`.
- **Class consistency**: Prefer shared classes (`btn`, `btn-primary`, `form-control`, `crud-panel`) over feature-specific variants; use `docs-btn` only in docs section. Reuse `action-btn` for table row actions (admin, CRUD).
- **Utilities and reuse**: Prefer shared utilities (e.g. `.scrollbar-thin`); reuse existing classes (`btn`, `form-control`, `crud-panel-title`, etc.); extract repeated patterns into base classes when structure appears 3+ times
- **File organization**: Add styles to the appropriate module in `static/css/`; create new modules only when feature-scoped; add new imports in `base.css` if needed; keep one media query block per breakpoint at end of each file
- **Module rules**: `variables.css` — tokens only; `utilities.css` — reusable utilities only; feature files (`home.css`, `docs.css`, etc.) — use `home-*`, `docs-*` prefixes
- **No inline styles**: No inline `<style>` blocks in templates; no `style="..."` on elements — use classes from the design system

**Visual quality checklist** (every template/CSS change must pass all):
- ✅ Page extends `base.html` and uses `{% block body_class %}content-top <feature>-page{% endblock %}`
- ✅ Content wrapped in `<div class="container page-content-full">`
- ✅ No raw elements without design-system classes (`btn`, `form-control`, `card`, etc.)
- ✅ All form groups use `form-group` > `form-label` + `form-control` pattern
- ✅ Buttons use `btn btn-primary/secondary/danger` with consistent `min-height: 2.75rem`
- ✅ Cards use `border-radius: var(--radius-xl)` + `box-shadow` + `border`
- ✅ Two-column layouts collapse to single-column at `@media (max-width: 960px)`
- ✅ Sidebar uses `position: sticky; top: 1rem` on desktop
- ✅ Spacing between sections is consistent (`2rem` gap between siblings)
- ✅ No inline `style="..."` attributes — all styling via CSS classes
- ✅ Icons use Lucide with `aria-hidden="true"` and consistent sizing within groups
- ✅ Mobile: buttons stack vertically, minimum touch target 44px
- ✅ Component sizes are harmonious — sibling elements match in padding, height, border-radius
- ✅ Alignment is pixel-consistent — labels, inputs, and cards align to the same grid edges
- ✅ Page looks polished and professional, not a rough prototype — generous whitespace, balanced visual weight

When changing docs/routing/features, verify:
- Route names + blueprint names match all `url_for(...)`
- Nav links still resolve
- Protected routes enforce login
- POST forms include CSRF token

Also verify against `docs/SPECS.md`:
- Every delivered item maps to a `SPEC-*`.
- Acceptance criteria checkboxes are satisfied.
- Verification evidence is recorded before marking spec `Done`.
