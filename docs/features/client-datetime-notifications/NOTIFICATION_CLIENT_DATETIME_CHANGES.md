# Client-Side DateTime Formatting for Notifications

## Summary
Updated the notification system to use client-side date/time formatting instead of server-side formatting. This ensures notifications display in the user's local timezone instead of the server's timezone.

## Changes Made

### 1. **Flask Routes** (`flask_app/routes/notifications.py`)
   - Modified `_format_notification_dates()` function to ensure `created_at` is in ISO format instead of a pre-formatted string
   - Updated the `index()` route to call `_format_notification_dates()` instead of inline formatting
   - The ISO format string is passed to templates and formatted on the client side

### 2. **Client-Side JavaScript Utility** (NEW: `static/js/utils.js`)
   - Created `formatLocalDateTime()` function to format ISO 8601 datetime strings to local timezone
   - Implemented `formatAllDateTimes()` to batch-process elements with `data-datetime` attribute
   - Added `initializeLocalDateTimes()` to initialize formatting on page load
   - Auto-initializes on DOMContentLoaded and re-initializes after HTMX swaps for dynamic updates
   - Format: "MMM DD, YYYY at h:MM AM/PM" (e.g., "Apr 15, 2026 at 2:30 PM")

### 3. **Base Template** (`templates/base.html`)
   - Added script include for `static/js/utils.js` to make formatting available globally
   - Script is placed after vendor scripts for proper initialization order

### 4. **Notification Panel Template** (`templates/notifications/_panel_list.html`)
   - Changed from `{{ n.created_at_formatted }}` to `<p data-datetime="{{ n.created_at }}">{{ n.created_at }}</p>`
   - The `data-datetime` attribute contains the ISO timestamp for client-side processing
   - Fallback text displays raw timestamp if JavaScript fails

### 5. **Notification Index Template** (`templates/notifications/index.html`)
   - Updated notification item meta to use `<span data-datetime="{{ n.created_at }}">{{ n.created_at }}</span>`
   - Same pattern as panel list for consistency and client-side formatting

## How It Works

1. **Server (Python)**
   - Notifications are stored with UTC timestamps in the database
   - API returns ISO 8601 formatted strings (e.g., "2026-04-15T14:30:00+00:00")

2. **Client (JavaScript)**
   - Browser automatically parses ISO timestamp with correct timezone info
   - `formatLocalDateTime()` converts to user's local timezone
   - Format is user-friendly: "Apr 15, 2026 at 2:30 PM"
   - Elements with `data-datetime` attribute are automatically processed

3. **Dynamic Updates**
   - After HTMX swaps (notification panel updates), `initializeLocalDateTimes()` is called again
   - New notification times are automatically formatted

## Benefits

✅ **Accurate Timezone Display** - Shows time in user's local timezone, not server timezone
✅ **No Server Configuration Needed** - Works without timezone configuration on server
✅ **Better UX** - Users see times relative to their location
✅ **Automatic Updates** - Works with HTMX dynamic panel updates
✅ **Graceful Fallback** - If JavaScript disabled, raw ISO format is shown
✅ **Performance** - No extra server requests for date formatting

## Testing

To test the changes:

1. **Manual Testing in Browser**
   - Open the application in your browser
   - Navigate to /notifications or view notification panel
   - Verify timestamps are displayed in your local timezone (not UTC)
   - Change system timezone and refresh to verify local formatting works

2. **HTMX Updates**
   - Mark notifications as read to trigger panel refresh
   - Verify new formatted dates appear correctly after swap

3. **Browser Console Test** (in `test_date_formatting.html`)
   - Open the test file to verify JavaScript formatting function works independently

## Files Modified
- `flask_app/routes/notifications.py` - Updated date formatting logic
- `templates/base.html` - Added utils.js script
- `templates/notifications/_panel_list.html` - Changed to data-datetime attribute
- `templates/notifications/index.html` - Changed to data-datetime attribute

## Files Created
- `static/js/utils.js` - Client-side date formatting utility
- `test_date_formatting.html` - Test page for verifying date formatting
