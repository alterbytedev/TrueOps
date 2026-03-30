# User Flows

Key interaction flows currently implemented in TrueOps.

## 1) Authentication flow
References: `flask_app/routes/auth.py`, `templates/login.html`, `templates/signup.html`, `templates/account.html`
1. User opens `/login`.
2. Valid credentials create authenticated session and redirect to `/`.
3. Invalid credentials return login with feedback.
4. Account management is centralized at `/account` (profile + password sections).
5. Logout ends session and returns to login.

## 2) Documentation flow
References: `flask_app/routes/docs.py`, `templates/docs_index.html`, `templates/docs_editor.html`, `templates/docs_view.html`
1. User browses docs index or tag-filtered lists.
2. User opens doc view by slug.
3. Eligible roles open editor to create/update content.
4. Save redirects to document view with feedback.
5. Admin-only housekeeping/delete actions manage attachments and lifecycle.

## 3) Service Desk flow (create → manage → close)
References: `flask_app/routes/service_desk.py`, `templates/service_desk/*`, `app_db/service_desk.py`
1. User creates ticket from `/service-desk/create`.
2. Ticket appears in list with filters/search.
3. Staff assigns ticket and updates status/comments from detail view.
4. SLA/escalation context is reflected in list/detail presentation.
5. Resolution/closure updates feedback and downstream notifications.

## 4) Change Management flow (create → approvals → complete)
References: `flask_app/routes/change_management.py`, `templates/change_management/*`, `app_db/change_management.py`
1. Requestor creates change request with overview + implementation + rollback + schedule.
2. List and detail pages present status/severity and activity timeline.
3. Stage 1 and stage 2 approvers execute approval/rejection actions.
4. After second approval, eligible users mark complete/close.
5. Comments/attachments and notifications support workflow visibility.

## 5) Shift Scheduler flow
References: `flask_app/routes/shift_scheduler.py`, `templates/shift_scheduler/*`, `app_db/shift_scheduler.py`
1. User opens scheduler index and week context.
2. Managers configure templates/rules and assign or auto-assign shifts.
3. Assignment change/delete flows run through dedicated forms/fragments.
4. Stats/analytics/on-shift fragments provide operational visibility.

## 6) Notifications loop
References: `flask_app/routes/notifications.py`, `templates/notifications/*`, `templates/base.html`
1. Unread badge is refreshed via fragment endpoint.
2. Opening panel loads list fragment.
3. User navigates from notification or marks one/all as read.
4. Badge/list refresh reflects read-state changes.

## 7) Organizations management flow
References: `flask_app/routes/organizations.py`, `templates/organizations/*`
1. Admin opens organizations index.
2. Create/edit/view/delete actions use standard CRUD feedback loops.
3. List fragment supports refresh and consistency with main index.

## 8) Home dashboard micro-flows
References: `flask_app/routes/home.py`, `templates/home.html`, `templates/home/_notepad_*.html`
1. Dashboard renders role-aware summary and quick links.
2. Notepad panel loads/edit/saves through dedicated endpoints/fragments.
3. On-shift and notification areas update asynchronously via fragments.
