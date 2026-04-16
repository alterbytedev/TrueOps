/**
 * Utility functions for TrueOps frontend
 */

/**
 * Format an ISO datetime string to local user datetime.
 * @param {string} isoString - ISO 8601 datetime string (e.g., "2026-04-15T14:30:00")
 * @param {string} format - Optional format string. Defaults to "MMM DD, YYYY at h:MM AM/PM"
 * @returns {string} Formatted datetime string in local timezone
 */
function formatLocalDateTime(isoString, format = null) {
  try {
    // Parse the ISO string
    const date = new Date(isoString);

    // Check if date is valid
    if (isNaN(date.getTime())) {
      return isoString; // Return original string if parsing fails
    }

    // Default format: "Apr 15, 2026 at 2:30 PM"
    if (!format) {
      const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
      const month = months[date.getMonth()];
      const day = String(date.getDate()).padStart(2, '0');
      const year = date.getFullYear();
      const hours = date.getHours();
      const minutes = String(date.getMinutes()).padStart(2, '0');
      const ampm = hours >= 12 ? 'PM' : 'AM';
      const hour12 = hours % 12 || 12;

      return `${month} ${day}, ${year} at ${hour12}:${minutes} ${ampm}`;
    }

    // Custom format support (future enhancement)
    return date.toLocaleString();
  } catch (e) {
    console.error('Error formatting date:', e);
    return isoString;
  }
}

/**
 * Format all elements with data-datetime attribute.
 * This is useful for batch processing notification timestamps.
 * @param {string} selector - CSS selector for elements to format (default: '[data-datetime]')
 */
function formatAllDateTimes(selector = '[data-datetime]') {
  document.querySelectorAll(selector).forEach(function (el) {
    const isoString = el.getAttribute('data-datetime');
    if (isoString) {
      el.textContent = formatLocalDateTime(isoString);
      // Mark as processed
      el.removeAttribute('data-datetime');
    }
  });
}

/**
 * Initialize date formatting when DOM is ready.
 * Call this once on page load, or after HTMX swaps.
 */
function initializeLocalDateTimes() {
  formatAllDateTimes('[data-datetime]');
}

// Auto-initialize when DOM is ready
if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', initializeLocalDateTimes);
} else {
  initializeLocalDateTimes();
}

// Re-initialize after HTMX swaps (notifications panel updates)
document.body.addEventListener('htmx:afterSwap', initializeLocalDateTimes);
