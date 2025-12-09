from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, Query

from app.schemas.admin import UserStatusFilter
from app.services.admin_service import admin_guard, list_users

router = APIRouter(tags=["admin"])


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
    return list_users(status, sort, limit, offset, q, export, lang)


__all__ = ["router"]
