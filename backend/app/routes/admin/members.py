from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query

from app.schemas.admin import MemberIn, MemberStatusIn, MemberRoleIn, Role
from app.services.admin_service import admin_guard, super_guard, add_member, list_members, set_member_status, set_member_role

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
    return list_members(only_active, role, q, status, limit, offset, sort, order)


@router.post("/admin/members", status_code=201)
def admin_members_add(body: MemberIn, x_admin_email: Optional[str] = Header(default=None)):
    return add_member(body, x_admin_email)


@router.put("/admin/members/{member_id}/status")
def admin_members_set_status(
    member_id: int,
    body: MemberStatusIn,
    caller_email: str = Depends(super_guard),
):
    return set_member_status(member_id, int(body.is_active), caller_email)


@router.put("/admin/members/{member_id}/role")
def admin_members_set_role(
    member_id: int,
    body: MemberRoleIn,
    caller_email: str = Depends(super_guard),
):
    new_role = body.role.value
    return set_member_role(member_id, new_role, caller_email)


__all__ = ["router"]
