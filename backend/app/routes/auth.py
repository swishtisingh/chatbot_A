from __future__ import annotations

from fastapi import APIRouter, HTTPException
from sqlalchemy import text

from app.auth import create_jwt
from app.db_users import upsert_user_return_id
from app.schemas.auth import AuthResponse, UserInfoIn, UserUpsertOutV2
from app.services.members import get_member_role
from db import ENGINE

router = APIRouter(tags=["auth"])


@router.post("/auth/callback", response_model=AuthResponse)
def auth_callback(ui: UserInfoIn) -> AuthResponse:
    email = ui.preferredUsername or (ui.email if (ui.email and "@" in ui.email) else None)
    auth_sub = ui.user
    if not (email or auth_sub):
        raise HTTPException(400, "Missing both email and auth_sub from userinfo")

    user_id = upsert_user_return_id(email=email, auth_sub=auth_sub)
    token = create_jwt(user_id=user_id, email=email, auth_sub=auth_sub)
    return AuthResponse(access_token=token, user_id=user_id, email=email)


@router.post("/auth/create_user", response_model=UserUpsertOutV2)
def upsert_user_from_userinfo(ui: UserInfoIn) -> UserUpsertOutV2:
    if not ui.email:
        raise HTTPException(status_code=400, detail="userinfo.email is required to map into users.user_id")

    user_pk = ui.email
    email_col = ui.preferredUsername
    auth_sub = ui.user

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

        role_val = None
        if email_col:
            role_val = get_member_role(email_col)

    return UserUpsertOutV2(
        ok=True,
        user_id=user_pk,
        email=email_col,
        auth_sub=auth_sub,
        created=created,
        role=role_val,
    )


__all__ = ["router"]
