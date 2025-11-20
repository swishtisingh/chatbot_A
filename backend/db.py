# db.py
import os
from pathlib import Path
from sqlalchemy import create_engine, text
import re
from sqlalchemy.engine import URL
from dotenv import load_dotenv


# --- Load .env from this folder (CWD independent) ---
ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(ENV_PATH, override=True) 

def _mask(s: str, keep: int = 3) -> str:
    if not s:
        return ""
    return (s[:keep] + "..." + s[-keep:]) if len(s) > keep * 2 else "***"

# ---- ENV variables ----
HOST = os.getenv("MYSQL_HOST")
PORT = int(os.getenv("MYSQL_PORT", "3306"))
USER = os.getenv("MYSQL_USER")      
PASS = os.getenv("MYSQL_PASS")      
DB   = os.getenv("MYSQL_DB")        


# ---- Debug (mask) ----
if os.getenv("DB_LOG_DEBUG", "0") == "1":
    print(f"[DB] HOST={HOST}  USER={USER}  DB={DB}")


# ---- Engine (safe encoding for @ / #) ----
# ---- Engine (safe encoding for @ / #) ----
# Try full DSN from env first (optional). Example:
# DATABASE_URL = "mysql+mysqlconnector://USER:PASS@HOST:PORT/DBNAME"
DB_URL_ENV = (os.getenv("DATABASE_URL") or "").strip()

if DB_URL_ENV:
    # normalize if someone used mysql://
    if DB_URL_ENV.startswith("mysql://"):
        DB_URL_ENV = DB_URL_ENV.replace("mysql://", "mysql+mysqlconnector://", 1)

    ENGINE = create_engine(
        DB_URL_ENV,
        pool_size=10,
        max_overflow=20,
        pool_timeout=5,
        pool_recycle=3600,
        #pool_pre_ping=True,
        pool_use_lifo=True,
        isolation_level="READ COMMITTED",
        future=True,
    )
else:
    # Build URL from parts you already loaded (safest for special chars in user/pass)
    url = URL.create(
        drivername="mysql+mysqlconnector",
        username=USER,
        password=PASS,
        host=HOST,
        port=PORT,
        database=DB,
    )

    ENGINE = create_engine(
        url,
        pool_size=10,        
        max_overflow=10,    
        pool_timeout=5,      
        pool_recycle=3600,   
        #pool_pre_ping=True,
        pool_use_lifo=True,
        isolation_level="READ COMMITTED",
        future=True,
    )

engine = ENGINE


# ---- Helpers ----

def _not_in_clause_for_text(col_sql: str, values: tuple[str, ...], param_prefix: str = "ig"):
    """
    Build a safe NOT IN clause with individual placeholders.
    Example:
      col_sql = "LOWER(TRIM(m2.message_text))"
      values  = ("show category","show categories",...)
    Returns: ("LOWER(TRIM(m2.message_text)) NOT IN (:ig0,:ig1,...)", {"ig0": "...", ...})
    """
    names = []
    params = {}
    for i, v in enumerate(values):
        key = f"{param_prefix}{i}"
        names.append(f":{key}")
        params[key] = (v or "").strip().lower()
    clause = f"{col_sql} NOT IN ({', '.join(names)})" if names else "1=1"
    return clause, params


def ensure_user(user_id: str):
    with ENGINE.begin() as cx:
        cx.execute(text("""
            INSERT INTO users (user_id, first_seen_utc, last_seen_utc)
            VALUES (:u, UTC_TIMESTAMP(), UTC_TIMESTAMP())
            ON DUPLICATE KEY UPDATE last_seen_utc = UTC_TIMESTAMP()
        """), {"u": user_id})

def ensure_session(session_id: str, user_id: str):
    with ENGINE.begin() as cx:
        cx.execute(text("""
            INSERT IGNORE INTO sessions (session_id, user_id, started_utc)
            VALUES (:s, :u, UTC_TIMESTAMP())
        """), {"s": session_id, "u": user_id})


def insert_message(
    session_id,
    user_id,
    role,
    text_msg=None,              # backward-compat: old callers
    message_text=None,          # preferred explicit arg
    *,
    answer_source=None,
    confidence=None,
    is_failed=False,
    message_html=None,
    message_format="html",
):
    """
    Insert into messages:
      - message_text (required)  -> plain snapshot
      - message_html (optional)  -> exact HTML
      - message_format (optional, default 'html')
      - answer_source, confidence, is_failed (optional)
    """

    # resolve message_text
    if message_text is None:
        message_text = text_msg
    if message_text is None:
        raise ValueError("insert_message(): message_text is required (pass message_text=... or text_msg=...).")

    # build dynamic column map
    cols = {
        "session_id":   session_id,
        "user_id":      user_id,
        "role":         role,
        "message_text": message_text,
        "is_failed":    1 if is_failed else 0,
    }
    if message_html is not None:
        cols["message_html"] = message_html
    if message_format is not None:
        cols["message_format"] = message_format
    if answer_source is not None:
        cols["answer_source"] = answer_source
    if confidence is not None:
        try:
            cols["confidence"] = float(confidence)
        except Exception:
            cols["confidence"] = None

    col_names = ", ".join(cols.keys())
    val_names = ", ".join(":" + k for k in cols.keys())
    sql = text(f"INSERT INTO messages ({col_names}) VALUES ({val_names})")

    # use the module-level SQLAlchemy engine
    with ENGINE.begin() as conn:   # or: with engine.begin() if you added the alias
        result = conn.execute(sql, cols)

        # robust last-insert-id
        msg_id = None
        try:
            msg_id = getattr(result, "lastrowid", None)
        except Exception:
            msg_id = None
        if msg_id is None:
            try:
                pk = getattr(result, "inserted_primary_key", None)
                if pk and len(pk):
                    msg_id = pk[0]
            except Exception:
                msg_id = None
        if msg_id is None:
            try:
                rid = conn.execute(text("SELECT LAST_INSERT_ID() AS id"))
                msg_id = rid.scalar_one()
            except Exception:
                msg_id = None

    return msg_id


def insert_feedback(message_id: int, user_id: str, rating: int, comments: str | None):
    with ENGINE.begin() as cx:
        # 1) session_id of the rated message
        sid = cx.execute(
            text("SELECT session_id FROM messages WHERE id = :mid"),
            {"mid": message_id}
        ).scalar()

        if not sid:
            raise ValueError(f"message_id {message_id} not found for feedback insert")

        existing = cx.execute(
            text(
                """
                SELECT id
                FROM feedback
                WHERE message_id = :mid
                ORDER BY created_utc DESC
                LIMIT 1
                """
            ),
            {"mid": message_id},
        ).scalar()

        # 2) insert feedback with session_id
        if existing:
            cx.execute(
                text(
                    """
                    UPDATE feedback
                    SET rating = :r,
                        comments = :c,
                        user_id = :uid,
                        session_id = :sid,
                        created_utc = UTC_TIMESTAMP()
                    WHERE id = :fid
                    """
                ),
                {
                    "r": rating,
                    "c": comments,
                    "uid": user_id,
                    "sid": sid,
                    "fid": existing,
                },
            )
        else:
            cx.execute(text("""
                INSERT INTO feedback (message_id, user_id, rating, comments, session_id, created_utc)
                VALUES (:mid, :uid, :r, :c, :sid, UTC_TIMESTAMP())
            """), {
                "mid": message_id,
                "uid": user_id,
                "r": rating,
                "c": comments,
                "sid": sid
            })


def update_session_activity(session_id: str):
    """Mark session as active now (UTC)."""
    with ENGINE.begin() as conn:
        conn.execute(
            text("UPDATE sessions SET last_activity_at = UTC_TIMESTAMP(), updated_at = UTC_TIMESTAMP() WHERE session_id = :sid"),
            {"sid": session_id}
        )

def set_session_title(session_id: str, title: str | None):
    if not title:
        return
    with ENGINE.begin() as conn:
        conn.execute(
            text("UPDATE sessions SET title = :t, updated_at = UTC_TIMESTAMP() WHERE session_id = :sid"),
            {"t": title[:160], "sid": session_id}
        )

def ensure_title_from_first_user_msg(session_id: str):
    """
    If a session has no meaningful title, set it from the first *meaningful* user message.
    Also replaces boilerplate titles (e.g., 'show category') with a better one.
    """
    IGNORE_PHRASES = (
        "show category",
        "show categories",
        "show me categories",
        "categories",
        "category",
    )

    notin_clause, ig_params = _not_in_clause_for_text(
        "LOWER(TRIM(m.message_text))", IGNORE_PHRASES, "ig"
    )

    with ENGINE.begin() as cx:
        cur_title = cx.execute(
            text("SELECT title FROM sessions WHERE session_id=:sid"),
            {"sid": session_id},
        ).scalar()

        cur_title_s = (str(cur_title) if cur_title is not None else "").strip().lower()
        title_is_bad = (cur_title_s in [p.lower() for p in IGNORE_PHRASES]) or (cur_title_s == "")

        if not title_is_bad:
            return  # already has a meaningful title

        # find first meaningful user message
        sql = f"""
            SELECT m.message_text
            FROM messages m
            WHERE m.session_id = :sid
              AND m.role       = 'user'
              AND TRIM(m.message_text) <> ''
              AND {notin_clause}
            ORDER BY m.id ASC
            LIMIT 1
        """
        first_q = cx.execute(
            text(sql),
            {"sid": session_id, **ig_params}
        ).scalar()

        title = (first_q or "").strip() or "New chat"
        if len(title) > 120:
            title = title[:117] + "..."

        cx.execute(
            text("""
                UPDATE sessions
                SET title = :t
                WHERE session_id = :sid
            """),
            {"t": title, "sid": session_id},
        )

def update_session_lang(session_id: str, lang: str | None):
    if not lang:
        return
    with ENGINE.begin() as conn:
        conn.execute(
            text("UPDATE sessions SET lang = :l, updated_at = UTC_TIMESTAMP() WHERE session_id = :sid AND (lang IS NULL OR lang = '')"),
            {"l": lang, "sid": session_id}
        )

def list_recent_sessions(user_id: str, limit: int = 100, offset: int = 0) -> list[dict]:
    """
    Return recent sessions for a user.

    Title precedence (read-time override):
      1) If explicit sessions.title exists AND is NOT in ignore list => use it
      2) Else use first *meaningful* user message (skip boilerplate)
      3) Else "New chat"

    NOTE: DB has created_at / updated_at / last_activity_at (no updated_utc).
          We expose a compatible alias: updated_utc := COALESCE(last_activity_at, updated_at, created_at)
    """
    IGNORE_PHRASES = (
        "show category",
        "show categories",
        "show me categories",
        "categories",
        "category",
    )

    # build a NOT IN clause with dynamic placeholders
    # requires helper _not_in_clause_for_text(...) added earlier
    notin_clause, ig_params = _not_in_clause_for_text(
        "LOWER(TRIM(m2.message_text))", IGNORE_PHRASES, "ig"
    )

    # choose the best "updated" timestamp the table actually has
    updated_expr = "COALESCE(s.last_activity_at, s.updated_at, s.created_at)"

    with ENGINE.begin() as cx:
        sql = f"""
            SELECT
              s.session_id,
              s.title,
              {updated_expr} AS updated_utc,
              (
                SELECT m2.message_text
                FROM messages m2
                WHERE m2.session_id = s.session_id
                  AND m2.user_id    = :uid
                  AND m2.role       = 'user'
                  AND TRIM(m2.message_text) <> ''
                  AND {notin_clause}
                ORDER BY m2.id ASC
                LIMIT 1
              ) AS first_user_message
            FROM sessions s
            WHERE s.user_id = :uid
            ORDER BY updated_utc DESC
            LIMIT :lim OFFSET :off
        """
        rows = cx.execute(
            text(sql),
            {"uid": user_id, "lim": limit, "off": offset, **ig_params},
        ).mappings().all()

    items: list[dict] = []
    ignore_set = {p.lower() for p in IGNORE_PHRASES}

    for r in rows:
        raw_title = (r["title"] or "").strip()
        first_msg = (r["first_user_message"] or "").strip()

        # Ignore boilerplate titles too
        raw_title_lower = raw_title.lower()
        if raw_title and raw_title_lower not in ignore_set:
            title = raw_title
        elif first_msg:
            title = first_msg
        else:
            # No meaningful content yet -> skip showing this session in history
            continue

        if len(title) > 120:
            title = title[:117] + "..."

        upd = r["updated_utc"]
        upd_s = upd.isoformat() + "Z" if hasattr(upd, "isoformat") else (str(upd) if upd is not None else None)

        items.append({
            "session_id": r["session_id"],
            "title": title,
            "updated_utc": upd_s,
        })
    return items
