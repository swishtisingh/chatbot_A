from __future__ import annotations

import logging

from typing import Optional

from fastapi import APIRouter, HTTPException
from sqlalchemy import text

from app.core.database import ENGINE
from app.schemas.auth import AuthResponse, UserInfoIn, UserUpsertOutV2
from app.services.members import (
    ensure_member_is_active,
    ensure_project_member,
    get_member_role,
)
from app.services.users import upsert_user_return_id

router = APIRouter(tags=["auth"])
logger = logging.getLogger(__name__)


@router.post("/auth/callback", response_model=AuthResponse)
def auth_callback(ui: UserInfoIn) -> AuthResponse:
    email = ui.preferredUsername or (ui.email if (ui.email and "@" in ui.email) else None)
    auth_sub = ui.user
    if not (email or auth_sub):
        raise HTTPException(400, "Missing both email and auth_sub from userinfo")

    user_id = upsert_user_return_id(email=email, auth_sub=auth_sub)
    ensure_project_member(email, user_id)
    ensure_member_is_active(email)
    return AuthResponse(access_token="", user_id=user_id, email=email)


@router.post("/auth/create_user", response_model=UserUpsertOutV2)
def upsert_user_from_userinfo(ui: UserInfoIn) -> UserUpsertOutV2:
    primary_email = (ui.preferredUsername or ui.email or "").strip().lower()
    user_pk = (ui.email or primary_email or "").strip().lower()
    if not primary_email or not user_pk:
        raise HTTPException(status_code=400, detail="userinfo payload missing email/preferredUsername")

    email_col = primary_email
    auth_sub = ui.user

    role_val: Optional[str] = None
    active_val: Optional[int] = None

    try:
        with ENGINE.begin() as cx:
            res = cx.execute(
                text(
                    """
                    INSERT INTO users (user_id, email, auth_sub, first_seen_utc, last_seen_utc)
                    VALUES (:uid, :email, :sub, UTC_TIMESTAMP(), UTC_TIMESTAMP())
                    ON DUPLICATE KEY UPDATE
                    email = VALUES(email),
                    auth_sub = COALESCE(VALUES(auth_sub), auth_sub),
                    last_seen_utc = UTC_TIMESTAMP()
                    """
                ),
                {"uid": user_pk, "email": email_col, "sub": auth_sub},
            )
            created = res.rowcount == 1

            ensure_project_member(email_col, user_pk)
            ensure_member_is_active(email_col)
            role_val, active_val = get_member_role(email_col)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to create user for email=%s user_id=%s", email_col, user_pk)
        raise HTTPException(status_code=500, detail="could_not_create_user") from exc

    return UserUpsertOutV2(
        ok=True,
        user_id=user_pk,
        email=email_col,
        auth_sub=auth_sub,
        created=created,
        role=role_val,
        active=active_val,
    )


__all__ = ["router"]
