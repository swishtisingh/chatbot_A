from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException
from sqlalchemy import text

from app.auth import create_jwt
from app.db_users import upsert_user_return_id
from app.schemas.auth import AuthResponse, UserInfoIn, UserUpsertOutV2
from app.services.members import get_member_role
from db import ENGINE

router = APIRouter(tags=["auth"])


def _ensure_project_member(email: str | None, chat_user_id: int | str | None) -> None:
    """
    Guarantee that the given email shows up in project_members with a default role.
    """
    if not email:
        return
    email_norm = email.strip().lower()
    if not email_norm:
        return

    chat_user_id_str = str(chat_user_id) if chat_user_id is not None else None
    display_name = email_norm.split("@")[0] if "@" in email_norm else email_norm

    with ENGINE.begin() as cx:
        row = cx.execute(
            text(
                """
                SELECT id, chat_user_id
                FROM project_members
                WHERE LOWER(email)=:em
                LIMIT 1
                """
            ),
            {"em": email_norm},
        ).mappings().first()

        if row:
            if chat_user_id_str and not row.get("chat_user_id"):
                cx.execute(
                    text("UPDATE project_members SET chat_user_id = :uid WHERE id = :id"),
                    {"uid": chat_user_id_str, "id": row["id"]},
                )
            return

        cx.execute(
            text(
                """
                INSERT INTO project_members (name, email, role, is_active, added_by, added_utc, chat_user_id)
                VALUES (:name, :email, :role, 1, :added_by, UTC_TIMESTAMP(), :uid)
                ON DUPLICATE KEY UPDATE
                  role = VALUES(role),
                  is_active = COALESCE(project_members.is_active, VALUES(is_active)),
                  chat_user_id = COALESCE(project_members.chat_user_id, VALUES(chat_user_id)),
                  name = COALESCE(project_members.name, VALUES(name))
                """
            ),
            {
                "name": display_name,
                "email": email_norm,
                "role": "member",
                "added_by": chat_user_id_str,
                "uid": chat_user_id_str,
            },
        )


def _ensure_member_is_active(email: str | None) -> None:
    """Raise 403 if the member entry is inactive."""
    email_norm = (email or "").strip().lower()
    if not email_norm:
        return
    with ENGINE.begin() as cx:
        row = cx.execute(
            text(
                """
                SELECT is_active
                FROM project_members
                WHERE LOWER(email)=:em
                LIMIT 1
                """
            ),
            {"em": email_norm},
        ).mappings().first()
    if row and int(row.get("is_active") or 0) == 0:
        raise HTTPException(status_code=403, detail="member_inactive")


@router.post("/auth/callback", response_model=AuthResponse)
def auth_callback(ui: UserInfoIn) -> AuthResponse:
    email = ui.preferredUsername or (ui.email if (ui.email and "@" in ui.email) else None)
    auth_sub = ui.user
    if not (email or auth_sub):
        raise HTTPException(400, "Missing both email and auth_sub from userinfo")

    user_id = upsert_user_return_id(email=email, auth_sub=auth_sub)
    _ensure_project_member(email, user_id)
    _ensure_member_is_active(email)
    token = create_jwt(user_id=user_id, email=email, auth_sub=auth_sub)
    return AuthResponse(access_token=token, user_id=user_id, email=email)


@router.post("/auth/create_user", response_model=UserUpsertOutV2)
def upsert_user_from_userinfo(ui: UserInfoIn) -> UserUpsertOutV2:
    if not ui.email:
        raise HTTPException(status_code=400, detail="userinfo.email is required to map into users.user_id")

    user_pk = ui.email
    email_col = ui.preferredUsername
    auth_sub = ui.user

    role_val: Optional[str] = None
    active_val: Optional[int] = None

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

        _ensure_project_member(email_col, user_pk)
        _ensure_member_is_active(email_col)
        if email_col:
            role_val, active_val = get_member_role(email_col)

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
