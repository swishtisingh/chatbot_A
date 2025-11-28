"""Utilities for retrieving short conversation snippets from the database."""

from typing import List, Dict
from sqlalchemy import text
from app.core.database import ENGINE
from datetime import timedelta, datetime


def _fetch_recent_messages(session_id: str, minutes: int = 10) -> List[Dict]:
    sql = text("""
        SELECT id, role, message_text, created_utc
        FROM messages
        WHERE session_id = :sid
          AND created_utc >= DATE_SUB(UTC_TIMESTAMP(), INTERVAL :mins MINUTE)
        ORDER BY id ASC
    """)
    with ENGINE.begin() as conn:
        rows = conn.execute(sql, {"sid": session_id, "mins": minutes}).mappings().all()
    return [dict(r) for r in rows]


def get_context_for_conversation(session_id: str, minutes: int = 10, max_messages: int = 12) -> str:
    if not session_id:
        return ""

    raw_rows = _fetch_recent_messages(session_id, minutes)
    if not raw_rows:
        return ""

    formatted_rows = [
        f"{'User' if row['role']=='user' else 'Bot'}: {(row.get('message_text') or '').strip()}"
        for row in raw_rows
        if (row.get('message_text') or '').strip()
    ]

    # Optional safety cap
    formatted_rows = formatted_rows[-max_messages:]

    formatted = "\n".join(formatted_rows)
    return formatted