from __future__ import annotations

from typing import Optional
from datetime import date, datetime, timedelta
from fastapi import APIRouter, Depends, Query

from app.services.admin_service import admin_guard, resolve_user_id
from app.services.user_manage import get_filtered_chats_, get_paginated_all_chats, list_all_messages_

router = APIRouter(tags=["admin"])


@router.get("/admin/allchats")
def get_all_chats(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    user_id: str | None = Query(None, description="User email ID"),
    from_date: date | None = Query(None, description="YYYY-MM-DD (inclusive)"),
    to_date: date | None = Query(None, description="YYYY-MM-DD (inclusive)"),
    lang: str | None = Query(None, description="en | ja | all"),
    _: str = Depends(admin_guard),
):
    from_dt = datetime.combine(from_date, datetime.min.time()) if from_date else None
    to_dt = datetime.combine((to_date + timedelta(days=1)), datetime.min.time()) if to_date else None

    canon_uid: str | None = None
    if user_id:
        canon_uid = resolve_user_id(user_id)
        if not canon_uid:
            return {
                "page": page,
                "page_size": page_size,
                "total_pages": 0,
                "total_sessions": 0,
                "data": [],
            }

    return get_paginated_all_chats(
        page=page,
        page_size=page_size,
        from_dt=from_dt,
        to_dt=to_dt,
        user_id=canon_uid,
        lang=lang,
    )


@router.get("/admin/chats/filter")
def get_filtered_chats(
    chat_id: str | None = Query(None, description="Optional session_id to filter a single chat"),
    from_date: date = Query(..., description="YYYY-MM-DD (inclusive)"),
    to_date: date = Query(..., description="YYYY-MM-DD (inclusive)"),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    _: str = Depends(admin_guard),
):
    from_dt = datetime.combine(from_date, datetime.min.time())
    to_dt = datetime.combine(to_date + timedelta(days=1), datetime.min.time())

    return get_filtered_chats_(chat_id, to_dt, from_dt, page=page, page_size=page_size)


@router.get("/admin/get_all_messages")
def list_all_messages(
    chat_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=200),
    status: str = Query("all", description="all | success | failed"),
    _: str = Depends(admin_guard),
):
    st = (status or "all").strip().lower()
    if st not in ("all", "success", "failed"):
        st = "all"
    return list_all_messages_(str(chat_id), page=page, page_size=page_size, status=st)


__all__ = ["router"]
