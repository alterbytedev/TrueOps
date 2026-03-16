# Service Desk Width Alignment + Standard Layout Documentation

## Advice: Yes, Make It Standard

**Recommendation: Standardize on the Change Management layout for all feature pages. This is the only layout standard.**

### Why it's best practice

1. **Already canonical** — AGENTS.md designates `change_management/create.html` as the gold standard; extending this to index/view pages creates one consistent pattern.
2. **Visual consistency** — Same content width across index, create, edit, and view pages within a feature (and across features) improves UX and perceived quality.
3. **Simpler implementation** — One layout pattern reduces mistakes and makes new features easier to implement correctly.
4. **Better use of space** — Full viewport width with `var(--content-padding)` is responsive and uses screen real estate well on wide displays.
5. **Maintainability** — Documented standard reduces drift and ad-hoc overrides.

### The standard pattern (only standard for feature pages)

- **Container**: `max-width: 100% !important`, `width: 100% !important`, `padding-left/right: var(--content-padding) !important`
- **Nested container**: `padding-left/right: 0 !important` (avoids double padding — `base.html` wraps content in `.container`, templates add `.container.page-content-full`)
- **Wrapper**: `max-width: 100% !important`, `padding: 0 var(--content-padding) 2rem`
- **Body class**: `content-top <feature>-<type>-page` (e.g. `change-mgmt-index-page`, `service-desk-index-page`)

---

## Implementation Plan

### 1. Update [AGENTS.md](../../AGENTS.md)

**§1.2 Layout Consistency** — Strengthen content-width standard and make it the only standard:

- Replace the "Content width standard" bullet with a stronger statement:
  - **Content width standard (only standard)**: All feature pages (index, create, edit, view) must use the same full-width layout. No alternatives. The container must have `max-width: 100%` and `padding: var(--content-padding)`; the feature wrapper must have `max-width: 100%`; nested containers must have padding removed to avoid double padding. See §8.5 "Feature page CSS pattern" for the exact rules. Reference: [static/css/change_management.css](static/css/change_management.css) lines 667–698.

**§8 Full-width feature page layout** (around line 266) — Clarify that feature pages use §8.5 only:

- Add at the start: "For feature pages (index, create, edit, view), **§8.5 is the only standard**. Do not use `--content-max` or other width constraints for feature pages — they use full viewport width with `var(--content-padding)`."
- Update bullet 4 (Content-type-specific width) to add: "**Exception**: Feature pages (index, create, edit, view) do NOT use these tokens; they use the full-width pattern in §8.5."

**§8.5 Feature page CSS pattern** — Add the missing nested container rule:

- After the container override block, add step 2 (renumber existing step 2 to 3):
  - **Nested container** — Add `body.<feature>-<type>-page .container .container` to remove double padding (base.html wraps content in `.container`; templates add `.container.page-content-full`):
```css
body.<feature>-index-page .container .container,
body.<feature>-create-page .container .container,
body.<feature>-edit-page .container .container,
body.<feature>-view-page .container .container {
    padding-left: 0 !important;
    padding-right: 0 !important;
    margin-left: 0 !important;
    margin-right: 0 !important;
    max-width: 100% !important;
}
```
- Update the Wrapper step to: "Add `.<feature>-<type>-page .<feature>-wrapper` with `max-width: 100% !important` for each page type (index, create, edit, view). Base `.<feature>-wrapper` has `padding: 0 var(--content-padding) 2rem`."
- Add: "Copy the complete pattern from [static/css/change_management.css](static/css/change_management.css) lines 667–698. All three parts (container, nested container, wrapper) are required."

### 2. Update [static/css/service_desk.css](static/css/service_desk.css)

1. **Consolidate container overrides** — Replace scattered rules (lines 3–22) with one block for all four page types:
```css
/* Layout — full width across all feature pages (match Change Management, AGENTS.md §8.5) */
body.service-desk-view-page .container,
body.service-desk-index-page .container,
body.service-desk-create-page .container,
body.service-desk-edit-page .container {
    max-width: 100% !important;
    width: 100% !important;
    padding-left: var(--content-padding) !important;
    padding-right: var(--content-padding) !important;
}

/* Remove double padding and width constraints on nested containers */
body.service-desk-view-page .container .container,
body.service-desk-index-page .container .container,
body.service-desk-create-page .container .container,
body.service-desk-edit-page .container .container {
    padding-left: 0 !important;
    padding-right: 0 !important;
    margin-left: 0 !important;
    margin-right: 0 !important;
    max-width: 100% !important;
}
```
Remove `body.service-desk-view-page .container > *` (lines 11–14) — redundant.

2. **Extend wrapper max-width** — Apply to all page types:
```css
.service-desk-index-page .service-desk-wrapper,
.service-desk-create-page .service-desk-wrapper,
.service-desk-edit-page .service-desk-wrapper,
.service-desk-view-page .service-desk-wrapper {
    max-width: 100% !important;
}
```

### 3. Update [static/css/RULE.md](static/css/RULE.md)

In "Layout for new feature pages":

- Update the Content width bullet to: "Content width must match [static/css/change_management.css](static/css/change_management.css) (lines 667–698). Add `body.<feature>-<type>-page .container`, `body.<feature>-<type>-page .container .container` (nested container), and `.<feature>-<type>-page .<feature>-wrapper` rules. See [AGENTS.md](../../AGENTS.md) §8.5 'Feature page CSS pattern'. **This is the only standard** — no alternatives for feature pages."

---

## Summary

| File | Change |
|------|--------|
| `AGENTS.md` | §1.2: Strengthen content-width as only standard; §8: Clarify feature pages use §8.5 only; §8.5: Add nested container rule, extend wrapper guidance |
| `static/css/service_desk.css` | Consolidate container overrides; add nested container rule; extend wrapper max-width to create/edit/view |
| `static/css/RULE.md` | Add nested container to pattern; state "only standard" |
