from __future__ import annotations

from typing import Optional, Tuple

from sqlalchemy import text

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


__all__ = ["get_member_role"]
