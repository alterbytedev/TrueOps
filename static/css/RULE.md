# CSS Contribution Guidelines

Follow these rules when adding or changing styles. See `docs/FRAMEWORK_REFERENCE.md` Part II (Design System) and `AGENTS.md` §13.

## Design Tokens

- Use design tokens from `variables.css`; avoid hardcoded colors, shadows, or radii.
- Add new tokens for repeated values (e.g. `--shadow-*`, `--status-*`, `--brand-*`, `--destructive-hover`, `--radius-pill`).
- Use `var(--transition)` for transitions instead of `0.15s ease` or similar literals.
- Available tokens: `--accent-hover`, `--destructive-hover`, `--primary-darker`, `--radius`, `--radius-lg`, `--radius-xl`, `--radius-pill`, `--shadow-sm`, `--shadow-md`, `--shadow-lg`.

## Class Consistency

- **Buttons**: Use `btn` + variant (`btn-primary`, `btn-secondary`, `btn-ghost`, `btn-danger`) for forms and modals. Use `docs-btn` + variant only in docs section. Use `action-btn` for table row actions (Edit, Delete).
- **Panels/cards**: Use `crud-panel` for CRUD tables and forms; `card` for auth and simple forms; `docs-card` / `docs-index-card` in docs section.
- **Forms**: Use `form-group`, `form-label`, `form-control`, `form-compact` consistently. Avoid one-off form styles.

## Utilities and Reuse

- Prefer shared utilities over feature-specific duplicates (e.g. `.scrollbar-thin` for scrollable areas).
- Reuse existing classes (`btn`, `form-control`, `crud-panel-title`, etc.) before creating new ones.
- Extract repeated patterns into base classes (e.g. `.home-panel`) when the same structure appears 3+ times.

## File Organization

- Add new styles to the appropriate module in `static/css/`; create a new module only when feature-scoped.
- `base.css` imports all modules in cascade order; add new imports there if needed.
- Keep one media query block per breakpoint at the end of each file.

## Module-Specific Rules

- **variables.css**: Design tokens only; no component styles.
- **inputs.css**: Default styling for `input`, `textarea`, `select`; uniform across all pages.
- **utilities.css**: Reusable utilities (flex, spacing, scrollbar, etc.); no feature-specific selectors.
- **home.css**, **docs.css**, etc.**: Feature-scoped styles; use `home-*`, `docs-*` prefixes.
- **account.css**: Layout and components for the Unified Profile and Security settings.

## Premium Interaction & Behaviors

- **Transitions**: Use `var(--transition)` on all interactive elements (links, buttons, pills).
- **Alpine.js Hygiene**: Elements using `x-show` or `x-if` must use the `[x-cloak]` attribute (from `utilities.css`) to prevent flashes of unstyled content (FOUC) during page load.
- **Hover States**: Ensure hover effects use `var(--accent-hover)`, `var(--secondary)`, or `var(--destructive-hover)` for consistent "premium" tactile feedback.

## Screen Reader & Accessibility (A11y)

- **Semantic Icons**: Use `aria-hidden="true"` on all `<i>` icons from Lucide.
- **Labels**: For inputs without visible labels, use the `.visually-hidden` utility for screen readers.
- **Focus Rings**: Never remove `:focus` outlines; use `var(--focus-ring)` and `var(--focus-ring-width)` if custom focus styles are required.

## Dark Mode Strategy

- **Design First**: Always design for a light-and-dark compatible palette using tokens (e.g. `var(--foreground)`, `var(--muted)`).
- **Implementation**: Avoid hardcoded hex codes. If a specific dark mode variant is needed, use `@media (prefers-color-scheme: dark)` inside the relevant module.

## No Inline Styles

- Do not add inline `<style>` blocks in templates.
- Do not use `style="..."` on elements; use classes from the design system.

## See also

- Full design token list: [docs/FRAMEWORK_REFERENCE.md](../docs/FRAMEWORK_REFERENCE.md) §29.

## Layout for new feature pages

- **Standard Layouts**: Valid feature pages must follow one of these two standard layouts to ensure consistency:
  1. **CRUD Standard**: The `breadcrumb` → `card header` → `two-column grid` (main + sidebar) pattern from [templates/change_management/create.html](../templates/change_management/create.html). 
  2. **Settings Standard**: The `breadcrumb` → `page header` → `aside nav pills` + `main content` pattern from [templates/account.html](../templates/account.html).
- **Layout Requirements**:
  - `body_class` must contain `content-top` and content wrapped in `<div class="container page-content-full">`.
  - Responsive collapse must occur at `@media (max-width: 960px)` so sidebars drop below and actions stack vertically.
- **Content width**: Must match [static/css/change_management.css](change_management.css) (lines 667–698). Add `body.<feature>-<type>-page .container`, `body.<feature>-<type>-page .container .container` (nested container), and `.<feature>-<type>-page .<feature>-wrapper` rules. See [AGENTS.md](../../AGENTS.md) §8.5 "Feature page CSS pattern".
- Keep your CSS aligned with the `change-mgmt-*` or `account-*` naming rhythm and the spacing tokens called out in [AGENTS.md](../../AGENTS.md) §8.5.
