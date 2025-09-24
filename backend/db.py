# db.py
import os
from pathlib import Path
from sqlalchemy import create_engine, text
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

def insert_message(session_id, user_id, role, text_msg,
                   answer_source=None, confidence=None, is_failed=False, intent=None):
    with ENGINE.begin() as cx:
        rid = cx.execute(text("""
            INSERT INTO messages
              (session_id, user_id, role, message_text, answer_source, confidence, is_failed, intent, created_utc)
            VALUES
              (:sid, :uid, :role, :msg, :src, :conf, :fail, :intent, UTC_TIMESTAMP())
        """), {
            "sid": session_id,
            "uid": user_id,
            "role": role,
            "msg": text_msg,
            "src": answer_source,
            "conf": confidence,
            "fail": 1 if is_failed else 0,
            "intent": intent
        }).lastrowid
        print(f"[DB] inserted message id={rid} role={role} text={text_msg[:50]}")
        return rid

def insert_feedback(message_id: int, user_id: str, rating: int, comments: str | None):
    with ENGINE.begin() as cx:
        cx.execute(text("""
            INSERT INTO feedback (message_id, user_id, rating, comments, created_utc)
            VALUES (:mid, :uid, :r, :c, UTC_TIMESTAMP())
        """), {"mid": message_id, "uid": user_id, "r": rating, "c": comments})
