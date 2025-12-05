from __future__ import annotations

import re
from typing import Optional

from fastapi import APIRouter, Header, Query

from app.schemas.sessions import NewSessionOut
from app.services.sessions import (
    _resolve_ids,
    create_session,
    delete_session,
    end_session,
    session_messages,
    list_sessions,
)

router = APIRouter(tags=["sessions"])


@router.post("/sessions/new", response_model=NewSessionOut)
def sessions_new(x_user_id: Optional[str] = Header(default=None)) -> NewSessionOut:
    session_id = create_session(x_user_id)
    return NewSessionOut(session_id=session_id)


@router.get("/sessions")
def sessions_list(
    x_user_id: Optional[str] = Header(default=None),
    limit: int = 50,
    offset: int = 0,
) -> dict:
    user_id, _ = _resolve_ids(x_user_id, None)
    return {"items": list_sessions(user_id, limit, offset)}


@router.get("/sessions/{session_id}/messages")
def sessions_messages(
    session_id: str,
    x_user_id: Optional[str] = Header(default=None),
    limit: int = Query(default=100, ge=1, le=500),
) -> dict:
    user_id, _sid = _resolve_ids(x_user_id, session_id)
    max_limit = 500
    lim = max(1, min(limit, max_limit))

    rows = session_messages(session_id, user_id, lim)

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
    end_session(session_id, user_id)
    return {"ok": True}


@router.delete("/sessions/{session_id}")
def sessions_delete(session_id: str, x_user_id: Optional[str] = Header(default=None)) -> dict:
    user_id, _ = _resolve_ids(x_user_id, session_id)
    delete_session(session_id, user_id)
    return {"ok": True}


__all__ = ["router"]
