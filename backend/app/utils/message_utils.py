from __future__ import annotations

import re
from typing import Iterable, Mapping, Any

_PLACEHOLDER_RE = re.compile(r"\{\{\s*input\.text\s*\}\}", re.IGNORECASE)
_QUESTION_PREFIX_RE = re.compile(r"(^|\n)\s*Q\)\s*\{\{\s*input\.text\s*\}\}", re.IGNORECASE)


def replace_input_placeholder(text: str | None, question: str | None) -> str | None:
    """
    Replace placeholder tokens in text with the provided question,
    including prefixed 'Q) {{ input.text }}' variants.
    """
    if not text or not isinstance(text, str):
        return text
    q = (question or "").strip()
    if not q:
        return text

    def prefix_repl(match: re.Match[str]) -> str:
        prefix = match.group(1) or ""
        return f"{prefix}Q) {q}"

    updated = _QUESTION_PREFIX_RE.sub(prefix_repl, text)
    updated = _PLACEHOLDER_RE.sub(lambda m: q, updated)
    return updated


def hydrate_bot_messages(rows: Iterable[Mapping[str, Any]]) -> list[dict]:
    """
    Replace '{{ input.text }}' placeholders in bot messages with the last user text.
    """
    hydrated: list[dict] = []
    last_user_text = ""
    for r in rows:
        data = dict(r)
        if data.get("role") == "user":
            last_user_text = (data.get("message_text") or "").strip()
        elif data.get("role") == "bot":
            bot_text = data.get("message_text") or ""
            if last_user_text:
                bot_text = _PLACEHOLDER_RE.sub(last_user_text, bot_text)
            data["message_text"] = bot_text
        hydrated.append(data)
    return hydrated


__all__ = ["replace_input_placeholder", "hydrate_bot_messages"]
