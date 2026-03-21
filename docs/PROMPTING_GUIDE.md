# Prompting Guide

Use these prompt templates when asking an AI agent to change this codebase.
They are aligned with the current repo shape: Flask auth gateway, Streamlit dashboard wrapper, PostgreSQL only, spec-first delivery, and the route/template/CSS conventions in `AGENTS.md`.

Keep prompts short and specific. The best prompts usually include:

- the feature goal
- the affected surface area
- any hard constraints
- the verification you want back

---

## 1) Before You Prompt

Use this checklist to make the request easier for the agent to execute:

- Name the exact feature or bug.
- Say whether it affects Flask, Streamlit, data helpers, templates, or CSS.
- Mention if it needs auth, roles, CSRF, or database changes.
- If the change is non-trivial, ask for a `SPEC-*` entry in `docs/SPECS.md`.
- Ask for tests and verification commands up front.

Useful repo references:

- `AGENTS.md` for working rules, route map, and UI conventions.
- `docs/SPECS.md` for spec-first planning and evidence.
- `docs/FRAMEWORK_REFERENCE.md` for page patterns, auth, and Streamlit setup.
- `docs/TESTING.md` for test layout and fixture behavior.
- `static/css/RULE.md` for CSS conventions.

---

## 2) Master Prompt

Use this when the feature is not obviously just one page or one small bug.

```text
Add: <short feature description>.

Follow AGENTS.md and the repo docs strictly.

Before coding:
- If this is non-trivial, add or update a SPEC-* entry in docs/SPECS.md.
- List the impacted routes, templates, data helpers, and tests.
- State whether the work is Flask, Streamlit, data, or CSS focused.

Implement only the scoped change.
Keep the current app structure intact:
- Flask pages live in blueprints under flask_app/routes/.
- Core ORM models live in app_db/models.py.
- Raw SQL or reporting helpers live in app_db/*.py through app_db/engine.py.
- Streamlit pages live in streamlit_pages/ and are registered in streamlit_app.py.
- Templates should extend base.html and use the existing design system and page patterns.
- Every POST form must include CSRF protection.
- Protect authenticated pages with @login_required and role-gated pages with the repo helpers.

After coding:
- Add or update tests where appropriate.
- Run the relevant verification commands.
- Summarize what changed and any follow-ups.
```

---

## 3) Targeted Prompts

Use one of these when the feature type is clear.

### New protected Flask page

```text
Add a protected Flask page for: <what the page does>.

Follow AGENTS.md and docs/FRAMEWORK_REFERENCE.md.
Use @login_required, CSRF for forms, and role helpers if needed.
If this needs a new blueprint, register it in flask_app/__init__.py.
Follow the existing feature-page layout pattern from templates/change_management/create.html:
- body_class includes content-top
- page content is wrapped in <div class="container page-content-full">
- use the existing card/grid/footer structure

Do not introduce inline styles or ad hoc layout patterns.
Add tests for access control and the main happy path.
```

### New CRUD feature

```text
Add a CRUD feature for: <entity name>.

Follow AGENTS.md, docs/SPECS.md, and docs/FRAMEWORK_REFERENCE.md.
Keep data access in app_db/<feature>.py or the existing ORM layer as appropriate.
If the feature needs routes, add the blueprint and register it in flask_app/__init__.py.
Templates must extend base.html and use the current CRUD page pattern.
Every POST form must include csrf_token.
If the feature is user-facing, update navigation in the existing template structure.

Add unit tests for the helper logic and integration tests for the request flow when needed.
```

### New Streamlit page

```text
Add a Streamlit page for: <dashboard use case>.

Follow AGENTS.md and docs/FRAMEWORK_REFERENCE.md.
Create streamlit_pages/<name>.py with import streamlit as st.
Register the page in streamlit_app.py using st.Page and st.navigation.
Keep the page aligned with the current dashboard patterns and avoid adding Flask code unless it is truly required.

Add or update tests if the page touches shared helpers or startup behavior.
```

### Form that calls an external API

```text
Add a protected Flask form that submits to an external API for: <what the form does>.

Follow AGENTS.md, docs/FRAMEWORK_REFERENCE.md, and docs/TESTING.md.
Make the API call server-side only.
Store secrets in environment variables.
Use @login_required, CSRF protection, and the current role helpers if access should be restricted.
If a reusable client helper is needed, keep it in a backend helper module rather than the template or browser code.

Add tests for success, failure, and permission handling.
```

### CSS or template refresh

```text
Refresh the UI for: <page or component>.

Follow AGENTS.md and static/css/RULE.md.
Keep the change within the existing design system:
- reuse tokens from variables.css
- reuse existing button, card, form, and utility classes
- do not add inline styles
- keep the feature-page layout consistent with templates/change_management/create.html

If new CSS is needed, place it in the relevant feature module and import it through static/css/base.css.
```

### Troubleshooting or bug fix

```text
Troubleshoot and fix this bug: <clear bug description>.

First, identify the likely root cause from the codebase before changing anything.
Check the related routes, templates, helpers, tests, and CSS if relevant.
If the issue is non-trivial, add or update a SPEC-* entry in docs/SPECS.md before editing code.

Fix only the minimum necessary code.
Keep the existing behavior intact unless the bug requires a behavior change.
Add or update tests that reproduce the bug and prove the fix.

Return:
- root cause
- files changed
- fix applied
- verification run
```

### Misaligned UI

```text
Fix this UI alignment issue: <what is misaligned and where>.

Inspect the affected template and CSS before editing.
Prefer adjusting layout, spacing, flex/grid rules, or component classes over adding ad hoc overrides.
Keep the change scoped to the affected page or component.
Do not introduce inline styles.

Verify the result against the current page structure and responsive behavior.
Return the exact CSS/template changes and any side effects.
```

### Improve UI/UX

```text
Improve the UI/UX for: <page or flow>.

Follow AGENTS.md and static/css/RULE.md.
Keep the existing app structure, auth, and data flow intact.
Focus on clarity, hierarchy, spacing, feedback states, and friction reduction.
If the change affects interaction flow, explain the user benefit and keep the implementation simple.
Avoid unnecessary visual complexity.

If this is non-trivial, add or update a SPEC-* entry in docs/SPECS.md.
Add tests if the change affects behavior, permissions, or form handling.
```

### Messy UI cleanup

```text
Clean up this messy UI: <page or component>.

Identify the main sources of visual clutter first: inconsistent spacing, too many competing colors, overloaded cards, weak hierarchy, or unclear actions.
Refactor the layout to make it more consistent and easier to scan.
Reuse existing design tokens and shared classes instead of inventing new ones.
Avoid broad rewrites unless the current structure is beyond repair.

If needed, group the work into small safe changes and explain what was intentionally left alone.
Return before/after notes, files changed, and any responsive concerns.
```

---

## 4) What To Ask The Agent To Return

Ask for these outputs when they matter:

- the files changed
- the routes or helpers touched
- the tests added or updated
- the verification commands run
- any open risk or follow-up

This keeps the result easier to review and reduces back-and-forth.

---

## 5) Good Prompt Shape

A strong prompt usually looks like this:

```text
Add <feature> for <users>.

Constraints:
- use the existing Flask blueprint pattern
- keep DB logic in app_db
- protect the page with login/role checks
- include CSRF on every POST form
- follow the current page layout and CSS rules

Deliver:
- code changes
- tests
- verification summary
```

That format is usually enough for the agent to act without extra clarification.

---

## 6) Quick References

- [AGENTS.md](../AGENTS.md) - repo rules and current app surface
- [docs/SPECS.md](SPECS.md) - spec-first workflow and verification evidence
- [docs/FRAMEWORK_REFERENCE.md](FRAMEWORK_REFERENCE.md) - architecture, page patterns, auth, and Streamlit
- [docs/TESTING.md](TESTING.md) - testing structure and fixtures
- [static/css/RULE.md](../static/css/RULE.md) - CSS conventions
