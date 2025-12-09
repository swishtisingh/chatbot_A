from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Header, Query

from app.schemas.sessions import NewSessionOut
from app.services.sessions_service import (
    new_session,
    list_sessions,
    list_messages,
    end_session,
    delete_session,
)

router = APIRouter(tags=["sessions"])


@router.post("/sessions/new", response_model=NewSessionOut)
def sessions_new(x_user_id: Optional[str] = Header(default=None)) -> NewSessionOut:
    user_id, session_id = new_session(x_user_id)
    return NewSessionOut(session_id=session_id)


@router.get("/sessions")
def sessions_list(
    x_user_id: Optional[str] = Header(default=None),
    limit: int = 50,
    offset: int = 0,
) -> dict:
    return list_sessions(x_user_id, limit, offset)


@router.get("/sessions/{session_id}/messages")
def sessions_messages(
    session_id: str,
    x_user_id: Optional[str] = Header(default=None),
    limit: int = Query(default=100, ge=1, le=500),
) -> dict:
    return list_messages(session_id, x_user_id, limit)


@router.post("/sessions/{session_id}/end")
def sessions_end(session_id: str, x_user_id: Optional[str] = Header(default=None)) -> dict:
    return end_session(session_id, x_user_id)


@router.delete("/sessions/{session_id}")
def sessions_delete(session_id: str, x_user_id: Optional[str] = Header(default=None)) -> dict:
    return delete_session(session_id, x_user_id)


__all__ = ["router"]
