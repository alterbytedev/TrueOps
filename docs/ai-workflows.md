# AI Workflows for TrueOps

These workflows are repository-grounded and combine engineering and UX checks.

## 1) Adding a new feature
1. Map request to `docs/SPECS.md` (or add spec entry).
2. Inspect existing sibling feature patterns across:
   - route (`flask_app/routes/...`)
   - data helper (`app_db/...`)
   - template (`templates/...`)
   - CSS module (`static/css/...`)
   - tests (`tests/...`)
3. Implement using existing abstractions (permission helpers, form classes, component macros).
4. Add/adjust tests.
5. Validate UX states:
   - default render
   - validation feedback
   - loading/fragment behavior if HTMX involved
   - empty/error states
6. Run verification commands and record evidence in spec.

## 2) Fixing a bug
1. Reproduce with existing tests or add failing test first when feasible.
2. Trace issue across route → helper → template boundaries.
3. Apply minimal fix in the layer that owns the bug.
4. Validate regression risk in connected pages/fragments.
5. Confirm user-facing impact:
   - does error feedback remain clear?
   - does flow still return to expected page/state?
6. Re-run relevant tests and baseline checks.

## 3) Creating/expanding CRUD
1. Follow established CRUD layouts (`change_management` / `service_desk` patterns).
2. Ensure create/edit/view/list consistency in naming, controls, and action locations.
3. Form UX checklist:
   - labels + hints
   - server validation messages
   - CSRF token
   - preserved values on validation failure (where applicable)
4. Feedback loop checklist:
   - success flash/toast
   - redirect target is expected
   - list fragments/filters remain coherent
5. Add unit/integration tests for permission + status transitions.

## 4) Adding an endpoint
1. Place endpoint in correct blueprint module.
2. Apply required decorators (`@login_required`, role decorator as needed).
3. Keep heavy logic in `app_db` helper, not route body.
4. If endpoint is fragment-oriented, mirror existing HTMX contract:
   - dedicated partial template
   - predictable target/swap behavior
5. Add integration test for auth + permission + response shape.

## 5) Refactoring safely
1. Avoid changing route names/template paths unless explicitly requested.
2. Refactor one unit at a time (function/module/template block).
3. Preserve role semantics and workflow status names.
4. Compare before/after UI interactions on touched pages.
5. Run existing test suite and quality checks.

## 6) Writing tests
1. Decide scope:
   - unit for pure helper/business logic
   - integration for route/permission/template behavior
2. Reuse fixtures from `tests/conftest.py`.
3. Include UX-relevant assertions when applicable:
   - key text/labels
   - redirect expectations
   - permission-denied behavior
4. Keep tests deterministic and aligned to current conventions.

## 7) Debugging production issues
1. Identify impacted route/domain helper/template.
2. Verify role/permission behavior first for access issues.
3. Check error-handler path and flash/feedback surface.
4. Add focused regression test after root cause identified.
5. Include user-facing impact summary in spec/PR notes.

## 8) Optimizing performance
1. Focus first on expensive query/render hotspots within existing architecture.
2. Preserve endpoint contracts and template structure.
3. For UX, improve perceived performance using existing patterns:
   - HTMX fragment loading indicators
   - non-blocking panel refresh
   - clear empty/loading states
4. Re-validate user flow remains understandable during async updates.

## 9) Expanded AI agent roles

### Engineering agents
- **Feature Builder**: implements new scoped capability across route/helper/template/test layers.
- **Bug Fixer**: reproduces and resolves defects with minimal blast radius.
- **Refactor Reviewer**: checks architectural boundary preservation and regression risk.
- **Test Writer**: adds unit/integration coverage for behavior and permission paths.
- **Performance Optimizer**: improves query/render efficiency without contract drift.
- **Documentation Writer**: updates specs/guides aligned to real implementation.

### UI/UX agents
- **UI Consistency Reviewer**: detects inconsistent structure/class/component usage.
- **UX Flow Optimizer**: improves clarity of create/edit/delete/approval journeys.
- **Design System Enforcer**: enforces token and component reuse from `static/css/` and templates.
- **Accessibility Auditor**: validates semantic structure, labels, ARIA usage, and keyboard parity.
- **Frontend Interaction Specialist**: validates Alpine/HTMX interaction states and feedback loops.
