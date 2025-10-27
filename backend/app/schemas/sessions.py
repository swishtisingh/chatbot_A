from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel


class SessionItem(BaseModel):
    session_id: str
    title: str
    lang: Optional[str] = None
    updated_at: str
    message_count: int
    last_message_preview: str


class HistoryResponse(BaseModel):
    items: List[SessionItem]
    total: int


class NewSessionOut(BaseModel):
    session_id: str


__all__ = ["HistoryResponse", "NewSessionOut", "SessionItem"]
