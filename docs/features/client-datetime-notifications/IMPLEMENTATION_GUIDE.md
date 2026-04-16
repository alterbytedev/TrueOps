# Implementation Guide: Client-Side DateTime Formatting

## What Was Changed

The notification system now displays dates and times in the user's local timezone instead of the server's timezone.

## Key Components

### 1. Server-Side (Python)
**File:** `flask_app/routes/notifications.py`

The `_format_notification_dates()` function was modified to:
- Accept notifications with `created_at` field (already ISO 8601 formatted from database)
- Ensure the timestamp is a string in ISO 8601 format
- NOT pre-format the date (this was moved to client)

```python
def _format_notification_dates(notifications):
    """Ensure created_at is in ISO format (handled client-side for local timezone)."""
    for notif in notifications:
        _dt = notif.get("created_at")
        if not isinstance(_dt, str):
            if hasattr(_dt, "isoformat"):
                notif["created_at"] = _dt.isoformat()
```

### 2. Client-Side JavaScript
**File:** `static/js/utils.js`

Three main functions:

1. **`formatLocalDateTime(isoString)`**
   - Input: ISO 8601 timestamp (e.g., "2026-04-15T14:30:00")
   - Output: Formatted string (e.g., "Apr 15, 2026 at 2:30 PM")
   - Automatically uses browser's local timezone

2. **`formatAllDateTimes(selector)`**
   - Finds all elements matching selector (default: `[data-datetime]`)
   - Applies `formatLocalDateTime()` to each element
   - Removes `data-datetime` attribute after processing

3. **`initializeLocalDateTimes()`**
   - Called on page load
   - Called after HTMX swaps (for dynamic updates)
   - Automatically discovers and formats all timestamps

### 3. Template Integration

**Pattern:** Use `data-datetime` attribute to mark timestamps
```html
<span data-datetime="{{ n.created_at }}">{{ n.created_at }}</span>
```

- **`data-datetime`** attribute: Contains ISO 8601 timestamp
- **Text content**: Fallback for JavaScript-disabled browsers
- JavaScript processes attribute, replaces with formatted date

**Files Updated:**
- `templates/base.html` - Includes `utils.js`
- `templates/notifications/_panel_list.html` - Navbar panel list
- `templates/notifications/index.html` - Full notifications page

## How It Works Step-by-Step

1. **User loads notifications page**
   ```
   Browser requests /notifications/
   ↓
   Server returns HTML with ISO timestamps (e.g., "2026-04-15T14:30:00")
   ↓
   Browser parses HTML and executes JavaScript
   ```

2. **JavaScript initializes on page load**
   ```
   DOMContentLoaded event fires
   ↓
   initializeLocalDateTimes() is called
   ↓
   formatAllDateTimes('[data-datetime]') finds timestamp elements
   ```

3. **Timestamps are formatted**
   ```
   For each <span data-datetime="2026-04-15T14:30:00">:
   ↓
   formatLocalDateTime("2026-04-15T14:30:00") is called
   ↓
   JavaScript Date object parses ISO string in browser timezone
   ↓
   Formatted string replaces element text (e.g., "Apr 15, 2026 at 2:30 PM")
   ```

4. **HTMX updates work automatically**
   ```
   User clicks "Mark all as read"
   ↓
   HTMX swaps notification panel HTML
   ↓
   htmx:afterSwap event fires
   ↓
   initializeLocalDateTimes() is called again
   ↓
   New timestamps are formatted
   ```

## Timezone Handling

### UTC to Local Conversion

JavaScript automatically handles this:
```javascript
new Date("2026-04-15T14:30:00")  // Browser interprets as local time if no timezone
new Date("2026-04-15T14:30:00Z") // Browser interprets as UTC, shows in local time
```

Our timestamps are UTC (from database), so JavaScript:
1. Parses the ISO string
2. Converts to local timezone
3. Displays in user's format

### Examples

If server is UTC and user is EST (UTC-5):
```
Database: 2026-04-15 14:30:00 UTC
Server sends: "2026-04-15T14:30:00"
Browser converts to EST: Apr 15, 2026 at 9:30 AM ← User sees this
```

## Testing Checklist

- [ ] Notification panel (navbar) shows times in local timezone
- [ ] Full notifications page shows times in local timezone
- [ ] Times match user's system clock
- [ ] Marking notifications as read updates panel with correct formatted times
- [ ] Page still works if JavaScript is disabled (shows ISO format as fallback)
- [ ] Different browser timezones display correctly

## Common Issues & Solutions

| Issue | Cause | Solution |
|-------|-------|----------|
| Times show as "NaN" | Invalid ISO format | Check `created_at` is ISO 8601 |
| Times don't format | `data-datetime` not found | Ensure template uses attribute |
| Times not updating after HTMX | HTMX event not triggered | Check htmx:afterSwap listener in utils.js |
| Fallback time shows when JS works | Element text not replaced | Check `formatAllDateTimes()` is called |

## Future Enhancements

Possible improvements:
- Add relative time format (e.g., "2 hours ago")
- Configurable date format per user preference
- Support for different locales
- Timezone selector in user preferences
