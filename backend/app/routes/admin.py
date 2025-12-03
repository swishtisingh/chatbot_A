from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Header, Query, Response

from app.schemas.admin import MemberIn, MemberStatusIn, MemberRoleIn, UserStatusFilter
from app.services import admin as admin_service
from app.services.admin import admin_guard, super_guard
from app.services.insights import Granularity

router = APIRouter(tags=["admin"])


@router.get("/admin/members")
def admin_members_list(
    _: str = Depends(admin_guard),
    only_active: int = Query(0, ge=0, le=1),
    role: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None, max_length=80),
    status: Optional[int] = Query(default=None, ge=0, le=1),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    sort: str = Query("added_utc"),
    order: str = Query("desc"),
):
    return admin_service.list_members(
        only_active=only_active,
        role=role,
        q=q,
        status=status,
        limit=limit,
        offset=offset,
        sort=sort,
        order=order,
    )


@router.post("/admin/members", status_code=201)
def admin_members_add(body: MemberIn, x_admin_email: Optional[str] = Header(default=None)):
    return admin_service.add_member(body, x_admin_email)


@router.put("/admin/members/{member_id}/status")
def admin_members_set_status(
    member_id: int,
    body: MemberStatusIn,
    caller_email: str = Depends(super_guard),
):
    return admin_service.set_member_status(member_id, body, caller_email)


@router.get("/insights/summary")
def insights_summary(
    view: Granularity = "weekly",
    year: Optional[int] = None,
    month: Optional[int] = None,
    week: Optional[int] = None,
    lang: Optional[str] = Query(None, description="language filter: en | ja"),
    active_window_seconds: int = 120,
    download: Optional[str] = Query(None, description="top = export Top Queries as Excel"),
    _: str = Depends(admin_guard),
):
    return admin_service.get_insights_summary(
        view=view,
        year=year,
        month=month,
        week=week,
        lang=lang,
        active_window_seconds=active_window_seconds,
        download=download,
    )


@router.get("/admin/users")
def users_list(
    status: UserStatusFilter = "all",
    sort: str = "name_asc",
    limit: int = 20,
    offset: int = 0,
    q: Optional[str] = None,
    export: int = 0,
    lang: str = "en",
    _: str = Depends(admin_guard),
):
    return admin_service.list_users(
        status=status,
        sort=sort,
        limit=limit,
        offset=offset,
        q=q,
        export=export,
        lang=lang,
    )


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
    return admin_service.get_all_chats(
        page=page,
        page_size=page_size,
        user_id=user_id,
        from_date=from_date,
        to_date=to_date,
        lang=lang,
    )


@router.get("/admin/export_sessions")
async def export_sessions_to_csv(
    user_id: str | None = Query(None, description="User email ID"),
    lang: str | None = Query(None, description="en | ja | all"),
    from_date: date | None = Query(None, description="YYYY-MM-DD (inclusive)"),
    to_date: date | None = Query(None, description="YYYY-MM-DD (inclusive)"),
    _: str = Depends(admin_guard),
):
    payload = admin_service.export_sessions(
        user_id=user_id,
        lang=lang,
        from_date=from_date,
        to_date=to_date,
    )
    return Response(
        content=payload["content"],
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{payload["filename"]}"'},
    )


@router.get("/admin/export_messages")
async def export_messages_to_csv(session_id: str, lang: str | None = Query(None, description="en | ja"), _: str = Depends(admin_guard)):
    payload = admin_service.export_messages(session_id, lang=lang)
    return Response(
        content=payload["content"],
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{payload["filename"]}"'},
    )


@router.get("/admin/export_top_queries")
def export_top_queries_excel(
    view: Granularity = "weekly",
    year: int | None = None,
    month: int | None = None,
    week: int | None = None,
    lang: str | None = Query(None, description="en | ja"),
    limit: int = Query(50, ge=1, le=500),
    active_window_seconds: int = Query(120, ge=5, le=3600),
    _: str = Depends(admin_guard),
):
    return admin_service.export_top_queries(
        view=view,
        year=year,
        month=month,
        week=week,
        lang=lang,
        limit=limit,
        active_window_seconds=active_window_seconds,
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
    return admin_service.filtered_chats(
        chat_id=chat_id,
        from_date=from_date,
        to_date=to_date,
        page=page,
        page_size=page_size,
    )


@router.put("/admin/members/{member_id}/role")
def admin_members_set_role(
    member_id: int,
    body: MemberRoleIn,
    caller_email: str = Depends(super_guard),
):
    return admin_service.set_member_role(
        member_id=member_id,
        body=body,
        caller_email=caller_email,
    )


@router.get("/admin/get_all_messages")
def list_all_messages(
    chat_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=200),
    status: str = Query("all", description="all | success | failed"),
    _: str = Depends(admin_guard),
):
    return admin_service.list_all_messages(
        session_id=str(chat_id),
        page=page,
        page_size=page_size,
        status=status,
    )


__all__ = ["router", "admin_guard", "super_guard"]
