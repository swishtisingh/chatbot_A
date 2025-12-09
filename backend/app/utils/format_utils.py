from __future__ import annotations

import markdown
import re
from html import unescape
from typing import Optional

_HTML_TAG_RE = re.compile(r"<[a-zA-Z/][^>]*>")


def format_answer_text(answer: Optional[str]) -> str:
    """Normalize answer text by unescaping and trimming whitespace."""
    if not answer:
        return ""
    text_val = unescape(answer)
    return text_val.strip()


def render_answer_html(answer: Optional[str]) -> str:
    """
    Return an HTML-safe representation of the answer.
    If the answer already contains HTML tags, preserve them.
    Otherwise, treat the text as Markdown and convert to HTML.
    """
    if not answer:
        return ""
    text_val = answer.strip()
    if not text_val:
        return ""
    if _HTML_TAG_RE.search(text_val):
        return text_val
    try:
        return markdown.markdown(text_val, extensions=["extra", "sane_lists"], output_format="html5")
    except Exception:
        return text_val.replace("\n", "<br>")


__all__ = ["format_answer_text", "render_answer_html"]
