from __future__ import annotations

import logging, time

from typing import Optional
from fastapi import APIRouter
from app.schemas.auth import AuthResponse, UserInfoIn, UserUpsertOutV2
from app.services.auth_service import handle_auth_callback, handle_user_upsert

router = APIRouter(tags=["auth"])
logger = logging.getLogger(__name__)


@router.post("/auth/callback", response_model=AuthResponse)
def auth_callback(ui: UserInfoIn) -> AuthResponse:
    return handle_auth_callback(ui)


@router.post("/auth/create_user", response_model=UserUpsertOutV2)
def upsert_user_from_userinfo(ui: UserInfoIn) -> UserUpsertOutV2:
    return handle_user_upsert(ui)


__all__ = ["router"]
