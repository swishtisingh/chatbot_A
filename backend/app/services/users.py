from __future__ import annotations

from typing import Optional

from sqlalchemy import text

from app.core.database import ENGINE


def upsert_user_return_id(email: Optional[str], auth_sub: Optional[str]) -> int:
    """
    Insert new user (sets first_seen_utc=UTC now, last_seen_utc=UTC now) or update existing.
    Looks up the resulting user_id by auth_sub first, then email.
    """
    sql = text(
        """
        INSERT INTO users (email, auth_sub, first_seen_utc, last_seen_utc)
        VALUES (:email, :auth_sub, UTC_TIMESTAMP(), UTC_TIMESTAMP())
        ON DUPLICATE KEY UPDATE
            email = COALESCE(VALUES(email), email),
            auth_sub = COALESCE(VALUES(auth_sub), auth_sub),
            last_seen_utc = UTC_TIMESTAMP()
        """
    )
    sel_by_sub = text("SELECT user_id FROM users WHERE auth_sub = :auth_sub LIMIT 1")
    sel_by_email = text("SELECT user_id FROM users WHERE email = :email LIMIT 1")

    with ENGINE.begin() as conn:
        conn.execute(sql, {"email": email, "auth_sub": auth_sub})

        if auth_sub:
            row = conn.execute(sel_by_sub, {"auth_sub": auth_sub}).scalar()
            if row is not None:
                return int(row)

        if email:
            row = conn.execute(sel_by_email, {"email": email}).scalar()
            if row is not None:
                return int(row)

    raise RuntimeError("Could not resolve user_id after upsert")


__all__ = ["upsert_user_return_id"]
