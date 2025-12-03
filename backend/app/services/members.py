from __future__ import annotations

import time
from typing import Optional, Tuple

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import DatabaseError

from app.core.database import ENGINE


def get_member_role(email: str) -> Tuple[Optional[str], Optional[int]]:
    """Return the member role and active flag for the given email if present."""
    with ENGINE.begin() as cx:
        row = cx.execute(
            text("SELECT role, is_active FROM project_members WHERE LOWER(email)=:em LIMIT 1"),
            {"em": (email or "").strip().lower()},
        ).mappings().first()
    if not row:
        return None, None
    role = row.get("role")
    is_active = row.get("is_active")
    return role, (int(is_active) if is_active is not None else None)


def ensure_project_member(email: str | None, chat_user_id: int | str | None) -> None:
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
    added_by_value = chat_user_id_str or "system"

    attempts = 3
    for attempt in range(attempts):
        try:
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
                        "role": "member",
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
                        "role": "member",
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


def ensure_member_is_active(email: str | None) -> None:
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


__all__ = ["get_member_role", "ensure_project_member", "ensure_member_is_active"]
