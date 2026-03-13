"""Markdown-to-HTML conversion with sanitization for safe template rendering."""

from __future__ import annotations

import re

import bleach
import markdown

ALLOWED_TAGS = [
    "p",
    "br",
    "strong",
    "em",
    "b",
    "i",
    "code",
    "pre",
    "ul",
    "ol",
    "li",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "a",
    "blockquote",
    "hr",
    "table",
    "thead",
    "tbody",
    "tr",
    "th",
    "td",
]

ALLOWED_ATTRIBUTES = {
    "a": ["href", "title", "rel"],
}

_SCRIPT_TAG_RE = re.compile(r"<script\b[^>]*>.*?</script\s*>", re.IGNORECASE | re.DOTALL)


def markdown_to_safe_html(text: str | None) -> str:
    """Convert markdown to sanitized HTML for safe template rendering.

    Returns an empty string for empty or None input.
    Uses bleach to strip dangerous tags/attributes and prevent XSS.
    """
    if text is None:
        return ""

    # Strip out script tags and their contents before markdown processing so
    # that no script markup or payload (e.g. ``alert('xss')``) survives.
    text = _SCRIPT_TAG_RE.sub("", text)

    if not text.strip():
        return ""

    html = markdown.markdown(
        text,
        extensions=["fenced_code", "tables", "nl2br"],
    )
    cleaned = bleach.clean(
        html,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        strip=True,
    )
    # Add rel="noopener noreferrer" to links for security
    if "<a " in cleaned:
        cleaned = cleaned.replace('<a href=', '<a rel="noopener noreferrer" href=')
    return cleaned
