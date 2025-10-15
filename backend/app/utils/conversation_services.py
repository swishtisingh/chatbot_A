"""Utilities for retrieving short conversation snippets from the database."""

from typing import List, Dict

from sqlalchemy import text

from db import ENGINE


def _fetch_recent_messages(session_id: str, fetch_limit: int) -> List[Dict]:
    """Pull the most recent ``fetch_limit`` messages for the session."""

    sql = text(
        """
        SELECT id, role, message_text
        FROM messages
        WHERE session_id = :sid
        ORDER BY id DESC
        LIMIT :lim
        """
    )

    with ENGINE.begin() as conn:
        rows = conn.execute(sql, {"sid": session_id, "lim": fetch_limit}).mappings().all()

    return [dict(r) for r in rows]


def get_context_for_conversation(session_id: str, *, user_messages: int = 3, bot_messages: int = 3) -> str:
    """Return a chronologically ordered snippet of the last conversation turns.

    The function gathers up to ``user_messages`` user turns and ``bot_messages`` bot
    turns (default: 3 each) from the end of the conversation.  The snippet is
    formatted as a readable transcript, which can be supplied to the LLM as
    recent context.
    """

    if user_messages <= 0 and bot_messages <= 0:
        return ""

    fetch_limit = max(user_messages + bot_messages, 1) * 4  # generous buffer
    raw_rows = _fetch_recent_messages(session_id, fetch_limit)

    selected: List[Dict] = []
    user_count = 0
    bot_count = 0

    for row in raw_rows:
        text_value = (row.get("message_text") or "").strip()
        if not text_value:
            continue

        role = row.get("role")
        if role == "user" and user_count < user_messages:
            selected.append({"id": row["id"], "role": role, "message_text": text_value})
            user_count += 1
        elif role == "bot" and bot_count < bot_messages:
            selected.append({"id": row["id"], "role": role, "message_text": text_value})
            bot_count += 1

        if user_count >= user_messages and bot_count >= bot_messages:
            break

    # Sort in chronological order (oldest first) for prompt readability
    selected.sort(key=lambda r: r["id"])

    # Debug logs to aid troubleshooting during integration/testing
    print(f"[DEBUG] Retrieved {len(raw_rows)} messages for session {session_id}")
    for i, r in enumerate(reversed(raw_rows), 1):
        preview = (r.get("message_text") or "")[:100]
        print(f"Message {i}: role={r.get('role')}, text={preview}")

    formatted_lines = []
    for entry in selected:
        prefix = "User:" if entry["role"] == "user" else "Bot:"
        formatted_lines.append(f"{prefix} {entry['message_text']}")

    formatted = "\n".join(formatted_lines)
    print(
        "[DEBUG] Formatted session context:\n"
        f"{formatted}\n=== END OF SESSION CONTEXT ===\n"
    )

    return formatted

