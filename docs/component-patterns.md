# Component Patterns

Reusable UI patterns currently implemented in TrueOps.

## 1) Application shell pattern
Reference: `templates/base.html`
- Global navbar + authenticated navigation links
- Notification bell with HTMX fragments
- Shared flash/toast rendering
- Footer and global JS vendor initialization

## 2) Breadcrumb + page header pattern
References:
- `templates/change_management/create.html`
- `templates/service_desk/create.html`
- `templates/account.html`

Pattern characteristics:
- breadcrumb nav (`aria-label="Breadcrumb"`)
- clear H1 and subtitle
- top-right action controls where applicable

## 3) Main + sidebar form grid pattern
References:
- `templates/change_management/create.html`
- `templates/service_desk/create.html`
- edit equivalents for both modules

Use when:
- form has primary narrative inputs + operational metadata/settings

## 4) Fragment list pattern (HTMX)
References:
- `templates/change_management/_list_fragment.html`
- `templates/service_desk/_list_fragment.html`
- `templates/organizations/_list_fragment.html`
- routes with `/fragments/list`

Pattern characteristics:
- full page route renders container + filter controls
- fragment endpoint returns list/table partial
- filters/search drive `hx-get` updates

## 5) Notification panel pattern
References:
- `templates/notifications/_badge.html`
- `templates/notifications/_panel_list.html`
- `flask_app/routes/notifications.py`

Pattern characteristics:
- badge refresh polling
- panel lazy-load on open
- mark-all-read action posts via HTMX

## 6) Modal macro pattern
Reference: `templates/components/modal.html`
- shared modal markup and accessibility structure
- reused by feature templates for destructive confirmations and detail dialogs

## 7) Combobox macro pattern
Reference: `templates/components/combobox.html`
- Alpine-managed open/search/select behavior
- used for organization selection in forms

## 8) Scheduler fragment composition pattern
References:
- `templates/shift_scheduler/_fragment_*.html`
- `flask_app/routes/shift_scheduler.py`

Pattern characteristics:
- page composed from multiple independently refreshable fragments
- assign/change/result/stat widgets returned as partial templates

## 9) Component reuse rules
- Reuse existing macros and class systems before creating new component shapes.
- Keep feature-specific class prefixes consistent with current modules.
- If introducing a new pattern, first verify no equivalent exists in current templates.
