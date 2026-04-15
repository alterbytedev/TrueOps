---
name: Admin User Creation Modal Fixes
description: Fixed Alpine.js context issues preventing user creation form from working
type: feedback
---

## Issues Fixed

The "Add New User" button and form had two critical issues preventing user creation:

1. **Button not opening modal** — The button used `@click="AppModal.open('addModal')"` (Alpine directive) but lacked Alpine context
2. **Form combobox not working** — The Organization combobox inside the form uses `x-model` (Alpine directive) but the form lacked Alpine context

## Solutions Applied

Added `x-data="{}"` to:
- `.admin-hero-actions` div (line 29) — enables the "Add New User" button
- `#addUserForm` form (line 253) — enables Organization combobox in Add User modal
- `#editForm` form (line 289) — enables Organization combobox in Edit User modal

**Why:** Alpine.js directives (`@click`, `x-model`, etc.) require a parent element with `x-data` to initialize. Without it, Alpine doesn't process those directives.

**How to apply:** Whenever adding Alpine directives to a form or element, ensure a parent has `x-data` attribute initialized.
