from __future__ import annotations

from typing import Optional

from sqlalchemy import text

from db import ENGINE


def get_member_role(email: str) -> Optional[str]:
    """Return the member role for the given email if present."""
    with ENGINE.begin() as cx:
        row = cx.execute(
            text("SELECT role FROM project_members WHERE LOWER(email)=:em LIMIT 1"),
            {"em": (email or "").strip().lower()},
        ).fetchone()
    return row[0] if row else None


__all__ = ["get_member_role"]
