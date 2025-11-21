from __future__ import annotations

import re
from typing import Optional

from fastapi import APIRouter, Header, Query
from sqlalchemy import text

from app.schemas.sessions import NewSessionOut
from app.services.sessions import (
    _end_session,
    _list_sessions,
    _resolve_ids,
)
from app.core.database import ENGINE

router = APIRouter(tags=["sessions"])


@router.post("/sessions/new", response_model=NewSessionOut)
def sessions_new(x_user_id: Optional[str] = Header(default=None)) -> NewSessionOut:
    user_id, session_id = _resolve_ids(x_user_id, None)
    return NewSessionOut(session_id=session_id)


@router.get("/sessions")
def sessions_list(
    x_user_id: Optional[str] = Header(default=None),
    limit: int = 50,
    offset: int = 0,
) -> dict:
    user_id, _ = _resolve_ids(x_user_id, None)
    return {"items": _list_sessions(user_id, limit, offset)}


@router.get("/sessions/{session_id}/messages")
def sessions_messages(
    session_id: str,
    x_user_id: Optional[str] = Header(default=None),
    limit: int = Query(default=100, ge=1, le=500),
) -> dict:
    """
    Return messages for a session, hydrating bot placeholders with the last user text.
    """
    user_id, _sid = _resolve_ids(x_user_id, session_id)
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

    placeholder_re = re.compile(r"\{\{\s*input\.text\s*\}\}", re.IGNORECASE)
    hydrated = []
    last_user_text = ""
    for r in rows:
        data = dict(r)
        if data.get("role") == "user":
            last_user_text = (data.get("message_text") or "").strip()
        elif data.get("role") == "bot":
            bot_text = data.get("message_text") or ""
            if last_user_text:
                bot_text = placeholder_re.sub(last_user_text, bot_text)
            data["message_text"] = bot_text
        hydrated.append(data)

    return {"items": hydrated}


@router.post("/sessions/{session_id}/end")
def sessions_end(session_id: str, x_user_id: Optional[str] = Header(default=None)) -> dict:
    user_id, _ = _resolve_ids(x_user_id, session_id)
    _end_session(session_id, user_id)
    return {"ok": True}


@router.delete("/sessions/{session_id}")
def sessions_delete(session_id: str, x_user_id: Optional[str] = Header(default=None)) -> dict:
    user_id, _ = _resolve_ids(x_user_id, session_id)
    with ENGINE.begin() as cx:
        cx.execute(
            text("DELETE FROM messages WHERE session_id=:sid AND user_id=:uid"),
            {"sid": session_id, "uid": user_id},
        )
        cx.execute(
            text("DELETE FROM sessions WHERE session_id=:sid AND user_id=:uid"),
            {"sid": session_id, "uid": user_id},
        )
    return {"ok": True}


__all__ = ["router"]
