# HTMX + Alpine.js Tutorial

This guide is for beginners who already know vanilla JavaScript and want the shortest path to useful HTMX and Alpine.js in this repo.

The goal is practical understanding:

- **HTMX** handles server-driven UI updates with HTML over HTTP.
- **Alpine.js** handles small amounts of client-side state and interaction.
- Together they let you build responsive interfaces without turning every page into a full SPA.

---

## 1) The mental model

If you know vanilla JS, the simplest comparison is:

- Vanilla JS often means:
  - fetch data
  - update the DOM yourself
  - manage loading/error states manually
- HTMX means:
  - ask the server for HTML
  - swap that HTML into the page
  - let the server stay the source of truth
- Alpine means:
  - keep tiny UI state in the browser
  - toggle menus, modals, tabs, dropdowns, counters
  - avoid writing a large custom JS file for small interactions

Use HTMX when the server should render the new state.
Use Alpine when the browser just needs local UI state.

---

## 2) HTMX in one minute

HTMX adds HTML attributes that turn normal elements into AJAX-like requests.

Example:

```html
<button
  hx-get="/notifications/panel"
  hx-target="#notifications-panel"
  hx-swap="innerHTML">
  Load notifications
</button>

<div id="notifications-panel"></div>
```

What happens:

1. User clicks the button.
2. HTMX sends a `GET` request to `/notifications/panel`.
3. The server returns HTML, not JSON.
4. HTMX swaps that HTML into `#notifications-panel`.

That is the core idea.

### Why this is different from fetch

With `fetch`, you usually write:

```js
const res = await fetch("/notifications/panel");
const html = await res.text();
document.querySelector("#notifications-panel").innerHTML = html;
```

With HTMX, the attribute does the wiring for you.

---

## 3) HTMX attributes you will use most

### `hx-get`, `hx-post`, `hx-put`, `hx-delete`

Choose the HTTP method the server should handle.

```html
<form hx-post="/docs/upload-image" hx-target="#result" hx-swap="innerHTML">
  ...
</form>
```

### `hx-target`

Tells HTMX where to place the response.

```html
hx-target="#result"
```

### `hx-swap`

Tells HTMX how to replace the target.

Common values:

- `innerHTML`
- `outerHTML`
- `beforeend`
- `afterbegin`

Example:

```html
<div id="list" hx-swap="beforeend"></div>
```

### `hx-trigger`

Controls when the request fires.

```html
<input
  name="q"
  hx-get="/docs/search"
  hx-trigger="keyup changed delay:300ms"
  hx-target="#results">
```

This means:

- trigger on typing
- wait 300ms after the last keypress
- send the current value

### `hx-include`

Includes extra inputs in the request.

```html
<button
  hx-post="/service-desk/assign"
  hx-include="#assignment-form"
  hx-target="#assign-result">
  Save
</button>
```

### `hx-vals`

Adds extra values without hidden inputs.

```html
<button hx-post="/items/delete" hx-vals='{"force": true}'>
  Delete
</button>
```

### `hx-confirm`

Adds a browser confirmation prompt.

```html
<button hx-delete="/docs/admin/delete/12" hx-confirm="Delete this page?">
  Delete
</button>
```

---

## 4) A practical HTMX example

Say you have a search box that filters users.

### Template

```html
<input
  type="search"
  name="q"
  placeholder="Search users"
  hx-get="/admin/fragments/users"
  hx-trigger="keyup changed delay:250ms"
  hx-target="#users-table"
  hx-include="#role-filter">

<select id="role-filter" name="role">
  <option value="">All roles</option>
  <option value="admin">Admin</option>
  <option value="staff">Staff</option>
</select>

<div id="users-table">
  <!-- server renders initial table here -->
</div>
```

### Server response

The route returns a partial:

```html
<table>
  <tr><th>Name</th><th>Role</th></tr>
  <tr><td>Ada</td><td>Admin</td></tr>
</table>
```

### What to remember

- HTMX usually expects HTML fragments.
- The fragment should be valid on its own.
- You do not need to send JSON unless you explicitly want to.

---

## 5) HTMX patterns that feel natural in this repo

These are the most useful patterns here:

- load a fragment into a card or panel
- refresh part of a page after a form submit
- search/filter without a full reload
- open an editor panel from a button click
- update a badge, table, or stats block

Good HTMX candidates:

- notifications panel
- admin user fragments
- service desk tables
- shift scheduler stats or assignment panels

Bad HTMX candidates:

- complex drag-and-drop apps
- heavy client-side state machines
- anything that really wants a full SPA architecture

---

## 6) Alpine.js in one minute

Alpine gives you small reactive state directly in HTML.

Example:

```html
<div x-data="{ open: false }">
  <button @click="open = !open">Toggle</button>

  <div x-show="open">
    Hello
  </div>
</div>
```

What happens:

1. `x-data` defines local state.
2. `@click` changes the state.
3. `x-show` hides or shows the element.

This is a lightweight way to handle UI behavior without writing a separate script file.

---

## 7) Alpine directives you will use most

### `x-data`

Defines the component state.

```html
<div x-data="{ count: 0 }">
```

### `@click`

Shortcut for `x-on:click`.

```html
<button @click="count++">Add</button>
```

### `x-text`

Sets text content.

```html
<span x-text="count"></span>
```

### `x-show`

Shows or hides an element.

```html
<div x-show="open">Visible when open is true</div>
```

### `x-bind`

Binds an attribute dynamically.

```html
<button :class="open ? 'is-active' : ''">Menu</button>
```

### `x-model`

Two-way binds form values.

```html
<input x-model="query" type="search">
```

### `x-if`

Conditionally renders a template.

```html
<template x-if="open">
  <div>Rendered only when open</div>
</template>
```

### `x-cloak`

Prevents flash of uninitialized content.

```html
<div x-cloak x-show="open">Hidden until Alpine starts</div>
```

---

## 8) A practical Alpine example

Here is a simple dropdown:

```html
<div x-data="{ open: false }" class="relative">
  <button @click="open = !open" :aria-expanded="open.toString()">
    Actions
  </button>

  <div x-cloak x-show="open" @click.outside="open = false">
    <a href="/profile">Profile</a>
    <a href="/logout">Logout</a>
  </div>
</div>
```

### Why use Alpine here

This is local UI state only:

- open/closed menu
- click outside to close
- no server request required

That makes Alpine the right tool.

---

## 9) HTMX vs Alpine: which one should you use?

Use this rule of thumb:

- If the server should decide the new HTML, use **HTMX**.
- If the browser only needs to manage local UI state, use **Alpine**.
- If you need both, combine them.

Examples:

- Search results updated from the server: **HTMX**
- Modal open/close state: **Alpine**
- Form submits that replace a table fragment: **HTMX**
- Show password toggle: **Alpine**
- A date click that loads a scheduling panel: **HTMX + Alpine**

---

## 10) Combining HTMX and Alpine

This is where both tools become useful together.

Example: open a panel with Alpine, load content with HTMX.

```html
<div x-data="{ open: false }">
  <button @click="open = true">
    Add assignment
  </button>

  <div x-show="open" x-cloak>
    <div
      hx-get="/shift-scheduler/assign-form"
      hx-trigger="revealed"
      hx-target="this"
      hx-swap="innerHTML">
      Loading form...
    </div>
  </div>
</div>
```

Here:

- Alpine controls whether the panel is visible.
- HTMX loads the server-rendered form into that panel.

This division is clean and easy to maintain.

---

## 11) Common mistakes

### Mistake 1: using HTMX for everything

If the interaction is only a dropdown or modal toggle, HTMX is overkill.

### Mistake 2: using Alpine to replace server rendering

If the page already has server-side templates, do not rebuild the whole page in JavaScript.

### Mistake 3: returning JSON to an HTMX request

HTMX works best when the server returns HTML fragments.

### Mistake 4: forgetting the target

If `hx-target` is missing or wrong, the response will appear in the wrong place or nowhere.

### Mistake 5: forgetting `x-cloak`

Without it, Alpine content can flash before the framework initializes.

### Mistake 6: mixing responsibilities

Keep the rules simple:

- server handles data and rendering
- HTMX moves HTML around
- Alpine handles local UI state

---

## 12) How this repo tends to use them

In this codebase, the typical pattern is:

- Flask route renders the page
- HTMX loads fragments for partial updates
- Alpine handles page-local state and small interactions
- Lucide icons are re-initialized after HTMX swaps when needed

When you edit templates, look for existing patterns before adding new ones.

Useful places to inspect:

- `templates/home.html`
- `templates/admin.html`
- `templates/shift_scheduler/index.html`
- `templates/change_management/*`
- `templates/service_desk/*`

---

## 13) Quick cheatsheet

### HTMX

```html
<button hx-get="/path" hx-target="#box" hx-swap="innerHTML">Load</button>
<form hx-post="/path" hx-target="#result" hx-swap="innerHTML"></form>
<input hx-get="/search" hx-trigger="keyup changed delay:300ms">
```

### Alpine

```html
<div x-data="{ open: false }">
  <button @click="open = !open">Toggle</button>
  <div x-show="open" x-cloak>Content</div>
</div>
```

### Good default choices

- Use HTMX for filter/search/save flows that return HTML.
- Use Alpine for menus, modals, tabs, counters, and disclosure panels.
- Combine both when a local toggle reveals server-loaded content.

---

## 14) Learning path

If you want to get productive fast:

1. Learn `hx-get`, `hx-post`, `hx-target`, and `hx-swap`.
2. Build one small fragment swap.
3. Learn `x-data`, `@click`, `x-show`, and `x-model`.
4. Build one dropdown or modal.
5. Combine both in one feature.

That is enough to be useful in this repo without overengineering the frontend.

