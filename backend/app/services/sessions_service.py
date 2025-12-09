from __future__ import annotations

import uuid
from typing import Optional
from sqlalchemy import text

from app.core.database import ENGINE
from app.services.session_store import ensure_session, ensure_user
from app.utils.message_utils import hydrate_bot_messages


def _new_session_id() -> str:
    """Return a short unique session identifier."""
    return uuid.uuid4().hex[:12]


def _resolve_ids(x_user_id: Optional[str], x_session_id: Optional[str]) -> tuple[str, str]:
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


def new_session(x_user_id: Optional[str]) -> tuple[str, str]:
    return _resolve_ids(x_user_id, None)


def list_sessions(x_user_id: Optional[str], limit: int, offset: int) -> dict:
    user_id, _ = resolve_ids(x_user_id, None)
    return {"items": _list_sessions(user_id, limit, offset)}


def list_messages(session_id: str, x_user_id: Optional[str], limit: int) -> dict:
    user_id, _sid = resolve_ids(x_user_id, session_id)
    max_limit = 500
    lim = max(1, min(limit, max_limit))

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
                WHERE m.session_id = :sid
                AND m.user_id    = :uid
                AND NOT (m.role = 'user' AND m.message_text LIKE 'Get answer for:%')
                ORDER BY m.id ASC
                LIMIT :lim
                """
            ),
            {"sid": session_id, "uid": user_id, "lim": lim},
        ).mappings().all()

    return {"items": hydrate_bot_messages(rows)}


def end_session(session_id: str, x_user_id: Optional[str]) -> dict:
    user_id, _ = resolve_ids(x_user_id, session_id)
    _end_session(session_id, user_id)
    return {"ok": True}


def delete_session(session_id: str, x_user_id: Optional[str]) -> dict:
    user_id, _ = resolve_ids(x_user_id, session_id)
    with ENGINE.begin() as cx:
        cx.execute(text("DELETE FROM messages WHERE session_id=:sid AND user_id=:uid"), {"sid": session_id, "uid": user_id})
        cx.execute(text("DELETE FROM sessions WHERE session_id=:sid AND user_id=:uid"), {"sid": session_id, "uid": user_id})
    return {"ok": True}


__all__ = [
    "new_session",
    "list_sessions",
    "list_messages",
    "end_session",
    "delete_session",
    "resolve_ids",
]


# Public wrappers for shared use
def resolve_ids(x_user_id: Optional[str], x_session_id: Optional[str]) -> tuple[str, str]:
    return _resolve_ids(x_user_id, x_session_id)
