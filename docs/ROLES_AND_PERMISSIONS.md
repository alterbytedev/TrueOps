# Roles and Permissions

This document is the single source of truth for role names and capability semantics. All permission checks in routes and templates should use the helpers and constants from `app_db/user_roles.py` (re-exported by `app_db`). Do not define duplicate role sets in blueprints or hardcode role lists in templates.

Role names follow enterprise/ITOM-style naming: **operator** (staff), **requestor** (ticket requester), **change_approver_1** / **change_approver_2** (change workflow stages). No ambiguous terms like "user" (which could mean any account).

## Canonical role list (DB values)

Defined in `app_db/user_roles.py` as `ROLE_CHOICES`:

| Role                  | Description |
| --------------------- | ----------- |
| `viewer`              | Read-only access; default for new sign-ups. |
| `operator`            | Staff operator: Service Desk (assign/resolve/close), Example Features nav; cannot manage docs. |
| `editor`              | Content editor: same as operator plus create/edit documentation. |
| `change_approver_1`   | Change approval stage 1 (L1 / CAB stage 1): same as editor plus approve/reject at stage 1 (draft → approved_first_approval). |
| `change_approver_2`   | Change approval stage 2 (L2 / CAB stage 2): same as editor plus approve/reject at stage 2 (approved_first_approval → approved_second_approval). |
| `admin`               | Full access: user management, site settings, SLA, housekeeping, all approvals. |
| `auditor`             | View-only admin: can view Admin panel (user list, settings, SLA, audit log); cannot add/edit/delete users or change settings. |
| `requestor`           | Ticket requestor: create and view own tickets; limited nav (no Analytics, Docs, Change Management). |

Unknown or invalid role values are normalized to `viewer` by `normalize_role()`. Legacy values (`user`, `customer`, `approval1`, `approval2`) are migrated to the new names on app startup via `migrate_legacy_role_values()`.

## Role hierarchy / tracks

Roles are not enforced as a strict linear hierarchy in code; capabilities are defined per-role. Conceptually:

- **Staff track:** `viewer` → `operator` → `editor` → `change_approver_1` → `change_approver_2` → `admin`. Each step adds capabilities (e.g. operator adds Service Desk actions; editor adds docs; change_approver_1/2 add approval stages; admin adds full system control).
- **Requestor track:** `requestor` is a separate track—limited to own tickets and limited nav (no Analytics, Docs, Change Management). Used for end users who submit and track service desk tickets only.
- **Auditor:** Can view the Admin panel (user list, audit log, site settings, SLA) with no mutate rights; supports separation of duties and compliance.

Change approval roles map to common ITOM/ITIL terms: `change_approver_1` = L1 or CAB stage 1; `change_approver_2` = L2 or CAB stage 2.

## Capability constants (named by capability)

All capability sets live in `app_db/user_roles.py`. Use these constants or the helper functions; do not redefine equivalent sets elsewhere.

| Constant | Roles | Use for |
| -------- | ----- | ------- |
| `ROLES_SEE_EXAMPLE_FEATURES` | operator, editor, change_approver_1, change_approver_2, admin | Example Features nav visibility. |
| `ROLES_SERVICE_DESK_STAFF`   | operator, editor, change_approver_1, change_approver_2, admin | Assign/resolve/close tickets; staff vs requestor. |
| `ROLES_CAN_MANAGE_DOCS`      | editor, change_approver_1, change_approver_2, admin | Create and edit documentation (excludes operator). |
| `ROLES_CAN_MARK_CHANGE_COMPLETE` | operator, editor, change_approver_1, change_approver_2, admin | Mark approved change requests as complete. |
| `ROLES_CHANGE_FULL_CRUD`     | admin, change_approver_1, change_approver_2 | Edit any change request; mark complete; approve/reject. |
| `ROLES_CHANGE_APPROVER_1`    | change_approver_1, admin | Approve or reject at change approval stage 1. |
| `ROLES_CHANGE_APPROVER_2`    | change_approver_2, admin | Approve or reject at change approval stage 2. |
| `ROLES_ADMIN`                | admin | Full admin: mutate users, settings, SLA, housekeeping. |
| `ROLES_CAN_VIEW_ADMIN`       | admin, auditor | Can open Admin panel (auditor is view-only). |
| `ROLES_AUDITOR`              | auditor | View-only admin access. |
| `ROLES_REQUESTOR`            | requestor | Requestor; limited to own tickets and limited nav. |
| `ROLES_SHIFT_MANAGE`         | admin, change_approver_1, change_approver_2 | Assign/change shifts; configure work hours (Shift Scheduler). |

## Helper functions

Import from `app_db` and call with a role string (e.g. `current_user.role` or `getattr(user, "role", "viewer")`):

| Function | Returns True when |
| -------- | ----------------- |
| `can_manage_docs(role)` | Role can create/edit docs. |
| `is_service_desk_staff(role)` | Role can assign/resolve/close tickets. |
| `can_see_example_features(role)` | Role sees Example Features nav. |
| `can_mark_change_complete(role)` | Role can mark approved change requests as complete. |
| `can_change_full_crud(role)` | Role can edit any change request and perform approvals. |
| `can_approve_change_stage1(role)` | Role can approve at stage 1. |
| `can_approve_change_stage2(role)` | Role can approve at stage 2. |
| `is_admin(role)` | Role is administrator (full mutate). |
| `can_view_admin(role)` | Role can view the Admin panel (admin or auditor). |
| `is_auditor(role)` | Role is auditor (view-only admin). |
| `is_requestor(role)` | Role is requestor (limited to own tickets; limited nav). |
| `can_manage_shifts(role)` | Role can assign/change shifts and configure work hours. |
| `can_view_shifts(role)` | Role can view the shift schedule (staff). |

## Template permission flags (context processor)

The app injects these booleans into every template so you can avoid hardcoded role lists in Jinja:

- `current_user_can_manage_docs`
- `current_user_is_staff`
- `current_user_can_see_example_features`
- `current_user_is_admin`
- `current_user_can_view_admin`
- `current_user_is_auditor`
- `current_user_is_requestor`
- `current_user_can_approve_change_stage1`
- `current_user_can_approve_change_stage2`
- `current_user_can_mark_change_complete`
- `current_user_can_manage_shifts`
- `current_user_can_view_shifts`

Use these instead of `current_user.role in ['...']` or `current_user.role == 'admin'`.

## Naming convention

- **Role names (DB):** Lowercase; descriptive (operator, requestor, change_approver_1, change_approver_2). Stored in `User.role`. No generic terms that double as "any user" (e.g. we use **operator** not **user**).
- **Display names:** `ROLE_DISPLAY_NAMES` and `get_role_display_name(role)` in `app_db/user_roles.py` provide human-readable labels for the UI (e.g. "Change Approver (L1)" for `change_approver_1`). The Jinja filter `role_display_name` is available in templates (e.g. `{{ user.role | role_display_name }}`).
- **Capability constants:** Name by *what the user can do* (e.g. `ROLES_CAN_MANAGE_DOCS`, `ROLES_SERVICE_DESK_STAFF`), not by a single role name.
- **Helpers:** `can_*` or `is_*` functions that take a role string and return a boolean. Used in routes and, via context processor, in templates.

## Adding a new role

1. Add the role to `ROLE_CHOICES` in `app_db/user_roles.py`.
2. Add it to the appropriate capability sets (e.g. `ROLES_SERVICE_DESK_STAFF`, `ROLES_CAN_MANAGE_DOCS`) and/or add new capability sets and helpers.
3. Use `@role_required("new_role", "admin")` (or similar) in routes that should allow it.
4. If the new role should see nav items or UI controlled by the context processor, ensure the relevant capability set in `user_roles.py` includes the new role; the context processor uses those sets.
5. Update this document and `docs/FRAMEWORK_REFERENCE.md` §16.

Do not add new role lists in blueprints; keep the single source of truth in `app_db/user_roles.py`.
