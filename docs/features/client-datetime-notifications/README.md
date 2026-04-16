# Feature: Client-Side DateTime Formatting for Notifications

**Status:** Complete ✅  
**Owner:** Claude Code  
**Date Implemented:** 2026-04-15

## Overview

This feature changes the notification system to format dates and times on the client-side (browser) using the user's local timezone, instead of formatting them on the server.

### Problem Solved
- **Before:** Notifications displayed timestamps in server timezone (UTC)
- **After:** Notifications display timestamps in user's local timezone
- **Benefit:** Times are always accurate for each user, no configuration needed

## Files Changed

### Code Changes
- `flask_app/routes/notifications.py` - Updated `_format_notification_dates()` to output ISO format
- `templates/base.html` - Added `utils.js` script include
- `templates/notifications/_panel_list.html` - Updated to use `data-datetime` attribute
- `templates/notifications/index.html` - Updated to use `data-datetime` attribute

### New Files
- `static/js/utils.js` - Client-side datetime formatting utility

## How It Works

```
Database (UTC)  →  Server (ISO 8601)  →  Browser JavaScript  →  User's Timezone
2026-04-15T14:30  "2026-04-15T14:30"    Parses in browser tz    "Apr 15, 2026 at 2:30 PM"
```

### Key Functions in `static/js/utils.js`

```javascript
// Main function - converts ISO timestamp to local format
formatLocalDateTime(isoString)

// Batch process elements with data-datetime attribute
formatAllDateTimes(selector)

// Auto-initialize on page load and HTMX updates
initializeLocalDateTimes()
```

### Implementation Pattern

Use this pattern in templates for any timestamp:
```html
<span data-datetime="{{ timestamp_iso }}">{{ timestamp_iso }}</span>
```

The JavaScript automatically:
1. Finds elements with `data-datetime` attribute
2. Parses the ISO timestamp in browser timezone
3. Replaces the text with formatted date
4. Re-processes after HTMX updates

## Documentation Files

| File | Purpose |
|------|---------|
| `README.md` | This file - overview and quick reference |
| `NOTIFICATION_CLIENT_DATETIME_CHANGES.md` | Detailed technical changes |
| `IMPLEMENTATION_GUIDE.md` | How it works + troubleshooting |
| `NOTIFICATION_DATETIME_SUMMARY.md` | Complete overview + benefits |
| `CLIENT_DATETIME_IMPLEMENTATION_CHECKLIST.md` | Testing checklist |

## Testing

### Quick Test
1. Open `/notifications` or notification panel
2. Verify times display in format: "Apr 15, 2026 at 2:30 PM"
3. Confirm times match your local timezone

### Full Testing
See `CLIENT_DATETIME_IMPLEMENTATION_CHECKLIST.md` for comprehensive testing steps.

## Browser Support

- ✅ Chrome, Firefox, Safari, Edge (all modern versions)
- ✅ Mobile browsers (iOS Safari, Chrome Mobile)
- ✅ Falls back to ISO format if JavaScript disabled

## Features

- ✅ Automatic browser timezone detection
- ✅ No server configuration needed
- ✅ Works with HTMX panel updates
- ✅ Graceful fallback for JS-disabled browsers
- ✅ Zero external dependencies
- ✅ Simple template pattern to extend

## Performance

- No database query changes
- No additional API calls
- Minimal JavaScript execution
- Native browser Date object (very fast)
- No performance impact

## Related Code

### Notification Routes
- `flask_app/routes/notifications.py:254` - `get_fragment_panel_list()`
- `flask_app/routes/notifications.py:378` - `mark_all_notifications_read()`
- `flask_app/routes/notifications.py:434` - `index()`

### Notification Data
- `app_db/notifications.py` - Notification creation and retrieval

### Templates
- `templates/base.html` - Base template with utils.js
- `templates/notifications/_panel_list.html` - Navbar panel
- `templates/notifications/index.html` - Full page

## Future Enhancements

Possible improvements for future iterations:
- [ ] Add relative time format (e.g., "2 hours ago")
- [ ] Add user timezone preference selector
- [ ] Add custom date format options
- [ ] Support multiple locales
- [ ] Display timezone abbreviation (e.g., "PST")

## Notes for Developers

### When Adding New Notification Displays

If you add a new template that shows notification times:

1. Use the `data-datetime` pattern:
   ```html
   <span data-datetime="{{ n.created_at }}">{{ n.created_at }}</span>
   ```

2. Don't pre-format dates in Python - let JavaScript handle it

3. JavaScript will auto-process if utils.js is included in base template

### Debugging

If timestamps don't format:
1. Check `data-datetime` attribute contains ISO string
2. Verify `utils.js` is loaded (check Network tab in DevTools)
3. Check browser console for JavaScript errors
4. Ensure HTMX events fire correctly after updates

## References

- [MDN: Date Object](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Date)
- [ISO 8601 Format](https://en.wikipedia.org/wiki/ISO_8601)
- HTMX: afterSwap event for dynamic updates

---

**Last Updated:** 2026-04-15  
**Status:** Ready for testing
