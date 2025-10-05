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
USER = os.getenv("MYSQL_USER")      # e.g. hrchatbotdev@amq-jpeast-genai-hrchatbot-dev-mysql
PASS = os.getenv("MYSQL_PASS")      # e.g. Password#123!
DB   = os.getenv("MYSQL_DB")        # e.g. hrchatbot


# ---- Debug (mask) ----
print(f"[DB] HOST={HOST}  USER={USER}  DB={DB}")

# ---- Engine (safe encoding for @ / #) ----
url = URL.create(
    drivername="mysql+mysqlconnector",
    username=USER,
    password=PASS,
    host=HOST,
    port=PORT,
    database=DB,
)
ENGINE = create_engine(url, pool_pre_ping=True)
engine = ENGINE

# ---- Helpers ----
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

from sqlalchemy import text

from sqlalchemy import text  # make sure this import exists at top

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
        cx.execute(text("""
            INSERT INTO feedback (message_id, user_id, rating, comments, created_utc)
            VALUES (:mid, :uid, :r, :c, UTC_TIMESTAMP())
        """), {"mid": message_id, "uid": user_id, "r": rating, "c": comments})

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
    """If title is NULL/empty, set from the first user message of this session."""
    with ENGINE.begin() as conn:
        row = conn.execute(text("""
            SELECT s.title,
                   (SELECT m.message_text
                      FROM messages m
                     WHERE m.session_id = s.session_id
                       AND m.user_id    = s.user_id
                       AND m.role       = 'user'
                     ORDER BY m.id ASC
                     LIMIT 1) AS first_user
            FROM sessions s
            WHERE s.session_id = :sid
        """), {"sid": session_id}).fetchone()
        if not row:
            return
        current_title = row[0]
        first_user = row[1] or ""
        if current_title and current_title.strip():
            return
        title = " ".join(first_user.split())[:80] or "New chat"
        conn.execute(text("UPDATE sessions SET title=:t, updated_at=UTC_TIMESTAMP() WHERE session_id=:sid"),
                     {"t": title, "sid": session_id})

def update_session_lang(session_id: str, lang: str | None):
    if not lang:
        return
    with ENGINE.begin() as conn:
        conn.execute(
            text("UPDATE sessions SET lang = :l, updated_at = UTC_TIMESTAMP() WHERE session_id = :sid AND (lang IS NULL OR lang = '')"),
            {"l": lang, "sid": session_id}
        )

def list_recent_sessions(user_id: str, limit: int = 30, offset: int = 0):
    """
    Sidebar 'Recents' summary using your actual columns:
      sessions.session_id/title/lang/created_at/updated_at/last_activity_at
      messages.id/message_text/role/session_id/user_id
    """
    sql = text("""
      SELECT
        s.session_id AS session_id,
        s.title      AS title,
        s.lang       AS lang,
        COALESCE(s.last_activity_at, s.updated_at, s.created_at, s.started_utc) AS updated_at,
        (SELECT COUNT(*) FROM messages m3
          WHERE m3.session_id = s.session_id AND m3.user_id = s.user_id) AS message_count,
        (SELECT m4.message_text FROM messages m4
           WHERE m4.session_id = s.session_id AND m4.user_id = s.user_id
           ORDER BY m4.id DESC
           LIMIT 1) AS last_message,
        (SELECT m2.message_text FROM messages m2
           WHERE m2.session_id = s.session_id AND m2.user_id = s.user_id AND m2.role = 'user'
           ORDER BY m2.id ASC
           LIMIT 1) AS first_user_message
      FROM sessions s
      WHERE s.user_id = :uid
      ORDER BY updated_at DESC
      LIMIT :lim OFFSET :off
    """)
    with ENGINE.connect() as conn:
        rows = conn.execute(sql, {"uid": user_id, "lim": limit, "off": offset}).mappings().all()

    items = []
    for r in rows:
        d = dict(r)
        # Title fallback from first user message
        title = (d.get("title") or "").strip()
        if not title:
            fu = (d.get("first_user_message") or "").replace("\n", " ")
            title = (fu[:80] if fu else "New chat")
        # Preview (clean leading quotes/brackets)
        last = (d.get("last_message") or "").replace("\n", " ")
        last = re.sub(r'^[\s\"\’\“\”\[\(]+', '', last)
        preview = (last[:90] + "…") if len(last) > 90 else last

        upd = d.get("updated_at")
        try:
            upd = upd.isoformat() if hasattr(upd, "isoformat") else str(upd)
        except Exception:
            upd = str(upd)

        items.append({
            "session_id": d["session_id"],
            "title": title,
            "lang": d.get("lang"),
            "updated_at": upd,
            "message_count": int(d.get("message_count") or 0),
            "last_message_preview": preview,
        })
    return items
