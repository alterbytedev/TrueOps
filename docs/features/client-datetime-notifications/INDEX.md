# Client-Side DateTime Notifications - Documentation Index

## Quick Links

**Start here:**
- [`README.md`](README.md) - Feature overview and quick reference

**Implementation details:**
- [`NOTIFICATION_CLIENT_DATETIME_CHANGES.md`](NOTIFICATION_CLIENT_DATETIME_CHANGES.md) - Detailed technical changes
- [`IMPLEMENTATION_GUIDE.md`](IMPLEMENTATION_GUIDE.md) - How it works + troubleshooting

**Comprehensive guides:**
- [`NOTIFICATION_DATETIME_SUMMARY.md`](NOTIFICATION_DATETIME_SUMMARY.md) - Complete overview with benefits
- [`CLIENT_DATETIME_IMPLEMENTATION_CHECKLIST.md`](CLIENT_DATETIME_IMPLEMENTATION_CHECKLIST.md) - Testing checklist

## File Guide

| File | Best For | Length |
|------|----------|--------|
| README.md | Quick overview, key files, basic testing | ⭐ Short |
| IMPLEMENTATION_GUIDE.md | Understanding how it works, step-by-step flow | ⭐⭐ Medium |
| NOTIFICATION_DATETIME_SUMMARY.md | Complete details, all benefits, technical info | ⭐⭐⭐ Long |
| CLIENT_DATETIME_IMPLEMENTATION_CHECKLIST.md | Testing verification, quality assurance | ⭐⭐ Medium |
| NOTIFICATION_CLIENT_DATETIME_CHANGES.md | Before/after comparison, exact modifications | ⭐ Short |

## What This Feature Does

### Problem
Notifications were formatted on the server using server timezone (UTC), but users are in different timezones around the world.

### Solution
Moved date formatting to the browser using JavaScript. Each browser automatically detects the user's local timezone and displays times correctly.

### Result
✅ No server timezone configuration needed  
✅ Times always show in user's local timezone  
✅ Works automatically with HTMX panel updates  
✅ Graceful fallback for JavaScript-disabled browsers

## Code Changes Summary

```
4 files modified:
├── flask_app/routes/notifications.py (updated _format_notification_dates)
├── templates/base.html (added utils.js)
├── templates/notifications/_panel_list.html (data-datetime attribute)
└── templates/notifications/index.html (data-datetime attribute)

1 file created:
└── static/js/utils.js (client-side formatting utility)
```

## For Developers

### Using This Feature in New Code

Add timestamps with this pattern:
```html
<span data-datetime="{{ timestamp_iso }}">{{ timestamp_iso }}</span>
```

The JavaScript will automatically:
1. Find the element with `data-datetime` attribute
2. Parse the ISO timestamp in browser timezone
3. Format it as "Apr 15, 2026 at 2:30 PM"
4. Replace the displayed text

### Example

```python
# In your template
{{ n.created_at }}  # ISO format from server (e.g., "2026-04-15T14:30:00")
```

```html
<!-- In your HTML -->
<span data-datetime="{{ n.created_at }}">{{ n.created_at }}</span>
```

Result: "Apr 15, 2026 at 2:30 PM" (automatically formatted for user's timezone)

## Need Help?

- **Understanding the flow?** → Read `IMPLEMENTATION_GUIDE.md`
- **Troubleshooting?** → Check `IMPLEMENTATION_GUIDE.md` troubleshooting section
- **Testing?** → Follow `CLIENT_DATETIME_IMPLEMENTATION_CHECKLIST.md`
- **Technical details?** → See `NOTIFICATION_DATETIME_SUMMARY.md`

## Related Code Locations

**Backend:**
- Notification routes: `flask_app/routes/notifications.py` (lines 254, 378, 434)
- Notification data: `app_db/notifications.py`

**Frontend:**
- Utility library: `static/js/utils.js`
- Base template: `templates/base.html`
- Navbar panel: `templates/notifications/_panel_list.html`
- Full page: `templates/notifications/index.html`

**Documentation:**
- Main guide: `.claude/CLAUDE.md` (mentions this feature)
- Feature folder: `docs/features/client-datetime-notifications/`

---

**Status:** ✅ Complete and ready for use  
**Last Updated:** 2026-04-15
