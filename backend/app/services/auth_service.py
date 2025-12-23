from __future__ import annotations

import logging, time
from typing import Optional
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import DatabaseError

from app.core.database import ENGINE
from app.services.db_users import upsert_user_return_id
from app.services.members import get_member_role
from app.schemas.auth import AuthResponse, UserInfoIn, UserUpsertOutV2

logger = logging.getLogger(__name__)


def _lookup_user_by_auth_sub(auth_sub: Optional[str]) -> Optional[dict]:
    if not auth_sub:
        return None
    with ENGINE.begin() as cx:
        row = cx.execute(
            text(
                """
                SELECT user_id, email
                FROM users
                WHERE auth_sub = :sub
                LIMIT 1
                """
            ),
            {"sub": auth_sub},
        ).mappings().first()
    return dict(row) if row else None


def _ensure_project_member(email: str | None, chat_user_id: int | str | None, *, role: str = "member") -> None:
    if not email:
        return
    email_norm = email.strip().lower()
    if not email_norm:
        return

    chat_user_id_str = str(chat_user_id) if chat_user_id is not None else None
    display_name = email_norm.split("@")[0] if "@" in email_norm else email_norm
    added_by_value = chat_user_id_str or "system"

    attempts = 3
    for attempt in range(attempts):
        try:
            # If this user_id already has a member row, keep that role and just refresh email/name.
            if chat_user_id_str:
                with ENGINE.begin() as cx:
                    existing_by_uid = cx.execute(
                        text(
                            """
                            SELECT id, email
                            FROM project_members
                            WHERE chat_user_id = :uid
                            LIMIT 1
                            """
                        ),
                        {"uid": chat_user_id_str},
                    ).mappings().first()
                    if existing_by_uid:
                        if existing_by_uid.get("email", "").strip().lower() != email_norm:
                            try:
                                cx.execute(
                                    text(
                                        """
                                        UPDATE project_members
                                        SET email = :email, name = COALESCE(name, :name)
                                        WHERE id = :pid
                                        """
                                    ),
                                    {"email": email_norm, "name": display_name, "pid": existing_by_uid["id"]},
                                )
                            except DatabaseError as exc:
                                # If email conflicts with another row, keep existing email/role.
                                msg = str(exc).lower()
                                if "duplicate" not in msg and "unique" not in msg:
                                    raise
                        return
            with ENGINE.begin() as cx:
                cx.execute(
                    text(
                        """
                        INSERT INTO project_members (name, email, role, is_active, added_by, added_utc, chat_user_id)
                        SELECT :name, :email, :role, 1, :added_by, UTC_TIMESTAMP(), :uid
                        WHERE NOT EXISTS (
                            SELECT 1 FROM project_members WHERE LOWER(email)=:email
                        )
                        """
                    ),
                    {
                        "name": display_name,
                        "email": email_norm,
                        "role": role or "member",
                        "added_by": added_by_value,
                        "uid": chat_user_id_str,
                    },
                )
                cx.execute(
                    text(
                        """
                        UPDATE project_members
                        SET role = CASE
                            WHEN project_members.role IS NULL OR project_members.role = ''
                            THEN :role
                            ELSE project_members.role
                            END,
                        chat_user_id = COALESCE(project_members.chat_user_id, :uid),
                        name = COALESCE(project_members.name, :name)
                        WHERE LOWER(email)=:email
                        """
                    ),
                    {
                        "role": role or "member",
                        "uid": chat_user_id_str,
                        "name": display_name,
                        "email": email_norm,
                    },
                )
            return
        except DatabaseError as exc:
            msg = str(exc).lower()
            if "lock wait timeout exceeded" in msg and attempt < attempts - 1:
                time.sleep(0.5)
                continue
            raise


def _ensure_member_is_active(email: str | None) -> None:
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


def handle_auth_callback(ui: UserInfoIn) -> AuthResponse:
    email = ui.preferredUsername or (ui.email if (ui.email and "@" in ui.email) else None)
    auth_sub = ui.user
    if not (email or auth_sub):
        raise HTTPException(400, "Missing both email and auth_sub from userinfo")

    email_norm = email.strip().lower() if email else None
    existing = _lookup_user_by_auth_sub(auth_sub)
    user_id = None
    prior_role: Optional[str] = None

    if existing:
        user_id = existing.get("user_id")
        try:
            prior_role, _ = get_member_role(existing.get("email"))
        except Exception:
            prior_role = None
        if email_norm and email_norm != (existing.get("email") or "").strip().lower():
            with ENGINE.begin() as cx:
                cx.execute(
                    text(
                        """
                        UPDATE users
                        SET email = :email, last_seen_utc = UTC_TIMESTAMP()
                        WHERE auth_sub = :sub
                        """
                    ),
                    {"email": email_norm, "sub": auth_sub},
        )
    else:
        user_id = upsert_user_return_id(email=email_norm, auth_sub=auth_sub)

    _ensure_project_member(email, user_id, role=prior_role or "member")
    _ensure_member_is_active(email)
    return AuthResponse(access_token="", user_id=user_id, email=email)


def handle_user_upsert(ui: UserInfoIn) -> UserUpsertOutV2:
    primary_email = (ui.preferredUsername or ui.email or "").strip().lower()
    user_pk = (ui.email or primary_email or "").strip().lower()
    if not primary_email or not user_pk:
        raise HTTPException(status_code=400, detail="userinfo payload missing email/preferredUsername")

    email_col = primary_email
    auth_sub = ui.user

    role_val: Optional[str] = None
    active_val: Optional[int] = None
    prior_role: Optional[str] = None

    try:
        existing = _lookup_user_by_auth_sub(auth_sub)
        if existing:
            user_pk = existing.get("user_id") or user_pk
            try:
                prior_role, _ = get_member_role(existing.get("email"))
            except Exception:
                prior_role = None
            if email_col and email_col != (existing.get("email") or "").strip().lower():
                with ENGINE.begin() as cx:
                    cx.execute(
                        text(
                            """
                            UPDATE users
                            SET email = :email, last_seen_utc = UTC_TIMESTAMP()
                            WHERE auth_sub = :sub
                            """
                        ),
                        {"email": email_col, "sub": auth_sub},
                    )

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

            _ensure_project_member(email_col, user_pk, role=prior_role or "member")
            _ensure_member_is_active(email_col)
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


__all__ = ["handle_auth_callback", "handle_user_upsert"]
