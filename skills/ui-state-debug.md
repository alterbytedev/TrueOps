# Skill: UI State Debug

## Goal
Diagnose and fix Alpine.js local state issues and HTMX partial update problems — including FOUC, broken toggles, failed swaps, and CSRF errors in HTMX requests.

## When to Use
- An Alpine.js `x-show` element flickers or never hides.
- A modal/dropdown controlled by Alpine.js doesn't open or close.
- An HTMX request fires but the page doesn't update.
- An HTMX POST returns 400 (CSRF token missing).
- An HTMX swap inserts into the wrong element.
- `x-data` state behaves unexpectedly after HTMX swap.

## Prerequisites
- Browser DevTools open (Network tab for HTMX, Console for Alpine.js errors).
- Flask app running in debug mode.
- Understanding of the Alpine.js + HTMX interaction pattern used in TrueOps.

## Alpine.js Debug Checklist

### Problem: Element flickers on page load
**Cause**: `x-show` visible briefly before Alpine initializes.

**Fix**: Add `[x-cloak]` to the element and the corresponding CSS rule:

```html
<div x-data="{ open: false }">
  <div x-show="open" x-cloak>  <!-- Add x-cloak here -->
    ...
  </div>
</div>
```

Verify this CSS rule exists in the relevant CSS file:
```css
[x-cloak] { display: none !important; }
```

This rule is typically in `static/css/base.css` or `static/css/components.css`. If missing, add it there.

### Problem: `x-show` / `@click` has no effect
**Cause 1**: `x-data` is not wrapping the interacting elements.

```html
<!-- BROKEN: x-data and @click are siblings, not parent/child -->
<div x-data="{ open: false }"></div>
<button @click="open = !open">Toggle</button>  <!-- Not inside x-data scope -->

<!-- FIXED: button is inside x-data scope -->
<div x-data="{ open: false }">
  <button @click="open = !open">Toggle</button>
  <div x-show="open">Content</div>
</div>
```

**Cause 2**: Multiple `x-data` scopes interfering.

```html
<!-- BROKEN: nested x-data creates a new scope, parent state not accessible -->
<div x-data="{ open: false }">
  <div x-data="{ other: true }">
    <button @click="open = !open">Won't work</button>  <!-- 'open' not in this scope -->
  </div>
</div>
```

Fix: Move the element out of the inner `x-data` scope, or add `open` to the inner scope too.

### Problem: Alpine.js state doesn't update after HTMX swap
**Cause**: HTMX replaces DOM content but Alpine.js doesn't reinitialize on swapped content by default.

**Fix**: Use Alpine's `x-init` on the swapped fragment, or ensure the HTMX swap target is at the `x-data` boundary:

```html
<!-- Good pattern: x-data wraps the entire HTMX swap target -->
<div id="ticket-panel" x-data="{ expanded: false }">
  <!-- HTMX swaps content inside here -->
</div>
```

If Alpine needs to run on new HTMX content, use the HTMX `htmx:afterSwap` event:
```html
<div @htmx:after-swap.camel="$nextTick(() => Alpine.initTree($el))">
```

## HTMX Debug Checklist

### Problem: HTMX POST returns 400 Bad Request
**Cause**: CSRF token missing from HTMX request.

**Fix option 1** — Include CSRF token in the form:
```html
<form hx-post="/tickets/create" hx-target="#response">
  <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
  <!-- form fields -->
</form>
```

**Fix option 2** — Include CSRF token in `hx-headers`:
```html
<button hx-post="/tickets/create"
        hx-headers='{"X-CSRFToken": "{{ csrf_token() }}"}'
        hx-target="#response">
  Submit
</button>
```

**Fix option 3** — Global HTMX CSRF header (useful for single-page interactions):
```html
<meta name="csrf-token" content="{{ csrf_token() }}">
<script>
  document.addEventListener('htmx:configRequest', function(event) {
    event.detail.headers['X-CSRFToken'] = document.querySelector('meta[name="csrf-token"]').content;
  });
</script>
```

### Problem: HTMX swaps but wrong element is updated
**Cause**: `hx-target` selector doesn't match any element, or matches the wrong one.

**Debug steps:**
1. Inspect the page — verify the target element has the expected `id` or class.
2. Check for typos: `hx-target="#ticket-list"` vs `id="ticketlist"`.
3. Verify `hx-swap` value: default is `innerHTML`, use `outerHTML` to replace the element itself.

```html
<!-- Explicit target and swap -->
<div hx-get="/tickets/fragment"
     hx-target="#ticket-list"
     hx-swap="innerHTML">
  Load Tickets
</div>

<div id="ticket-list">
  <!-- Content will be swapped here -->
</div>
```

### Problem: HTMX request fires but nothing updates visually
**Debug via DevTools:**
1. Open Network tab → filter by Fetch/XHR → trigger the HTMX action.
2. Check: Did the request fire? What was the response status? Is the response HTML?
3. A 200 response with empty body causes a silent no-op swap.

**Check Flask route returns HTML, not a redirect:**
```python
# BAD — HTMX fragment route returns redirect, caller gets confused
@bp.route("/tickets/fragment")
@login_required
def tickets_fragment():
    return redirect(url_for("service_desk.index"))  # Wrong for HTMX

# GOOD — returns partial HTML
@bp.route("/tickets/fragment")
@login_required
def tickets_fragment():
    tickets = get_all_tickets()
    return render_template("service_desk/_ticket_list.html", tickets=tickets)
```

### Problem: OOB swap not updating disconnected element
**Cause**: `hx-swap-oob="true"` element has wrong `id` or is not in the response.

```python
# Flask route must include the OOB element in its response
# The response HTML must contain the element with hx-swap-oob="true"
return render_template("service_desk/_fragment.html",
                       tickets=tickets,
                       badge_count=get_notification_count())
```

Template:
```html
<!-- Main response content -->
<ul>{% for t in tickets %}...{% endfor %}</ul>

<!-- OOB element — updates disconnected element on page -->
<span id="notification-badge" hx-swap-oob="true">{{ badge_count }}</span>
```

## Alpine + HTMX Coordination Problem

When Alpine.js state should update after an HTMX event:

```html
<div x-data="{ submitting: false }" 
     @htmx:before-request.camel="submitting = true"
     @htmx:after-request.camel="submitting = false">
  <button hx-post="/submit" :disabled="submitting">
    <span x-show="!submitting">Submit</span>
    <span x-show="submitting" x-cloak>Submitting...</span>
  </button>
</div>
```

## Done Criteria

- [ ] FOUC eliminated with `[x-cloak]` + CSS rule.
- [ ] Alpine `x-data` scope correctly wraps all interacting elements.
- [ ] Every HTMX POST/PUT includes CSRF token.
- [ ] HTMX `hx-target` matches an existing element `id`.
- [ ] HTMX fragment routes return HTML, not redirects.
- [ ] OOB swaps include the element in the response with correct `id`.
- [ ] Alpine state reinitializes correctly after HTMX content swaps.
- [ ] Browser DevTools show no console errors related to Alpine or HTMX.
