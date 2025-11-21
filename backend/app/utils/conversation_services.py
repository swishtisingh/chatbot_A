"""Utilities for retrieving short conversation snippets from the database."""

from typing import List, Dict
from sqlalchemy import text
from app.core.database import ENGINE


def _fetch_recent_messages(session_id: str, fetch_limit: int) -> List[Dict]:
    """Fetch the most recent messages for a session."""
    sql = text("""
        SELECT id, role, message_text
        FROM messages
        WHERE session_id = :sid
        ORDER BY id DESC
        LIMIT :lim
    """)
    with ENGINE.begin() as conn:
        rows = conn.execute(sql, {"sid": session_id, "lim": fetch_limit}).mappings().all()
    return [dict(r) for r in rows]


def get_context_for_conversation(session_id: str, user_messages: int = 1, bot_messages: int = 1) -> str:
    """Return the last user and bot message as short context."""
    if not session_id:
        return ""

    fetch_limit = (user_messages + bot_messages) * 3
    raw_rows = _fetch_recent_messages(session_id, fetch_limit)

    selected: List[Dict] = []
    user_count = bot_count = 0

    for row in raw_rows:
        text_value = (row.get("message_text") or "").strip()
        if not text_value:
            continue

        role = row.get("role")
        if role == "user" and user_count < user_messages:
            selected.append(row)
            user_count += 1
        elif role == "bot" and bot_count < bot_messages:
            selected.append(row)
            bot_count += 1

        if user_count >= user_messages and bot_count >= bot_messages:
            break

    selected.sort(key=lambda r: r["id"])

    formatted = "\n".join(
        [f"{'User' if r['role']=='user' else 'Bot'}: {r['message_text']}" for r in selected]
    )

    print(f"[DEBUG] Using {len(selected)} messages for session {session_id}")
    print(f"[DEBUG] Formatted session context:\n{formatted}\n=== END OF SESSION CONTEXT ===\n")

    return formatted
