# SPECS.md

Shared, structured delivery specs for this repository.

Use this file to plan work before coding, keep team decisions visible, and verify implementation against explicit acceptance criteria.

## 1) How To Use This File

For each meaningful change:
1. Add a new spec section using the template below.
2. Keep status updated as work progresses.
3. Record verification evidence before closing.
4. If scope changes, update the spec first, then code.

If a change is tiny (docs typo, rename, comment-only), you can skip full spec details but still include a short verification note in PR/commit context.

---

## 2) Spec Template

Copy this block for each new initiative.

```md
## SPEC-<id>: <short title>

### Metadata
- Owner:
- Reviewers:
- Status: Draft | In Progress | In Review | Done | Blocked
- Priority: P0 | P1 | P2 | P3
- Target date:
- Related files:

### Problem Statement
What is broken/missing today? Why does it matter?

### Goals
- Goal 1
- Goal 2

### Non-Goals
- Explicitly out of scope item 1
- Explicitly out of scope item 2

### Constraints
- Technical constraints
- Security/compliance constraints
- Backward-compatibility constraints

### Current State Notes
- Relevant route/DB/template/runtime behavior
- Existing gotchas or dependencies

### Proposed Design
#### API / Route changes
- New or changed endpoints
- Auth requirements

#### Data model / SQL changes
- New tables/columns/indexes
- Migration/backfill notes

#### UI / Template changes
- New pages/forms/actions
- CSRF and authorization behavior

#### Streamlit changes (if any)
- New pages/navigation
- Data access patterns

### Implementation Plan
1. Step 1
2. Step 2
3. Step 3

### Acceptance Criteria
- [ ] Criterion 1 (observable behavior)
- [ ] Criterion 2 (security/permission behavior)
- [ ] Criterion 3 (failure mode or edge case)

### Verification Plan
- Commands to run
- Manual checks to perform
- Negative tests (unauthorized/invalid input)

### Risks and Mitigations
- Risk 1 -> mitigation
- Risk 2 -> mitigation

### Rollback Plan
How to safely revert if deploy causes issues.

### Change Log
- YYYY-MM-DD: <decision or scope update>

### Verification Evidence
- Command output summary:
- Manual test summary:
- Open follow-ups:
```

---

## 3) Verification Baseline (This Repo)

Unless the spec defines stricter checks, use at least:

```bash
python3 -m compileall -q app_db flask_app flask_server.py scripts models.py
```

Add relevant checks based on touched areas:
- Routes/templates changed: verify route renders, nav link works, form includes CSRF token.
- Auth/admin changed: verify anonymous/user/admin permission paths.
- Raw SQL changed: verify query executes with expected columns and error handling.
- Streamlit changed: verify page registration and app startup.

---

## 4) Active Specs

## SPEC-001: Protected Example API Form Page

### Metadata
- Owner:
- Reviewers:
- Status: Done
- Priority: P2
- Target date:
- Related files: `flask_app/routes/example_api_form.py`, `lib/rest_client.py`, `templates/example_api_form.html`, `static/css/crud.css`

### Problem Statement
Need a protected Flask page demonstrating form submission to an external API (JSONPlaceholder) via the backend, with secure API key handling for future use.

### Goals
- Protected route with form (title, body, userId) that POSTs to JSONPlaceholder via backend
- Display API response on the page
- Document how to use and how to store secrets safely in env vars

### Non-Goals
- Real API authentication (JSONPlaceholder is public)
- Persisting API responses to database

### Constraints
- API call must be server-side only
- Follow AGENTS.md "Add a protected Flask route" playbook
- Use @login_required, url_for, CSRF on forms

### Acceptance Criteria
- [x] `/example-api-form` requires login; unauthenticated users redirect to login
- [x] Form includes CSRF token and submits via POST
- [x] API call is made from Flask backend only (no client-side fetch)
- [x] Valid submission shows the API response on the page
- [x] Invalid submission (missing title/body) shows flash and stays on form
- [x] Page documents how to use and how to store secrets in env vars
- [x] Nav link "Example API Form" appears under Example Editor Menu for logged-in editor+ users

### Verification Evidence
- `python3 -m compileall -q app_db flask_app flask_server.py scripts models.py` passes
- Manual: Login, navigate to Example API Form, submit form, verify response displays

---

## SPEC-002: Change Management

### Metadata
- Owner:
- Reviewers:
- Status: Done
- Priority: P1
- Target date:
- Related files: `flask_app/routes/change_management.py`, `app_db/change_management.py`, `app_db/models.py`, `templates/change_management/*.html`, `static/css/change_management.css`

### Problem Statement
Need a protected Flask feature for change management with two-stage approval (approval1 → approval2), full CRUD for privileged roles, and PDF attachment support.

### Goals
- User/Editor can propose new change requests
- Two-stage approval: approval1 first, then approval2
- Status flow: draft → approved_approval1 → ready → complete; Reject1 at draft (stores reason); Reject2 at approved_approval1 (reverts to draft)
- Form fields: Title, Background, Current state, Planned changes, Rollback plan, Execute at, Severity, PDF attachment
- Full CRUD for admin, approval1, approval2
- Other users can edit their own requests (only when draft) and view all
- Admin can revert status (e.g. approved_approval1 → draft)
- Attachments in uploads/change_management/ with admin housekeeping for orphans

### Acceptance Criteria
- [x] `/change-management` requires login; lists all change requests
- [x] Create form includes all fields and CSRF token; supports PDF upload; full-width layout with columns
- [x] View page shows detail and embedded PDF viewer; full-width with content + PDF sidebar
- [x] Edit/Delete: owner only when draft; admin/approval1/approval2 always
- [x] Approve1 (approval1/admin) when status is draft
- [x] Approve2 (approval2/admin) when status is approved_approval1
- [x] Reject1 (approval1/admin) when status is draft — requires reason, stores feedback
- [x] Reject2 (approval2/admin) when status is approved_approval1 — requires reason, reverts to draft
- [x] Admin can change status (revert to draft, etc.)
- [x] Admin attachments housekeeping for orphan PDFs
- [x] Nav link "Change Management" appears for authenticated users

### Verification Evidence
- `python3 -m compileall -q app_db flask_app flask_server.py scripts models.py` passes
- 
---

## SPEC-003: Multi-Format Attachment Support in Change Management

### Metadata
- Owner:
- Reviewers:
- Status: Done
- Priority: P2
- Target date:
- Related files: `flask_app/routes/change_management.py`, `templates/change_management/create.html`, `templates/change_management/edit.html`, `templates/change_management/view.html`, `static/css/change_management.css`

### Problem Statement
The change management feature only supported PDF attachments with inline preview. Users need support for other common document types (Word, Excel, Markdown, Text) even if they don't support inline preview.

### Goals
- Support `.pdf`, `.doc`, `.docx`, `.xls`, `.xlsx`, `.md`, `.txt` uploads.
- Keep inline preview for PDF only.
- Provide a clear download button for non-PDF attachments.
- Ensure consistent UI and icon alignment across all attachment types.
- Increase max upload size to 20MB.

### Acceptance Criteria
- [x] Create/Edit forms accept all specified extensions.
- [x] File upload handles MIME types correctly for all supported formats.
- [x] View page renders PDF in iframe as before.
- [x] View page renders a download link/button with a file icon for non-PDF files.
- [x] Download button icons are correctly sized (16px) and aligned with text.
- [x] Max upload size for attachments is 20MB.

### Verification Evidence
- `python3 -m compileall -q app_db flask_app flask_server.py scripts` passes.
- Manual check: Uploaded .docx and .xlsx files; verified "Download File" button appears with correct icon size/alignment.
- Manual check: Uploaded .pdf file; verified inline preview still works and opens in new tab correctly.
- Manual check: Max size limit tested in route logic.

