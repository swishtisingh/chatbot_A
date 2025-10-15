
from typing import Optional
from mysql.connector import connect
import os

def _conn():
    return connect(
        host=os.getenv("DB_HOST"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASS"),
        database=os.getenv("DB_NAME"),
        autocommit=True
    )

def upsert_user_return_id(email: Optional[str], auth_sub: Optional[str]) -> int:
    """
    Insert new user (sets first_seen_utc=NOW(), last_seen_utc=NOW())
    or update existing (keeps first_seen_utc, updates last_seen_utc=NOW()).
    Requires UNIQUE(auth_sub) and/or UNIQUE(email).
    Returns numeric user_id.
    """
    sql = """
    INSERT INTO users (email, auth_sub, first_seen_utc, last_seen_utc)
    VALUES (%s, %s, NOW(), NOW())
    ON DUPLICATE KEY UPDATE
      email        = COALESCE(VALUES(email), email),
      auth_sub     = COALESCE(VALUES(auth_sub), auth_sub),
      last_seen_utc = NOW()
    """
    sel_by_sub   = "SELECT user_id FROM users WHERE auth_sub=%s"
    sel_by_email = "SELECT user_id FROM users WHERE email=%s"

    with _conn() as cn, cn.cursor() as cur:
        cur.execute(sql, (email, auth_sub))
        if auth_sub:
            cur.execute(sel_by_sub, (auth_sub,))
            row = cur.fetchone()
            if row: return int(row[0])
        if email:
            cur.execute(sel_by_email, (email,))
            row = cur.fetchone()
            if row: return int(row[0])
    raise RuntimeError("Could not resolve user_id after upsert")
