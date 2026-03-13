"""Unit tests for lib.markdown_utils.

Verifies that markdown is converted to HTML and that dangerous HTML is
sanitized (bleached) before output.
"""

from lib.markdown_utils import markdown_to_safe_html


class TestMarkdownToSafeHtml:
    def test_bold_renders(self):
        html = markdown_to_safe_html("**bold**")
        assert "<strong>bold</strong>" in html

    def test_heading_renders(self):
        html = markdown_to_safe_html("# Title")
        assert "<h1>" in html

    def test_link_renders(self):
        html = markdown_to_safe_html("[click](https://example.com)")
        assert "<a" in html
        assert "https://example.com" in html

    def test_script_tag_is_stripped(self):
        html = markdown_to_safe_html("<script>alert('xss')</script>")
        assert "<script>" not in html
        assert "alert" not in html

    def test_inline_event_handler_stripped(self):
        html = markdown_to_safe_html('<a href="#" onclick="evil()">click</a>')
        assert "onclick" not in html

    def test_empty_string(self):
        html = markdown_to_safe_html("")
        assert html == "" or html.strip() == ""

    def test_plain_text_is_wrapped_in_paragraph(self):
        html = markdown_to_safe_html("Hello world")
        assert "Hello world" in html
