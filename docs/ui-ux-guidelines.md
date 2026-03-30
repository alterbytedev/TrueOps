# UI/UX Guidelines (Repository-Derived)

This guide codifies UI and UX conventions currently used in TrueOps.

## 1) UI architecture
- Rendering model: server-first Jinja templates
- Interaction model:
  - Alpine.js for local component state
  - HTMX for server fragment updates
- Shared shell: `templates/base.html`

## 2) Layout standards

### A) CRUD page standard
Reference: `templates/change_management/create.html`, `templates/service_desk/create.html`
- `body_class` includes `content-top` and feature page class
- wrapper: `<div class="container page-content-full">`
- structure: breadcrumb → header card/actions → form grid (main + sidebar)

### B) Settings page standard
Reference: `templates/account.html`
- breadcrumb + page header
- aside navigation + main content sections

## 3) Design system tokens and styling
- Use tokens in `static/css/variables.css` for:
  - colors (`--primary`, `--secondary`, `--destructive`, status tokens)
  - spacing/radius (`--radius`, `--radius-lg`, `--content-padding`)
  - focus/transition/shadow (`--focus-ring`, `--transition`, `--shadow-*`)
- Follow `static/css/RULE.md`:
  - no inline style blocks
  - prefer shared class utilities/components
  - feature styles stay in feature CSS modules

## 4) Component and class reuse
- Buttons: `btn` + variant classes
- Forms: `form-group`, `form-label`, `form-control`
- Panels/cards: `crud-panel`, `card`, feature card classes
- Reusable macros:
  - `templates/components/modal.html`
  - `templates/components/combobox.html`

## 5) Form UX conventions
- Every state-changing form includes CSRF token hidden input.
- Use explicit labels and keep existing hint style (`form-hint`) where present.
- Preserve server-side validation flow:
  - invalid input → flash/toast feedback + re-render
  - valid submission → redirect + success feedback
- Keep field naming and section grouping consistent between create/edit pages.

## 6) UI state handling conventions

### Loading states
- HTMX fragment updates use indicators and targeted swaps (examples in notifications, list fragments, scheduler fragments).

### Empty states
- Use explicit empty-state sections/rows rather than blank containers.
- Examples: home notepad empty partial, docs empty message patterns.

### Error states
- Use existing flash/toast infrastructure from `base.html`.
- Keep user-readable, action-oriented messages.

### Success states
- Keep success loop predictable: submit → write/transition → redirect/refresh → success feedback.

## 7) Accessibility expectations observed in repo
- Keep semantic containers (`nav`, `main`, `section`, `aside`, headings hierarchy).
- Keep ARIA labels/roles used on navigational and interactive sections.
- Decorative icons should include `aria-hidden="true"`.
- Keep focus-visible behavior intact (CSS focus ring tokens).
- Maintain keyboard-operable Alpine components and modal dismissal patterns.

## 8) Consistency checklist for UI edits
- [ ] Follows one of existing page layout standards
- [ ] Reuses existing button/form/panel classes
- [ ] Uses tokens instead of ad-hoc values
- [ ] Preserves loading/empty/error/success behavior
- [ ] Preserves ARIA/semantic/kbd interaction parity
