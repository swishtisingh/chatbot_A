from __future__ import annotations

import uuid
from typing import Optional, Tuple

from sqlalchemy import text

from app.core.database import ENGINE, ensure_session, ensure_user


def _new_session_id() -> str:
    """Return a short unique session identifier."""
    return uuid.uuid4().hex[:12]


def _resolve_ids(
    x_user_id: Optional[str],
    x_session_id: Optional[str],
) -> Tuple[str, str]:
    """Ensure both user and session records exist, returning their identifiers."""
    user_id = (x_user_id or f"anon-{uuid.uuid4().hex[:6]}").strip()
    session_id = (x_session_id or _new_session_id()).strip()
    ensure_user(user_id)
    ensure_session(session_id, user_id)
    return user_id, session_id


def _end_session(session_id: str, user_id: str) -> None:
    """Mark a session as ended."""
    with ENGINE.begin() as cx:
        cx.execute(
            text(
                """
                UPDATE sessions
                SET ended_utc = UTC_TIMESTAMP()
                WHERE session_id = :sid AND user_id = :uid
                """
            ),
            {"sid": session_id, "uid": user_id},
        )


def _list_sessions(user_id: str, limit: int = 50, offset: int = 0) -> list[dict]:
    """Return paginated session metadata for a user."""
    with ENGINE.begin() as cx:
        rows = cx.execute(
            text(
                """
                SELECT s.session_id,
                       s.started_utc,
                       s.ended_utc,
                       COALESCE(MAX(m.created_utc), s.started_utc) AS last_activity
                FROM sessions s
                LEFT JOIN messages m
                  ON m.session_id = s.session_id AND m.user_id = s.user_id
                WHERE s.user_id = :uid
                GROUP BY s.session_id, s.started_utc, s.ended_utc
                ORDER BY last_activity DESC
                LIMIT :lim OFFSET :off
                """
            ),
            {"uid": user_id, "lim": limit, "off": offset},
        ).mappings().all()
    return [dict(r) for r in rows]


def _get_messages(session_id: str, user_id: str, limit: int = 500) -> list[dict]:
    """Fetch session messages including per-user feedback."""
    with ENGINE.begin() as cx:
        rows = cx.execute(
            text(
                """
                SELECT
                    m.id,
                    m.role,
                    m.message_text,
                    m.answer_source,
                    m.confidence,
                    m.is_failed,
                    m.created_utc,
                    (
                      SELECT f.rating
                      FROM feedback f
                      WHERE f.message_id = m.id
                        AND f.user_id    = :uid
                      ORDER BY f.created_utc DESC, f.id DESC
                      LIMIT 1
                    ) AS rating
                FROM messages m
                WHERE m.session_id = :sid AND m.user_id = :uid
                ORDER BY m.id ASC
                LIMIT :lim
                """
            ),
            {"sid": session_id, "uid": user_id, "lim": limit},
        ).mappings().all()
    return [dict(r) for r in rows]


__all__ = [
    "_new_session_id",
    "_resolve_ids",
    "_end_session",
    "_list_sessions",
    "_get_messages",
]
