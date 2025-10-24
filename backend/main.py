import os
import re
import uuid
import json
import unicodedata
from typing import Optional, Literal, List
from pathlib import Path
from html import escape
import base64
from datetime import datetime, date, timedelta
from fastapi import FastAPI, Query, HTTPException, Header, Depends
from fastapi import Response
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from dotenv import load_dotenv
import io
import xlsxwriter
from fastapi import BackgroundTasks
from functools import lru_cache

from app.flow_handler_en import ChatFlowHandler as ENFlowHandler
from app.flow_handler_jp import ChatFlowHandler as JPFlowHandler
from app.schemas import (
    CategoriesResponse,
    SubcategoriesResponse,
    QuestionsResponse,
    AnswerResponse,
    FlowRequest,
)

from app.db_users import upsert_user_return_id
from app.auth import create_jwt, get_current_user


# from app.db_utils import insert_message, _resolve_ids
from fastapi import FastAPI, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr
from typing import Optional, Literal
from enum import Enum

import logging


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.WARNING)
logging.getLogger("azure").setLevel(logging.WARNING)
logging.getLogger("mysql.connector").setLevel(logging.WARNING)
logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
logging.getLogger("sqlalchemy.pool").setLevel(logging.WARNING)

# (optional) RAG raw dump ko env se control karna chaho to:
import os
RAG_DEBUG = os.getenv("RAG_DEBUG", "0") == "1"

def _truncate(obj, maxlen=1200):
    try:
        s = str(obj)
    except Exception:
        return "<unprintable>"
    return s if len(s) <= maxlen else s[:maxlen] + f"... <truncated {len(s)-maxlen} chars>"


from azure_qna import QnAError  
from app.utils.azure_search_utils import load_vectorstore
from app.utils.rag_pipeline import get_answer_rag  
from suggest import index as suggest_index

from langchain_openai import AzureOpenAIEmbeddings
from langchain_community.vectorstores import AzureSearch
try:
    # Load environment variables
    AZURE_OPENAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
    AZURE_OPENAI_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")
    AZURE_OPENAI_API_VERSION = os.getenv("AZURE_OPENAI_API_VERSION")
    AZURE_EMBEDDING_DEPLOYMENT = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT")
    AZURE_EMBEDDING_MODEL = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT")

    AZURE_SEARCH_ENDPOINT = os.getenv("AZURE_AI_SEARCH_ENDPOINT")
    AZURE_SEARCH_KEY = os.getenv("AZURE_AI_SEARCH_KEY")
    AZURE_INDEX_NAME = os.getenv("AZURE_SEARCH_INDEX_NAME")


    embeddings = AzureOpenAIEmbeddings(
        azure_endpoint=AZURE_OPENAI_ENDPOINT,       
        api_key=AZURE_OPENAI_API_KEY,
        api_version=AZURE_OPENAI_API_VERSION,       
        deployment=AZURE_EMBEDDING_DEPLOYMENT,      
        chunk_size=1,
    )
    
    vector_store = AzureSearch(
        index_name=AZURE_INDEX_NAME,
        embedding_function=embeddings,
        azure_search_endpoint=AZURE_SEARCH_ENDPOINT,
        azure_search_key=AZURE_SEARCH_KEY
    )
    logger.info("✅ Azure Search vector store initialized successfully.")

except Exception as e:
    logger.exception("❌ Failed to initialize Azure Search or embeddings.")
    raise e

# DB utils
from sqlalchemy import text
from db import ENGINE, insert_message, ensure_user, ensure_session, insert_feedback, update_session_activity, ensure_title_from_first_user_msg, update_session_lang, list_recent_sessions

app = FastAPI()

# Initialize both language handlers
handlers = {
    "en": ENFlowHandler(),
    "ja": JPFlowHandler()
}

def get_handler(lang: str):
    handler = handlers.get(lang.lower())
    if not handler:
        raise HTTPException(status_code=400, detail=f"Unsupported language '{lang}'")
    return handler

ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(ENV_PATH)

DEFAULT_LANG = os.getenv("DEFAULT_LANG", "en")

AZURE_QNA_ENDPOINT   = os.getenv("AZURE_QNA_ENDPOINT", "").rstrip("/")
AZURE_QNA_KEY        = os.getenv("AZURE_QNA_KEY", "")
AZURE_QNA_PROJECT_EN = os.getenv("AZURE_QNA_PROJECT_EN", "")
AZURE_QNA_PROJECT_JP = os.getenv("AZURE_QNA_PROJECT_JP", "")
AZURE_QNA_DEPLOYMENT = os.getenv("AZURE_QNA_DEPLOYMENT", "production")

CONFIDENCE_THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.80"))
TOP_K                = int(os.getenv("TOP_K", "3"))
ALLOWED_ORIGINS      = os.getenv("ALLOWED_ORIGINS", "*")

# TSV paths 
BASE_DIR = Path(__file__).resolve().parent
def _resolve(p: str) -> str:
    if not p:
        return ""
    p = p.strip()
    return p if p.startswith("/") else str((BASE_DIR / p).resolve())

SUGGEST_TSV_EN = _resolve(os.getenv("SUGGEST_TSV_EN", ""))
SUGGEST_TSV_JP = _resolve(os.getenv("SUGGEST_TSV_JP", ""))

app = FastAPI(title="HR Chatbot Backend (with Sessions)", version="2.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if ALLOWED_ORIGINS == "*" else [o.strip() for o in ALLOWED_ORIGINS.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Preload suggestions on startup (EN + JA)
@app.on_event("startup")
def _load_suggest():
    try:
        if SUGGEST_TSV_EN:
            suggest_index.load_tsv(SUGGEST_TSV_EN, "en")
        if SUGGEST_TSV_JP:
            suggest_index.load_tsv(SUGGEST_TSV_JP, "ja")
    except Exception as e:
        print("[startup] suggest load error:", e)

# Models 
# ===== Models =====
class UserInfoIn(BaseModel):
    user: str | None = None
    email: str | None = None                 # will become users.user_id
    preferredUsername: str | None = None     # will become users.email

class UserUpsertOutV2(BaseModel):
    ok: bool
    user_id: str                              # <-- STRING GUID
    email: Optional[str] = None
    auth_sub: Optional[str] = None
    created: bool
    role: Optional[str] = None


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
    email: str | None = None

class AskRequest(BaseModel):
    question: str = Field(..., min_length=1)
    lang: Optional[Literal["en", "ja", "jp"]] = None #ja and jp normalization
    top: int = TOP_K

class SessionItem(BaseModel):
    session_id: str
    title: str
    lang: Optional[str] = None
    updated_at: str
    message_count: int
    last_message_preview: str

class HistoryResponse(BaseModel):
    items: List[SessionItem]
    total: int

class AskResponse(BaseModel):
    mode: Literal["answer", "fallback"]
    answer: Optional[str] = None         # markdown preserved
    confidence: Optional[float] = None
    source: Optional[str] = None
    message_id: int

class CategoriesResponse(BaseModel):
    global_description: str
    categories: List[dict]
    message_id: int  

class SubcategoriesResponse(BaseModel):
    sub_category_description: str
    subcategories: List[dict]
    message_id: str  

class QuestionsResponse(BaseModel):
    description: str
    questions: List[dict]
    message_id: str  

class AnswerResponse(BaseModel):
    answer_html: str
    matched_question: str
    message_id: str  

class NewSessionOut(BaseModel):
    session_id: str

class MessageItem(BaseModel):
    id: int
    role: Literal["user", "bot"]
    message_text: str
    answer_source: Optional[str] = None
    confidence: Optional[float] = None
    is_failed: int
    created_utc: str
    rating: Optional[int] = None 

class FeedbackIn(BaseModel):
    message_id: int                 
    rating: int = Field(..., ge=-1, le=1)  # -1 (down), 0 (neutral), 1 (up)
    comments: str | None = None

# Flow POST model
class FlowRequest(BaseModel):
    lang: Literal["en", "ja"]
    category: Optional[str] = None
    subcategory: Optional[str] = None
    question: Optional[str] = None
    active_id: Optional[str] = None

# ADMIN models

class Role(str, Enum):
    super_admin = "super_admin"
    admin = "admin"
    member = "member"

class MemberIn(BaseModel):                   
    name: str
    email: str
    role: Optional[Role] = Role.member
    is_active: bool = True    

class MemberStatusIn(BaseModel):
    is_active: Literal[0, 1]  

# Helpers 

UserStatusFilter = Literal["all", "active", "inactive"]
UserSort = Literal["active", "inactive", "name", "conversations"]  # we use only active|inactive now

def _weekly_window_in_month(year: int, month: int, week_start_day: int):
    """Return (start_utc, end_utc) for a 7-day period starting from week_start_day.
    week_start_day represents the starting day of the month (1-31).
    For example: week_start_day=10 means days 10-16 (7 days total).
    """
    first = date(year, month, 1)
    # first day of next month
    if month == 12:
        first_next = date(year + 1, 1, 1)
    else:
        first_next = date(year, month + 1, 1)
    
    # Calculate the last day of the month
    last_day_of_month = (first_next - timedelta(days=1)).day
    
    # Ensure week_start_day is within the month bounds
    week_start_day = max(1, min(week_start_day, last_day_of_month))
    
    # Start date is the week_start_day of the month
    start = date(year, month, week_start_day)
    
    # End date is start + 7 days, but don't go beyond the month
    # We want exactly 7 days: if start is 21, we want 21,22,23,24,25,26,27 (7 days)
    # So end should be start + 7 days (which gives us the day after the 7th day)
    end = min(start + timedelta(days=7), first_next)

    # convert to UTC-naive datetimes (same style you use elsewhere)
    start_utc = datetime(start.year, start.month, start.day)
    end_utc = datetime(end.year, end.month, end.day)
    return start_utc, end_utc

def _users_where_and_params(status: UserStatusFilter, q: Optional[str]) -> tuple[str, dict]:
    wheres, params = [], {}
    if status == "active":
        wheres.append("pm.is_active = 1")
    elif status == "inactive":
        wheres.append("pm.is_active = 0")

    if q:
        wheres.append("(pm.name LIKE :q OR pm.email LIKE :q)")
        params["q"] = f"%{q.strip()}%"

    where_sql = f"WHERE {' AND '.join(wheres)}" if wheres else ""
    return where_sql, params


def _users_order_sql(sort: Optional[UserSort], status: UserStatusFilter) -> str:
    """
    If status=all:
      - sort=active   -> active first (is_active DESC)
      - sort=inactive -> inactive first (is_active ASC)
    Otherwise stable alphabetical by name.
    """
    if status == "all":
        if sort == "active":
            return "ORDER BY pm.is_active DESC, pm.name ASC"
        if sort == "inactive":
            return "ORDER BY pm.is_active ASC, pm.name ASC"
    return "ORDER BY pm.name ASC"


def _users_base_sql(where_sql: str, order_sql: str) -> str:
    """
    Reusable SELECT used for both JSON and Export.
    conversations = DISTINCT sessions per user (session_id).
    """
    return f"""
        SELECT
          pm.id,
          pm.name,
          pm.email,
          pm.is_active,
          COALESCE(sess.cnt, 0) AS conversations
        FROM project_members pm
        LEFT JOIN (
          SELECT s.user_id, COUNT(DISTINCT s.session_id) AS cnt
          FROM sessions s
          GROUP BY s.user_id
        ) AS sess
          ON sess.user_id = pm.email
        {where_sql}
        {order_sql}
    """

def _render_question_placeholders(text: str, question: str) -> str:
    """Replace unresolved {{input.text}} / ${input.text} (and 'Q) {{input.text}}') with the real question."""
    if not text:
        return text
    q = (question or "").strip()
 
    for pat in (r"\{\{\s*input\.text\s*\}\}", r"\$\{\s*input\.text\s*\}"):
        text = re.sub(pat, q, text, flags=re.IGNORECASE)
 
    text = re.sub(
        r"(^|\n)\s*Q\)\s*\{\s*\{?\s*input\.text\s*\}?\s*\}\s*",
        (r"\1Q) " + q),
        text,
        flags=re.IGNORECASE,
    )
 
    # Small cleanup
    text = re.sub(r"[ \t]+\n", "\n", text)
    return text
 
def _norm_lang(v: Optional[str]) -> str:
    l = (v or DEFAULT_LANG).lower()
    if l in ("ja", "jp", "jpn", "ja-jp"):  # normalize variants
        return "ja"
    if l.startswith("en"):
        return "en"
    return DEFAULT_LANG

def pick_project(lang: Optional[str]) -> str:
    l = _norm_lang(lang)
    if l == "ja" and AZURE_QNA_PROJECT_JP:
        return AZURE_QNA_PROJECT_JP
    return AZURE_QNA_PROJECT_EN

def _mask(s: str, keep: int = 4) -> str:
    if not s: return ""
    return (s[:keep] + "..." + s[-keep:]) if len(s) > keep*2 else "*" * len(s)

def _new_session_id() -> str:
    return uuid.uuid4().hex[:12]

def _resolve_ids(x_user_id: Optional[str], x_session_id: Optional[str]):
    """
    Always ensure user first, then session (FK safety).
    """
    import uuid
    user_id = (x_user_id or f"anon-{uuid.uuid4().hex[:6]}").strip()
    session_id = (x_session_id or _new_session_id()).strip()
    ensure_user(user_id)                 # users row
    ensure_session(session_id, user_id)  # sessions row
    return user_id, session_id

def _end_session(session_id: str, user_id: str):
    with ENGINE.begin() as cx:
        cx.execute(text("""
            UPDATE sessions
            SET ended_utc = UTC_TIMESTAMP()
            WHERE session_id = :sid AND user_id = :uid
        """), {"sid": session_id, "uid": user_id})

def _list_sessions(user_id: str, limit: int = 50, offset: int = 0):
    with ENGINE.begin() as cx:
        rows = cx.execute(text("""
            SELECT s.session_id,
                   s.started_utc,
                   s.ended_utc,
                   COALESCE(MAX(m.created_utc), s.started_utc) AS last_activity
            FROM sessions s
            LEFT JOIN messages m
              ON m.session_id = s.session_id AND m.user_id = s.user_id
            WHERE s.user_id = :uid
            GROUP BY s.session_id, s.started_utc, s.ended_utc
            ORDER BY last_activity DESC
            LIMIT :lim OFFSET :off
        """), {"uid": user_id, "lim": limit, "off": offset}).mappings().all()
        return [dict(r) for r in rows]

def _get_messages(session_id: str, user_id: str, limit: int = 500):
    with ENGINE.begin() as cx:
        rows = cx.execute(text("""
            SELECT
                m.id,
                m.role,
                m.message_text,
                m.answer_source,
                m.confidence,
                m.is_failed,
                m.created_utc,
                (
                  SELECT f.rating
                  FROM feedback f
                  WHERE f.message_id = m.id
                    AND f.user_id    = :uid
                  ORDER BY f.created_utc DESC, f.id DESC
                  LIMIT 1
                ) AS rating
            FROM messages m
            WHERE m.session_id = :sid AND m.user_id = :uid
            ORDER BY m.id ASC
            LIMIT :lim
        """), {"sid": session_id, "uid": user_id, "lim": limit}).mappings().all()
    return [dict(r) for r in rows]


def load_flow_data(lang: str) -> List[dict]:
    try:
        file_suffix = "en" if lang.lower() == "en" else "ja"
        file_path = BASE_DIR / "data" / f"flow_{file_suffix}.json"
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"Error loading flow data for {lang}: {e}")
        return []

def load_faq_data(lang: str) -> dict:
    try:
        file_suffix = "en" if lang.lower() == "en" else "ja"
        file_path = BASE_DIR / "data" / f"HR_FAQ_{file_suffix}.md"
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()

        faq_dict = {}
        sections = content.split('---')

        for section in sections:
            if '**Q:**' in section and '**A:**' in section:
                try:
                    q_match = re.search(r'\*\*Q:\*\*\s*(.+?)\s*\*\*A:\*\*', section, re.DOTALL)
                    a_match = re.search(r'\*\*A:\*\*\s*(.+)', section, re.DOTALL)
                    if q_match and a_match:
                        question = q_match.group(1).strip()
                        answer = a_match.group(1).strip()
                        faq_dict[question] = answer
                except Exception as e:
                    print(f"Error parsing FAQ section: {e}")
                    continue
        return faq_dict
    except Exception as e:
        print(f"Error loading FAQ data for {lang}: {e}")
        return {}

def normalize_text(s: str) -> str:
    """Normalize Japanese/English text for comparison."""
    if not s:
        return ""
    s = unicodedata.normalize("NFKC", s)
    s = re.sub(r"\s+", "", s)
    return s.strip().lower()

def _update_msg_metrics(message_id: int, elapsed_ms: int, results_cnt: int):
    try:
        with ENGINE.begin() as cx:
            cx.execute(text("""
                UPDATE messages
                   SET search_time_ms = :ms,
                       results_count  = :rc
                 WHERE id = :mid
            """), {"ms": int(elapsed_ms or 0), "rc": int(results_cnt or 0), "mid": int(message_id)})
    except Exception as _e:
        print("[metrics] update failed:", repr(_e))

# Admin guard & members list
def admin_guard(x_admin_email: str | None = Header(default=None)) -> str:
    em = (x_admin_email or "").strip().lower()
    if not em:
        raise HTTPException(status_code=401, detail="X-Admin-Email header missing")
    with ENGINE.begin() as cx:
        row = cx.execute(text("""
            SELECT role
            FROM project_members
            WHERE LOWER(email)=:em AND is_active=1
            LIMIT 1
        """), {"em": em}).fetchone()
    if not row or row[0] not in ("admin", "super_admin"):
        raise HTTPException(status_code=403, detail="not_allowed")
    return em

def super_guard(x_admin_email: str | None = Header(default=None)) -> str:
    em = (x_admin_email or "").strip().lower()
    if not em:
        raise HTTPException(status_code=401, detail="X-Admin-Email header missing")
    with ENGINE.begin() as cx:
        row = cx.execute(text("""
            SELECT role
            FROM project_members
            WHERE LOWER(email)=:em AND is_active=1
            LIMIT 1
        """), {"em": em}).fetchone()
    if not row or row[0] != "super_admin":
        raise HTTPException(status_code=403, detail="super_only")
    return em


def _get_member_role(email: str) -> Optional[str]:
    with ENGINE.begin() as cx:
        row = cx.execute(
            text("SELECT role FROM project_members WHERE LOWER(email)=:em LIMIT 1"),
            {"em": (email or "").strip().lower()}
        ).fetchone()
    return row[0] if row else None

def get_actor(
    x_actor_id: Optional[int] = Header(default=None, alias="X-Actor-Id"),
    x_actor_role: Optional[str] = Header(default=None, alias="X-Actor-Role"),
):
    role = (x_actor_role or "member").lower()
    if role not in {"super_admin", "admin", "member"}:
        role = "member"
    return {"id": x_actor_id, "role": role}

def require_admin(actor = Depends(get_actor)):
    if actor["role"] not in {"admin", "super_admin"}:
        raise HTTPException(status_code=403, detail="admin_only")
    return actor


def _parse_date(d: Optional[str]) -> Optional[datetime]:
    if not d:
        return None
    return datetime.strptime(d, "%Y-%m-%d")

# HTML answer preparation (pass-through)
REPLACE_INPUT_TEXT = os.getenv("REPLACE_INPUT_TEXT", "true").lower() == "true"
ADD_Q_WRAPPER      = os.getenv("ADD_Q_WRAPPER", "false").lower() == "true"

_q_prefix_re = re.compile(r'^\s*<b>\s*Q\)\s*', flags=re.IGNORECASE)

def _decode_if_html64(s: str) -> str:
    if not isinstance(s, str):
        return s or ""
    t = s.strip()

    if (t.startswith('"') and t.endswith('"')) or (t.startswith("'") and t.endswith("'")):
        t = t[1:-1].strip()

    # remove HTML64 marker
    idx = t.find("HTML64:")
    if idx != -1:
        payload = t[idx + len("HTML64:"):].strip()
        # remove trailing quotes
        if (payload.startswith('"') and payload.endswith('"')) or (payload.startswith("'") and payload.endswith("'")):
            payload = payload[1:-1].strip()
        # base64 padding fix
        pad = (-len(payload)) % 4
        if pad:
            payload += "=" * pad
        try:
            return base64.b64decode(payload.encode("utf-8")).decode("utf-8", "ignore")
        except Exception:

            return s
    return s


def prepare_html_answer(user_q: str, answer_html: str) -> str:
    """
    - Hdecode HTML64 gives the exact HTML
    - if toggle is on {{input.text}} will be replaced by user question
    - Optional Q) wrapper if toggle is on
    """
    s = _decode_if_html64(answer_html)
    final_html = (s or "").strip()

    if REPLACE_INPUT_TEXT and "{{input.text}}" in final_html:
        final_html = final_html.replace("{{input.text}}", escape(user_q))

    if ADD_Q_WRAPPER and not _q_prefix_re.match(final_html):
        final_html = f'<b>Q) {escape(user_q)}</b><p></p>' + final_html

    return final_html

# Insights: Summary (STEP 1)

Granularity = Literal["weekly", "monthly", "yearly"]

def _utc_now() -> datetime:
    return datetime.utcnow()

def _window_for(
    view: Literal["weekly","monthly","yearly"] = "weekly",
    year: Optional[int] = None,
    month: Optional[int] = None,
    week: Optional[int] = None,
) -> tuple[datetime, datetime]:
    """
    - yearly: [Jan 1 .. next Jan 1)
    - monthly: [1st .. next month 1st)
    - weekly:
        * agar (year AND month AND week in 1..6) diya hai => 'week-in-month' buckets
        * warna agar (year AND week) diya hai => ISO week-of-year (Mon..Mon)
        * warna => current ISO week
    """
    today = _utc_now().date()
 
    if view == "yearly":
        y = year or today.year
        start_d = date(y, 1, 1)
        end_d   = date(y + 1, 1, 1)
 
    elif view == "monthly":
        y = year or today.year
        m = month or today.month
        start_d = date(y, m, 1)
        # next month day 1
        if m == 12:
            end_d = date(y + 1, 1, 1)
        else:
            end_d = date(y, m + 1, 1)
 
    else:  # weekly
        # 1) Month-based week ranges when year+month+week supplied
        if year and month and week:
            return _weekly_window_in_month(int(year), int(month), int(week))
 
        # 2) ISO week-of-year when year+week supplied (month ignored)
        if year and week:
            # Monday of the ISO week
            start_d = date.fromisocalendar(int(year), int(week), 1)
            end_d   = start_d + timedelta(days=7)
        else:
            # 3) Current ISO week
            start_d = today - timedelta(days=today.weekday())  # Monday
            end_d   = start_d + timedelta(days=7)
 
    return (
        datetime.combine(start_d, datetime.min.time()),
        datetime.combine(end_d,   datetime.min.time()),
    )
def _series_labels(view: Granularity, year: Optional[int] = None, month: Optional[int] = None) -> list[str]:
    if view == "weekly":  return [f"D{i}" for i in range(1, 8)]           # Mon..Sun
    if view == "yearly":  return ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
    
    # For monthly view, calculate actual number of weeks needed
    if view == "monthly" and year and month:
        import calendar
        days_in_month = calendar.monthrange(year, month)[1]
        # Calculate number of weeks needed: ceil(days_in_month / 7)
        num_weeks = (days_in_month + 6) // 7  # This gives us the ceiling division
        return [f"W{i}" for i in range(1, num_weeks + 1)]
    
    return [f"W{i}" for i in range(1, 5)]                                  # monthly → W1..W4 (fallback)

def _bucket_sql(view: Granularity, dt_expr: str, start_date: Optional[datetime] = None, year: Optional[int] = None, month: Optional[int] = None) -> str:
    # weekly Mon..Sun → 1..7  (MySQL DAYOFWEEK: Sun=1..Sat=7 → shift to Mon=1)
    if view == "weekly":
        if start_date:
            # For weekly view with custom date range, map days sequentially from start date
            start_day = start_date.day
            return f"(DAY({dt_expr}) - {start_day} + 1)"
        else:
            return f"(((DAYOFWEEK({dt_expr}) + 5) % 7) + 1)"
    if view == "yearly":
        return f"MONTH({dt_expr})"  # 1..12
    
    # monthly: dynamic week-of-month based on actual days in month
    if view == "monthly" and year and month:
        import calendar
        days_in_month = calendar.monthrange(year, month)[1]
        num_weeks = (days_in_month + 6) // 7  # ceiling division
        # Create buckets: W1=1-7, W2=8-14, W3=15-21, W4=22-28, W5=29-31 (if needed)
        return f"LEAST(FLOOR((DAY({dt_expr}) - 1)/7) + 1, {num_weeks})"
    
    # monthly: week-of-month 1..4 (days 29–31 folded into W4) - fallback
    return f"LEAST(FLOOR((DAY({dt_expr}) - 1)/7) + 1, 4)"


# Endpoints
@app.get("/health")
def health():
    return {"ok": True, "version": "2.1.0"}

@app.get("/config")
def show_config():
    return {
        "DEFAULT_LANG": DEFAULT_LANG,
        "PROJECT_EN": AZURE_QNA_PROJECT_EN,
        "PROJECT_JP": AZURE_QNA_PROJECT_JP,
        "DEPLOYMENT": AZURE_QNA_DEPLOYMENT,
        "ENDPOINT": AZURE_QNA_ENDPOINT,
        "KEY(masked)": _mask(AZURE_QNA_KEY),
        "TOP_K": TOP_K,
        "CONFIDENCE_THRESHOLD": CONFIDENCE_THRESHOLD,
        "SUGGEST_TSV_EN": SUGGEST_TSV_EN,
        "SUGGEST_TSV_JP": SUGGEST_TSV_JP,
    }

# Sessions API

@app.post("/sessions/new", response_model=NewSessionOut)    #creates new session id 
def sessions_new(x_user_id: Optional[str] = Header(default=None)):
    user_id, session_id = _resolve_ids(x_user_id, None)
    return {"session_id": session_id}

@app.get("/sessions")
def sessions_list(x_user_id: Optional[str] = Header(default=None), limit: int = 50, offset: int = 0):
    user_id, _ = _resolve_ids(x_user_id, None)
    return {"items": _list_sessions(user_id, limit, offset)}

@app.get("/sessions/{session_id}/messages")
def sessions_messages(
    session_id: str,
    x_user_id: Optional[str] = Header(default=None),
    limit: int = Query(default=100, ge=1, le=500),  # up to 500 allowed
):
    """
    Return messages for a session and hydrate bot texts:
    replace '{{input.text}}' (and spaced variants) with the last user message.
    """
    user_id, _sid = _resolve_ids(x_user_id, session_id)

    MAX_LIMIT = 500
    lim = max(1, min(limit, MAX_LIMIT))

    # NOTE: extra filter -> hide old audit-style user lines "Get answer for: ...".
    # This removes the visible duplicate without touching DB data.
    with ENGINE.begin() as cx:
        rows = cx.execute(
            text("""
                SELECT
                  m.id,
                  m.role,
                  m.message_text,
                  m.answer_source,
                  m.confidence,
                  m.is_failed,
                  m.created_utc,
                  (
                    SELECT f.rating
                    FROM feedback f
                    WHERE f.message_id = m.id
                      AND f.user_id    = :uid
                    ORDER BY f.created_utc DESC, f.id DESC
                    LIMIT 1
                  ) AS rating
                FROM messages m
                WHERE m.session_id = :sid
                  AND m.user_id    = :uid
                  AND NOT (m.role = 'user' AND m.message_text LIKE 'Get answer for:%')
                ORDER BY m.id ASC
                LIMIT :lim
            """),
            {"sid": session_id, "uid": user_id, "lim": lim},
        ).mappings().all()

    # hydrate placeholders in bot messages
    placeholder_re = re.compile(r"\{\{\s*input\.text\s*\}\}", re.IGNORECASE)

    hydrated = []
    last_user_text = ""
    for r in rows:
        d = dict(r)
        if d.get("role") == "user":
            last_user_text = (d.get("message_text") or "").strip()
        elif d.get("role") == "bot":
            bot_text = d.get("message_text") or ""
            if last_user_text:
                bot_text = placeholder_re.sub(last_user_text, bot_text)
            d["message_text"] = bot_text
        hydrated.append(d)

    return {"items": hydrated}


@app.post("/sessions/{session_id}/end")     # Mark session as ended (optional UX
def sessions_end(session_id: str, x_user_id: Optional[str] = Header(default=None)):
    user_id, _ = _resolve_ids(x_user_id, session_id)
    _end_session(session_id, user_id)
    return {"ok": True}

@app.delete("/sessions/{session_id}")  #Hard delete a session and its messages.
def sessions_delete(session_id: str, x_user_id: Optional[str] = Header(default=None)):
    user_id, _ = _resolve_ids(x_user_id, session_id)
    with ENGINE.begin() as cx:
        cx.execute(text("DELETE FROM messages WHERE session_id=:sid AND user_id=:uid"),
                   {"sid": session_id, "uid": user_id})
        cx.execute(text("DELETE FROM sessions WHERE session_id=:sid AND user_id=:uid"),
                   {"sid": session_id, "uid": user_id})
    return {"ok": True}



# # QnA: ask (session-aware) — instrumented timing version
# @app.post("/ask", response_model=AskResponse)
# def ask(
#     req: AskRequest,
#     x_user_id: Optional[str] = Header(default=None),
#     x_session_id: Optional[str] = Header(default=None),
#     background_tasks: BackgroundTasks = None,
# ):
#     import base64, time

#     logger.info("[ASK] hit | lang=%s | top=%s", getattr(req, "lang", None), getattr(req, "top", None))

#     def _normalize_source(raw: Optional[str], obj: Optional[dict]) -> str:
#         if raw:
#             v = str(raw).strip().lower()
#             if v in {"azure_cqa", "azure-qna", "azure_qna", "qna"}: return "azure_cqa"
#             if v == "rag": return "rag"
#         if isinstance(obj, dict):
#             if any(k in obj for k in ("confidenceScore","qnaId","metadata","knowledgeBaseId","kb")): return "azure_cqa"
#             if any(k in obj for k in ("chunks","docIds","retrieved_docs","passages","top_docs")):   return "rag"
#         return "unknown"

#     def _coalesce_conf(d: dict) -> float:
#         try:
#             if d.get("confidenceScore") is not None: return float(d["confidenceScore"])
#             if d.get("confidence") is not None:      return float(d["confidence"])
#         except Exception:
#             pass
#         return 0.0

#     t0 = time.perf_counter()

#     # 0) ensure ids
#     user_id, session_id = _resolve_ids(x_user_id, x_session_id)
#     t_ids = time.perf_counter()

#     # 1) log user question
#     insert_message(session_id, user_id, role="user", text_msg=req.question)
#     t_log_user = time.perf_counter()

#     # 2) lang update (no extra SELECT)
#     ln = None
#     try:
#         if getattr(req, "lang", None):
#             ln = _norm_lang(req.lang)
#             with ENGINE.begin() as cx:
#                 cx.execute(
#                     text("UPDATE sessions SET lang = :ln WHERE session_id = :sid"),
#                     {"ln": ln, "sid": session_id},
#                 )
#         # NOTE: Agar lang request me nahi aayi, toh SELECT skip.
#         # Zarurat padne par downstream code apna default/previous lang use karega.
#     except Exception:
#         # lang fail se request ko break mat karo
#         pass

#     # heavy-but-nonessential hooks → background
#     if background_tasks is not None:
#         background_tasks.add_task(ensure_title_from_first_user_msg, session_id)
#         background_tasks.add_task(update_session_activity, session_id)
#     t_lang = time.perf_counter()

#     # 3) RAG/QnA
#     ans_result = None
#     conf: float = 0.0
#     src: str = "unknown"
#     ans_text: Optional[str] = None
#     try:
#         # Use normalized language from ln (already normalized from req.lang or session)
#         final_lang = ln if ln else DEFAULT_LANG
#         print(f"[DEBUG] Incoming question: {req.question}, lang: {req.lang}, normalized: {final_lang}, top: {req.top}")
#         from app.utils.rag_pipeline_v2 import get_answer_rag
#         # Call RAG / QnA
#         # ans_result = get_answer_rag(
#         #     query=req.question,
#         #     vector_store=vector_store,
#         #     language=final_lang,
#         #     top_k_qna=max(req.top, TOP_K),
#         #     top_k_rag=5,
#         #     session_id=session_id,
#         # )

#         ans_result = get_answer_rag(
#             query=req.question, 
#             language=final_lang,
#             session_id=session_id
#         )
#     except Exception as e:
#         logger.exception("[ASK] get_answer_rag failed: %s", e)
#         ans_result = None
#         ans_text = None
#         conf = 0.0
#         src = "error"
#     t_rag = time.perf_counter()

#     # 4) normalize to string + placeholder fix
#     try:
#         if isinstance(ans_result, dict) and "answer" in ans_result:
#             raw_answer = ans_result.get("answer") or ""
#             if isinstance(raw_answer, str) and raw_answer.startswith("HTML64:"):
#                 encoded_part = raw_answer[len("HTML64:"):]
#                 try:
#                     ans_text = base64.b64decode(encoded_part).decode("utf-8", errors="replace")
#                 except Exception:
#                     ans_text = str(raw_answer)
#             else:
#                 ans_text = str(raw_answer)
#             conf = _coalesce_conf(ans_result)
#             src  = _normalize_source(ans_result.get("source"), ans_result)

#         elif isinstance(ans_result, str):
#             ans_text = ans_result
#             conf = 1.0 if ans_result.strip() and ans_result.strip() != "I do not have enough information." else 0.0
#             src  = "rag"

#         elif isinstance(ans_result, list) and ans_result:
#             try:
#                 best = max(
#                     ans_result,
#                     key=lambda a: float(
#                         ((a.get("confidenceScore") if isinstance(a, dict) else 0.0)
#                          or (a.get("confidence") if isinstance(a, dict) else 0.0)
#                          or 0.0)
#                     )
#                 )
#                 if isinstance(best, dict):
#                     ans_text = str(best.get("answer") or "")
#                     conf = _coalesce_conf(best)
#                     src  = _normalize_source(best.get("source"), best)
#                 else:
#                     ans_text = str(best); conf = 0.0; src = "unknown"
#             except Exception:
#                 ans_text = str(ans_result); conf = 0.0; src = "unknown"

#         if ans_text is None and ans_result is not None:
#             ans_text = str(ans_result)

#         if ans_text:
#             ans_text = _render_question_placeholders(ans_text, req.question)
#     except Exception as e:
#         logger.exception("[ASK] normalize failed: %s", e)
#     t_norm = time.perf_counter()

#     # 5) write bot message + metrics
#     elapsed_ms_total = int((time.perf_counter() - t0) * 1000)
#     if not src: src = "unknown"
#     if conf is None: conf = 0.0

#     try:
#         if conf < CONFIDENCE_THRESHOLD or not ans_text:
#             fb_msg = "Sorry, I couldn't find a confident answer. Please rephrase or add more detail."
#             bot_mid = insert_message(
#                 session_id, user_id, role="bot",
#                 text_msg=fb_msg, is_failed=True,
#                 answer_source=src, confidence=conf,
#             )
#             _update_msg_metrics(bot_mid, int((time.perf_counter() - t_rag) * 1000), 1)
#             t_db = time.perf_counter()
#             logger.info(
#                 "[ASK TIMING] ids=%.1fms | log_user=%.1fms | lang=%.1fms | rag=%.1fms | normalize=%.1fms | write=%.1fms | total=%.1fms",
#                 (t_ids - t0)*1000, (t_log_user - t_ids)*1000, (t_lang - t_log_user)*1000,
#                 (t_rag - t_lang)*1000, (t_norm - t_rag)*1000, (t_db - t_norm)*1000, elapsed_ms_total
#             )
#             return AskResponse(mode="fallback", answer=fb_msg, message_id=bot_mid, source=src, confidence=conf)

#         bot_mid = insert_message(
#             session_id, user_id, role="bot",
#             text_msg=ans_text, answer_source=src, confidence=conf,
#         )
#         _update_msg_metrics(bot_mid, int((time.perf_counter() - t_rag) * 1000), 0)
#         t_db = time.perf_counter()
#     finally:
#         logger.info(
#             "[ASK TIMING] ids=%.1fms | log_user=%.1fms | lang=%.1fms | rag=%.1fms | normalize=%.1fms | write=%.1fms | total=%.1fms",
#             (t_ids - t0)*1000, (t_log_user - t_ids)*1000, (t_lang - t_log_user)*1000,
#             (t_rag - t_lang)*1000, (t_norm - t_rag)*1000, (t_db - t_norm)*1000, elapsed_ms_total
#         )

#     return AskResponse(mode="answer", answer=ans_text, message_id=bot_mid, source=src, confidence=conf)

# QnA: ask (session-aware) — instrumented timing version
@app.post("/ask", response_model=AskResponse)
def ask(
    req: AskRequest,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None),
    background_tasks: BackgroundTasks = None,
):
    import base64, time

    logger.info("[ASK] hit | lang=%s | top=%s", getattr(req, "lang", None), getattr(req, "top", None))

    def _normalize_source(raw: Optional[str], obj: Optional[dict]) -> str:
        if raw:
            v = str(raw).strip().lower()
            if v in {"azure_cqa", "azure-qna", "azure_qna", "qna"}: return "azure_cqa"
            if v == "rag": return "rag"
        if isinstance(obj, dict):
            if any(k in obj for k in ("confidenceScore","qnaId","metadata","knowledgeBaseId","kb")): return "azure_cqa"
            if any(k in obj for k in ("chunks","docIds","retrieved_docs","passages","top_docs")):   return "rag"
        return "unknown"

    def _coalesce_conf(d: dict) -> float:
        try:
            if d.get("confidenceScore") is not None: return float(d["confidenceScore"])
            if d.get("confidence") is not None:      return float(d["confidence"])
        except Exception:
            pass
        return 0.0

    t0 = time.perf_counter()

    # 0) ensure ids
    user_id, session_id = _resolve_ids(x_user_id, x_session_id)
    t_ids = time.perf_counter()

    # 1) log user question
    insert_message(session_id, user_id, role="user", text_msg=req.question)
    t_log_user = time.perf_counter()

    # 2) lang update (no extra SELECT)
    ln = None
    try:
        if getattr(req, "lang", None):
            ln = _norm_lang(req.lang)
            with ENGINE.begin() as cx:
                cx.execute(
                    text("UPDATE sessions SET lang = :ln WHERE session_id = :sid"),
                    {"ln": ln, "sid": session_id},
                )
    except Exception:
        pass

    # heavy-but-nonessential hooks → background
    if background_tasks is not None:
        background_tasks.add_task(ensure_title_from_first_user_msg, session_id)
        background_tasks.add_task(update_session_activity, session_id)
    t_lang = time.perf_counter()

    # 3) RAG/QnA
    ans_result = None
    conf: float = 0.0
    src: str = "unknown"
    ans_text: Optional[str] = None
    try:
        final_lang = ln if ln else DEFAULT_LANG
        print(f"[DEBUG] Incoming question: {req.question}, lang: {req.lang}, normalized: {final_lang}, top: {req.top}")
        # from app.utils.rag_pipeline_v2 import get_answer_rag

        ans_result = get_answer_rag(
            query=req.question, 
            language=final_lang,
            session_id=session_id
        )
    except Exception as e:
        print("[ASK] get_answer_rag failed: %s", e)
        ans_result = None
        ans_text = None
        conf = 0.0
        src = "error"
    t_rag = time.perf_counter()

    # 4) normalize to string + placeholder fix
    try:
        if isinstance(ans_result, dict) and "answer" in ans_result:
            raw_answer = ans_result.get("answer") or ""
            if isinstance(raw_answer, str) and raw_answer.startswith("HTML64:"):
                encoded_part = raw_answer[len("HTML64:"):]
                try:
                    ans_text = base64.b64decode(encoded_part).decode("utf-8", errors="replace")
                except Exception:
                    ans_text = str(raw_answer)
            else:
                ans_text = str(raw_answer)
            conf = _coalesce_conf(ans_result)
            src  = _normalize_source(ans_result.get("source"), ans_result)

        elif isinstance(ans_result, str):
            ans_text = ans_result
            conf = 1.0 if ans_result.strip() and ans_result.strip() != "I do not have enough information." else 0.0
            src  = "rag"

        elif isinstance(ans_result, list) and ans_result:
            try:
                best = max(
                    ans_result,
                    key=lambda a: float(
                        ((a.get("confidenceScore") if isinstance(a, dict) else 0.0)
                         or (a.get("confidence") if isinstance(a, dict) else 0.0)
                         or 0.0)
                    )
                )
                if isinstance(best, dict):
                    ans_text = str(best.get("answer") or "")
                    conf = _coalesce_conf(best)
                    src  = _normalize_source(best.get("source"), best)
                else:
                    ans_text = str(best); conf = 0.0; src = "unknown"
            except Exception:
                ans_text = str(ans_result); conf = 0.0; src = "unknown"

        if ans_text is None and ans_result is not None:
            ans_text = str(ans_result)

        if ans_text:
            ans_text = _render_question_placeholders(ans_text, req.question)
    except Exception as e:
        logger.exception("[ASK] normalize failed: %s", e)
    t_norm = time.perf_counter()

    # 5) write bot message + metrics
    elapsed_ms_total = int((time.perf_counter() - t0) * 1000)
    if not src: src = "unknown"
    if conf is None: conf = 0.0

    try:
        # CONFIDENCE CHECK COMMENTED OUT - NOW RETURNS WHATEVER ANSWER IT GETS
        # if conf < CONFIDENCE_THRESHOLD or not ans_text:
        #     fb_msg = "Sorry, I couldn't find a confident answer. Please rephrase or add more detail."
        #     bot_mid = insert_message(
        #         session_id, user_id, role="bot",
        #         text_msg=fb_msg, is_failed=True,
        #         answer_source=src, confidence=conf,
        #     )
        #     _update_msg_metrics(bot_mid, int((time.perf_counter() - t_rag) * 1000), 1)
        #     t_db = time.perf_counter()
        #     logger.info(
        #         "[ASK TIMING] ids=%.1fms | log_user=%.1fms | lang=%.1fms | rag=%.1fms | normalize=%.1fms | write=%.1fms | total=%.1fms",
        #         (t_ids - t0)*1000, (t_log_user - t_ids)*1000, (t_lang - t_log_user)*1000,
        #         (t_rag - t_lang)*1000, (t_norm - t_rag)*1000, (t_db - t_norm)*1000, elapsed_ms_total
        #     )
        #     return AskResponse(mode="fallback", answer=fb_msg, message_id=bot_mid, source=src, confidence=conf)

        # Just return the answer regardless of confidence
        if not ans_text:
            ans_text = "I do not have enough information to answer that question."
        
        bot_mid = insert_message(
            session_id, user_id, role="bot",
            text_msg=ans_text, answer_source=src, confidence=conf,
        )
        _update_msg_metrics(bot_mid, int((time.perf_counter() - t_rag) * 1000), 0)
        t_db = time.perf_counter()
    finally:
        logger.info(
            "[ASK TIMING] ids=%.1fms | log_user=%.1fms | lang=%.1fms | rag=%.1fms | normalize=%.1fms | write=%.1fms | total=%.1fms",
            (t_ids - t0)*1000, (t_log_user - t_ids)*1000, (t_lang - t_log_user)*1000,
            (t_rag - t_lang)*1000, (t_norm - t_rag)*1000, (t_db - t_norm)*1000, elapsed_ms_total
        )

    return AskResponse(mode="answer", answer=ans_text, message_id=bot_mid, source=src, confidence=conf)

# Suggest
@app.get("/suggest")
def suggest(q: str = Query(..., min_length=1), lang: str = "en", k: int = 5):
    l = _norm_lang(lang)  # "jp" → "ja"
    try:
        items = suggest_index.suggest(q, l, k)
    except Exception as e:
        # temporary visibility during debugging
        return {"items": [], "error": f"suggest-failed: {type(e).__name__}: {e}", "lang": l}
    return {"items": items}

@app.post("/suggest/reload")
def suggest_reload():
    if SUGGEST_TSV_EN:
        suggest_index.load_tsv(SUGGEST_TSV_EN, "en")
    if SUGGEST_TSV_JP:
        suggest_index.load_tsv(SUGGEST_TSV_JP, "ja")
    return {
        "ok": True,
        "en_count": len(suggest_index.q_by_lang.get("en", [])),
        "jp_count": len(suggest_index.q_by_lang.get("ja", [])),
    }

# Flow (GET)
@app.get("/categories", response_model=CategoriesResponse)
def get_categories(
    lang: str = "en",
    active_id: Optional[str] = None,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None)
):
    print("Categories endpoint hit!")
    user_id, session_id = _resolve_ids(x_user_id, x_session_id) # Resolve user & session

    ln = _norm_lang(lang) if isinstance(lang, str) else None
    if ln:
        # make sure the session row exists, then set lang
        with ENGINE.begin() as cx:
            # create the session row if not present (no-op if already exists)
            cx.execute(
                text("""
                    INSERT INTO sessions (session_id, user_id, title, started_utc, created_at, updated_at, last_activity_at)
                    VALUES (:sid, :uid, NULL, NOW(), NOW(), NOW(), NOW())
                    ON DUPLICATE KEY UPDATE updated_at = VALUES(updated_at)
                """),
                {"sid": session_id, "uid": user_id or "anon_user"},
            )
            # force set language for analytics filter
            cx.execute(
                text("UPDATE sessions SET lang = :ln WHERE session_id = :sid"),
                {"ln": ln, "sid": session_id},
            )


    # Fetch categories
    handler = get_handler(lang)
    data = handler.get_categories()

    buttons = []
    for btn in data["buttons"]:
        btn_copy = btn.copy()
        btn_copy["selected"] = btn["id"] == active_id
        buttons.append(btn_copy)

    # Log user message (requesting categories)
    insert_message(session_id, user_id, role="user", text_msg="Show categories")

    # Log bot response with description + list of categories
    global_desc = data.get("global_description", "")
    categories_list = "\n".join([f"• {b['label']}" for b in buttons])
    bot_message = f"{global_desc}\n\n{categories_list}"

    bot_mid = insert_message(
        session_id, user_id, role="bot",
        text_msg=bot_message
    )

    # Return categories response including message id
    return CategoriesResponse(
        global_description=data.get("global_description", ""),
        categories=buttons,
        message_id=bot_mid  
    )

@app.get("/subcategories", response_model=SubcategoriesResponse)
def get_subcategories(
    category: str,
    lang: str = "en",
    active_id: Optional[str] = None,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None)
):

    user_id, session_id = _resolve_ids(x_user_id, x_session_id) # Resolve user & session

    ln = _norm_lang(lang) if isinstance(lang, str) else None
    if ln:
        # make sure the session row exists, then set lang
        with ENGINE.begin() as cx:
            # create the session row if not present (no-op if already exists)
            cx.execute(
                text("""
                    INSERT INTO sessions (session_id, user_id, title, started_utc, created_at, updated_at, last_activity_at)
                    VALUES (:sid, :uid, NULL, NOW(), NOW(), NOW(), NOW())
                    ON DUPLICATE KEY UPDATE updated_at = VALUES(updated_at)
                """),
                {"sid": session_id, "uid": user_id or "anon_user"},
            )
            # force set language for analytics filter
            cx.execute(
                text("UPDATE sessions SET lang = :ln WHERE session_id = :sid"),
                {"ln": ln, "sid": session_id},
            )


    # Fetch subcategories
    handler = get_handler(lang)
    data = handler.get_subcategories(category)

    if not data["buttons"]:
        raise HTTPException(status_code=404, detail=f"No subcategories found for category '{category}'")

    # Prepare buttons
    buttons = []
    for btn in data["buttons"]:
        btn_copy = btn.copy()
        btn_copy["selected"] = btn["id"] == active_id
        buttons.append(btn_copy)

    # Log user message (selected category)
    insert_message(session_id, user_id, role="user", text_msg=category)

    # Log bot response with description + list of subcategories
    sub_desc = data.get("sub_category_description", "")
    subcategories_list = "\n".join([f"• {b['label']}" for b in buttons])
    bot_message = f"{sub_desc}\n\n{subcategories_list}"

    bot_mid = insert_message(
        session_id, user_id, role="bot",
        text_msg=bot_message
    )

    # Return response including message id
    return SubcategoriesResponse(
        sub_category_description=data.get("sub_category_description", ""),
        subcategories=buttons,
        message_id=str(bot_mid)  
    )

@app.get("/questions", response_model=QuestionsResponse)
def get_questions(
    category: str,
    subcategory: str,
    lang: str = "en",
    active_id: Optional[str] = None,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None)
):
    user_id, session_id = _resolve_ids(x_user_id, x_session_id) # Resolve user & session

    ln = _norm_lang(lang) if isinstance(lang, str) else None
    if ln:
        # make sure the session row exists, then set lang
        with ENGINE.begin() as cx:
            # create the session row if not present (no-op if already exists)
            cx.execute(
                text("""
                    INSERT INTO sessions (session_id, user_id, title, started_utc, created_at, updated_at, last_activity_at)
                    VALUES (:sid, :uid, NULL, NOW(), NOW(), NOW(), NOW())
                    ON DUPLICATE KEY UPDATE updated_at = VALUES(updated_at)
                """),
                {"sid": session_id, "uid": user_id or "anon_user"},
            )
            # force set language for analytics filter
            cx.execute(
                text("UPDATE sessions SET lang = :ln WHERE session_id = :sid"),
                {"ln": ln, "sid": session_id},
            )


    # Fetch questions
    handler = get_handler(lang)
    data = handler.get_questions(category, subcategory)

    if not data["buttons"]:
        raise HTTPException(
            status_code=404,
            detail=f"No questions found for category '{category}' and subcategory '{subcategory}'"
        )

    # Prepare buttons
    buttons = []
    for btn in data["buttons"]:
        btn_copy = btn.copy()
        btn_copy["selected"] = btn["id"] == active_id
        buttons.append(btn_copy)

    # Log user message (selected subcategory)
    insert_message(session_id, user_id, role="user", text_msg=subcategory)

    # Log bot response with description + list of questions
    questions_desc = data.get("description", "")
    questions_list = "\n".join([f"• {b['label']}" for b in buttons])
    bot_message = f"{questions_desc}\n\n{questions_list}"

    bot_mid = insert_message(
        session_id, user_id, role="bot",
        text_msg=bot_message
    )

    # Return questions response including message_id
    return QuestionsResponse(
        description=data.get("description", ""),
        questions=buttons,
        message_id=str(bot_mid)  
    )


@app.get("/answer", response_model=AnswerResponse)
def get_answer(
    question: str,
    lang: str = "en",
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None)
):
    # Resolve user & session
    user_id, session_id = _resolve_ids(x_user_id, x_session_id)

    ln = _norm_lang(lang) if isinstance(lang, str) else None
    if ln:
        with ENGINE.begin() as cx:
            cx.execute(
                text("UPDATE sessions SET lang = :ln WHERE session_id = :sid"),
                {"ln": ln, "sid": session_id},
            )

    # Log user question
    insert_message(session_id, user_id, role="user", text_msg=question)

    # Fetch answer
    handler = get_handler(lang)
    data = handler.get_answer(question)
    if data["answer"] == "Not found":
        raise HTTPException(status_code=404, detail="No answer found for the question")
    html_out = (
        data.get("answer_html")
        if isinstance(data, dict) else None
    ) or data["answer"]
    # Log bot answer
    bot_mid = insert_message(session_id, user_id, role="bot", text_msg=data["answer"])

    return AnswerResponse(
        answer=data["answer"],
        answer_html=html_out,
        matched_question=data["question"],
        message_id=str(bot_mid)
    )

# =================== Flow (POST wrappers) ===================
@app.post("/flow/categories", response_model=CategoriesResponse)
def post_categories(
    req: FlowRequest,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None)
):
    return get_categories(lang=req.lang or "en", active_id=req.active_id, x_user_id=x_user_id, x_session_id=x_session_id)


@app.post("/flow/subcategories", response_model=SubcategoriesResponse)
def post_subcategories(
    req: FlowRequest,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None)
):
    if not req.category:
        raise HTTPException(status_code=400, detail="category is required")
    return get_subcategories(category=req.category, lang=req.lang or "en", active_id=req.active_id, x_user_id=x_user_id, x_session_id=x_session_id)


@app.post("/flow/questions", response_model=QuestionsResponse)
def post_questions(
    req: FlowRequest,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None)
):
    if not req.category or not req.subcategory:
        raise HTTPException(status_code=400, detail="category and subcategory are required")
    return get_questions(category=req.category, subcategory=req.subcategory, lang=req.lang or "en", active_id=req.active_id, x_user_id=x_user_id, x_session_id=x_session_id)


@app.post("/flow/answer", response_model=AnswerResponse)
def post_answer(
    req: FlowRequest,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None)
):
    if not req.question:
        raise HTTPException(status_code=400, detail="question is required")
    return get_answer(question=req.question, lang=req.lang or "en", x_user_id=x_user_id, x_session_id=x_session_id)

# =================== Diagnostics ===================
@app.get("/diag/ping")
def diag_ping(q: str = "How do I apply for leave?", lang: str = "en", top: int = 1):
    try:
        ans_result = get_answer_rag(
            query=q,
            vector_store=suggest_index,   # your RAG vector store
            language=lang,
            top_k_qna=top,
            top_k_rag=5           # adjust if you have a different default for RAG
        )

        # If get_answer returns a dict, extract text for display
        if isinstance(ans_result, dict):
            answer_text = ans_result.get("text", "")
            source = ans_result.get("source", "rag")
        else:
            answer_text = ans_result
            source = "rag"

        return {
            "ok": True,
            "project_used": "Hybrid QnA + RAG",
            "answer": answer_text,
            "source": source
        }

    except QnAError as e:
        return {"ok": False, "project_used": "Hybrid QnA + RAG", "error": str(e)}
    except Exception as e:
        return {"ok": False, "project_used": "Hybrid QnA + RAG", "error": str(e)}

# =================== Feedback ===================
@app.post("/feedback")
def give_feedback(body: FeedbackIn, x_user_id: Optional[str] = Header(default=None)):
    """
    Save thumbs feedback (-1/0/1) for a message without creating any new session.
    - Avoids _resolve_ids(..., None) which could create a new session.
    - Validates message ownership.
    - Now also returns the session_id of the rated message.
    """
    uid = (x_user_id or "").strip()
    if not uid:
        raise HTTPException(status_code=400, detail="missing x-user-id")

    # ensure the user row exists, but DO NOT create a session
    ensure_user(uid)

    # normalize rating to -1 / 0 / 1
    try:
        raw = int(getattr(body, "rating", 0))
    except Exception:
        raw = 0
    rating = -1 if raw < 0 else (1 if raw > 0 else 0)

    # optional comment
    comments = getattr(body, "comments", None)

    # (Safety) Validate the message exists and belongs to this user, and fetch session_id
    with ENGINE.begin() as cx:
        mrow = cx.execute(
            text("SELECT user_id, session_id FROM messages WHERE id=:mid"),
            {"mid": body.message_id},
        ).mappings().first()

    if not mrow:
        raise HTTPException(status_code=404, detail="message_not_found")

    msg_user = (mrow["user_id"] or "").strip()
    if msg_user != uid:
        # prevent rating someone else's message
        raise HTTPException(status_code=403, detail="not_allowed_for_this_message")

    # finally insert feedback
    insert_feedback(
        message_id=body.message_id,
        user_id=uid,
        rating=rating,
        comments=comments,
    )

    # include session_id in the response
    return {
        "ok": True,
        "rating_saved": rating,
        "message_id": body.message_id,
        "session_id": mrow["session_id"],
    }




@app.get("/history")
def get_history(
    x_user_id: str | None = Header(default=None),
    limit: int = Query(default=100, ge=1, le=100),   # ⬅️ was 30 → now up to 100
    offset: int = Query(default=0, ge=0),
):
    """
    Returns recent sessions for the caller.
    Only change vs before: limit is now allowed up to 100.
    """
    uid = (x_user_id or "").strip()
    if not uid:
        raise HTTPException(status_code=400, detail="missing x-user-id")

    # keep your existing user/session model intact
    ensure_user(uid)

    # use your existing helper (no functional change here)
    items = list_recent_sessions(uid, limit=limit, offset=offset)
    result = []
    for item in items:
        if item.get("title", "New chat") == "New chat":
            continue
        result.append(item)

    # return shape unchanged (just echoing paging params is harmless)
    return {
        "items": result,
        "limit": limit,
        "offset": offset,
    }
    


# ===== Admin guard & members list =====
    
from typing import Optional, Literal
from fastapi import Query

@app.get("/admin/members")
def admin_members_list(
    _: str = Depends(admin_guard),
    only_active: int = Query(0, ge=0, le=1),
    role: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None, max_length=80),
    status: Optional[int] = Query(default=None, ge=0, le=1),  # 0 or 1
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    sort: Literal["added_utc","name"] = "added_utc",
    order: Literal["asc","desc"] = "desc",
):
    role = (role or "").strip().lower() or None
    if role and role not in ("super_admin","admin","member"):
        raise HTTPException(status_code=400, detail="invalid_role")
 
    # Back-compat: only_active=1 ⇒ status=1 if not explicitly set
    if only_active and status is None:
        status = 1
 
    order_by = "name" if sort == "name" else "added_utc"
    order_dir = "ASC" if order == "asc" else "DESC"
 
    where = []
    params = {"limit": limit, "offset": offset}
 
    if role is not None:
        where.append("role = :role")
        params["role"] = role
 
    # NOTE: honor status=0 as well (do not use "if status:")
    if status is not None:
        where.append("is_active = :status")
        params["status"] = int(status)
 
    if q:
        where.append("(name LIKE CONCAT('%',:q,'%') OR email LIKE CONCAT('%',:q,'%'))")
        params["q"] = q
 
    where_sql = (" WHERE " + " AND ".join(where)) if where else ""
 
    sql_items = f"""
      SELECT id, name, email, role, is_active, added_by, added_utc
      FROM project_members
      {where_sql}
      ORDER BY {order_by} {order_dir}
      LIMIT :limit OFFSET :offset
    """
    sql_count = f"SELECT COUNT(*) FROM project_members {where_sql}"
 
    with ENGINE.begin() as cx:
        items = cx.execute(text(sql_items), params).mappings().all()
        total_count = cx.execute(text(sql_count), params).scalar() or 0
 
    return {
        "total_count": int(total_count),  # ← FE ko pagination ke liye
        "limit": limit,
        "offset": offset,
        "items": [dict(r) for r in items],
    }

@app.post("/admin/members", status_code=201)
def admin_members_add(body: MemberIn, x_admin_email: Optional[str] = Header(default=None)):
    """
    Header: x-admin-email = caller's email
    - Resolve admin email -> users.user_id for FK added_by
    - Only super_admin can add members
    - Upsert project_members row for target email
    """
    if not x_admin_email:
        raise HTTPException(400, "missing x-admin-email")

    # Normalize role + active
    role_str = (body.role.value if isinstance(body.role, Role) else str(body.role or "")).strip().lower()
    if role_str not in {"member", "admin", "super_admin"}:
        raise HTTPException(400, "invalid role")
    active_int = 1 if bool(body.is_active) else 0

    with ENGINE.begin() as cx:
        # 1) Resolve caller's users.user_id (GUID) from email
        caller = cx.execute(
            text("SELECT user_id FROM users WHERE LOWER(email)=LOWER(:em) LIMIT 1"),
            {"em": x_admin_email},
        ).mappings().first()
        if not caller:
            raise HTTPException(403, "forbidden: admin email is not linked to a user")
        caller_uid = caller["user_id"]

        # 2) Verify caller is super_admin (by email or chat_user_id)
        role_row = cx.execute(
            text("""
                SELECT role
                  FROM project_members
                 WHERE (LOWER(email)=LOWER(:em) OR chat_user_id=:uid)
                   AND (is_active = 1 OR is_active IS NULL)
                   AND role IS NOT NULL AND role <> ''
                 ORDER BY added_utc DESC, id DESC
                 LIMIT 1
            """),
            {"em": x_admin_email, "uid": caller_uid},
        ).mappings().first()
        caller_role = (role_row and role_row.get("role") or "").lower()
        if caller_role != "super_admin":
            raise HTTPException(403, "forbidden: only super_admin can add members")

        # 3) Resolve target user's chat_user_id if present in users
        tgt = cx.execute(
            text("SELECT user_id FROM users WHERE LOWER(email)=LOWER(:em) LIMIT 1"),
            {"em": str(body.email).lower()},
        ).mappings().first()
        target_chat_uid = tgt["user_id"] if tgt else None

        # 4) Upsert project_members (FK-safe added_by uses caller_uid)
        cx.execute(
            text("""
                INSERT INTO project_members (name, email, role, is_active, added_by, added_utc, chat_user_id)
                VALUES (:n, :em, :r, :ia, :by, UTC_TIMESTAMP(), :cuid)
                ON DUPLICATE KEY UPDATE
                  role = VALUES(role),
                  is_active = VALUES(is_active),
                  name = COALESCE(VALUES(name), name),
                  chat_user_id = COALESCE(VALUES(chat_user_id), chat_user_id)
            """),
            {
                "n": body.name,
                "em": str(body.email).lower(),
                "r": role_str,
                "ia": active_int,
                "by": caller_uid,         # FK -> users.user_id
                "cuid": target_chat_uid,  # optional
            },
        )

    return {"ok": True, "assigned_role": role_str, "email": str(body.email).lower()}

# ========= Combined activate/deactivate endpoint =========
@app.put("/admin/members/{member_id}/status")
def admin_members_set_status(
    member_id: int,
    body: MemberStatusIn,
    _: str = Depends(super_guard),
):
    """
    Activate/Deactivate a project member.
    - Body: {"is_active": 0|1}
    - Guard: super_guard
    - Safety: cannot deactivate the last remaining super_admin
    - Idempotent: returns changed=false if state already same
    """
    target = int(body.is_active)

    with ENGINE.begin() as cx:
        row = cx.execute(
            text("SELECT id, role, is_active FROM project_members WHERE id=:i"),
            {"i": member_id}
        ).mappings().first()

        if not row:
            raise HTTPException(status_code=404, detail="not_found")

        current = int(row["is_active"] or 0)
        role = (row["role"] or "").lower()

        # No-op (idempotent)
        if current == target:
            return {
                "ok": True,
                "is_active": current,
                "changed": False,
                "already_active": True if current == 1 else None,
                "already_inactive": True if current == 0 else None,
            }

        # Safety: don't deactivate the last remaining super_admin
        if target == 0 and role == "super_admin":
            count_others = cx.execute(
                text("""
                    SELECT COUNT(*) FROM project_members
                    WHERE role='super_admin' AND is_active=1 AND id<>:i
                """),
                {"i": member_id}
            ).scalar()
            if int(count_others or 0) == 0:
                raise HTTPException(status_code=400, detail="cannot_deactivate_last_super_admin")

        # Update
        res = cx.execute(
            text("UPDATE project_members SET is_active=:ia WHERE id=:i AND is_active<>:ia"),
            {"ia": target, "i": member_id}
        )
        changed = (getattr(res, "rowcount", 0) == 1)

    return {"ok": True, "is_active": target, "changed": changed}

# ===== # =================== /Failed conversations export =================== =====


@app.get("/insights/summary")
def insights_summary(
    view: Granularity = "weekly",
    year: Optional[int] = None,
    month: Optional[int] = None,
    week: Optional[int] = None,
    lang: Optional[str] = Query(None, description="language filter: en | ja"),
    active_window_seconds: int = 120,
    download: Optional[str] = Query(None, description="top = export Top Queries as Excel"),
    _: str = Depends(admin_guard),
):
    # ---- window + common fragments ----
    start_utc, end_utc = _window_for(view, year, month, week)
    s_str = start_utc.strftime("%Y-%m-%d %H:%M:%S")
    e_str = end_utc.strftime("%Y-%m-%d %H:%M:%S")

    labels   = _series_labels(view, year, month)
    dt_expr  = "COALESCE(m.created_utc, m.ts)"
    bucket   = _bucket_sql(view, dt_expr, start_utc, year, month)

    # language filter (sessions.lang)
    lang_norm  = _norm_lang(lang) if lang else None
    cond_lang  = (" AND s.lang = :lang") if lang_norm else ""
    bind_lang  = ({"lang": lang_norm}   ) if lang_norm else {}

    # active users snapshot clamp (5s..1h)
    aw = max(5, min(active_window_seconds, 3600))

    def expand_simple(rows: list[dict]) -> list[dict]:
        by = {int(r["b"]): int(r["c"]) for r in rows}
        return [{"label": lab, "value": by.get(i, 0)} for i, lab in enumerate(labels, start=1)]

    def expand_um(rows: list[dict]) -> list[dict]:
        by = {int(r["b"]): (int(r["ok"]), int(r["mis"])) for r in rows}
        out = []
        for i, lab in enumerate(labels, start=1):
            ok, mis = by.get(i, (0, 0))
            out.append({"label": lab, "understood": ok, "misunderstood": mis})
        return out

    with ENGINE.begin() as cx:
        # ===== Tiles =====
        # 1) total users = active members
        total_users = cx.execute(
            text("SELECT COUNT(*) FROM project_members WHERE is_active=1")
        ).scalar() or 0

        # 2) active users (snapshot) = distinct human users in last N seconds (LANG-INDEPENDENT)
        active_users = cx.execute(
            text("""
                SELECT COUNT(DISTINCT m.user_id)
                FROM messages m
                WHERE m.role = 'user'
                  AND m.created_utc >= (NOW() - INTERVAL :aw SECOND)
            """),
            {"aw": aw},
        ).scalar() or 0

        # 3) chats in the window
        chats_total = cx.execute(
            text(f"""
                SELECT COUNT(*)
                FROM messages m
                LEFT JOIN sessions s ON s.session_id = m.session_id
                WHERE {dt_expr} >= :s AND {dt_expr} < :e
                  {cond_lang}
            """),
            {"s": s_str, "e": e_str, **bind_lang},
        ).scalar() or 0

        # 4) understood % on bot turns in the window
        row = cx.execute(
            text(f"""
                SELECT
                  SUM(CASE WHEN m.is_failed = 0 THEN 1 ELSE 0 END) AS ok_cnt,
                  COUNT(*) AS bot_cnt
                FROM messages m
                LEFT JOIN sessions s ON s.session_id = m.session_id
                WHERE m.role='bot'
                  AND {dt_expr} >= :s AND {dt_expr} < :e
                  {cond_lang}
            """),
            {"s": s_str, "e": e_str, **bind_lang},
        ).mappings().first() or {}
        ok_cnt  = int(row.get("ok_cnt") or 0)
        bot_cnt = int(row.get("bot_cnt") or 0)
        understood_pct = round((ok_cnt * 100.0 / bot_cnt), 2) if bot_cnt else 0.0

        # 5) positive ratings (NOW WITH LANGUAGE FILTER)
        positive_ratings = cx.execute(
            text(f"""
                SELECT COUNT(*)
                FROM feedback f
                LEFT JOIN messages m ON m.id = f.message_id
                LEFT JOIN sessions s ON s.session_id = m.session_id
                WHERE f.rating > 0
                AND f.created_utc >= :s AND f.created_utc < :e
                {cond_lang}
            """),
            {"s": s_str, "e": e_str, **bind_lang},
        ).scalar() or 0
        # ===== Series for charts =====
        # Chats series
        rows_chats = cx.execute(
            text(f"""
                SELECT {bucket} AS b, COUNT(*) AS c
                FROM messages m
                LEFT JOIN sessions s ON s.session_id = m.session_id
                WHERE {dt_expr} >= :s AND {dt_expr} < :e
                  {cond_lang}
                GROUP BY b
            """),
            {"s": s_str, "e": e_str, **bind_lang},
        ).mappings().all()

        # New users series: first-ever message time per user (respecting lang filter)
        first_bucket = _bucket_sql(view, "t.first_dt", start_utc, year, month)
        rows_new_users = cx.execute(
            text(f"""
                SELECT {first_bucket} AS b, COUNT(*) AS c
                FROM (
                  SELECT m.user_id, MIN({dt_expr}) AS first_dt
                  FROM messages m
                  LEFT JOIN sessions s ON s.session_id = m.session_id
                  WHERE 1=1 {cond_lang}
                  GROUP BY m.user_id
                ) t
                WHERE t.first_dt >= :s AND t.first_dt < :e
                GROUP BY b
            """),
            {"s": s_str, "e": e_str, **bind_lang},
        ).mappings().all()

        # Understood vs Misunderstood series (bot turns)
        rows_um = cx.execute(
            text(f"""
                SELECT {bucket} AS b,
                       SUM(CASE WHEN m.is_failed = 0 THEN 1 ELSE 0 END) AS ok,
                       SUM(CASE WHEN m.is_failed <> 0 THEN 1 ELSE 0 END) AS mis
                FROM messages m
                LEFT JOIN sessions s ON s.session_id = m.session_id
                WHERE m.role='bot'
                  AND {dt_expr} >= :s AND {dt_expr} < :e
                  {cond_lang}
                GROUP BY b
            """),
            {"s": s_str, "e": e_str, **bind_lang},
        ).mappings().all()

        # Top queries (user turns) — prefer intent, else trimmed message_text
        rows_top = cx.execute(
            text(f"""
                SELECT
                  COALESCE(NULLIF(m.intent,''), LEFT(TRIM(m.message_text), 80)) AS label,
                  COUNT(*) AS c
                FROM messages m
                LEFT JOIN sessions s ON s.session_id = m.session_id
                WHERE m.role='user'
                  AND {dt_expr} >= :s AND {dt_expr} < :e
                  {cond_lang}
                GROUP BY label
                ORDER BY c DESC
                LIMIT 10
            """),
            {"s": s_str, "e": e_str, **bind_lang},
        ).mappings().all()

    # ----- OPTIONAL DOWNLOAD (inside the same API) -----
    if download and download.lower() in {"top", "top_queries"}:
        buf = io.BytesIO()
        wb = xlsxwriter.Workbook(buf, {"in_memory": True})
        ws = wb.add_worksheet("Top Queries")
        hdr = wb.add_format({"bold": True, "bg_color": "#E6F2F5", "border": 1})
        cell = wb.add_format({"border": 1, "text_wrap": True})
        ws.write(0, 0, "FAQ", hdr)
        ws.write(0, 1, "Count", hdr)
        r = 1
        for row in rows_top:
            ws.write(r, 0, (row["label"] or "").strip(), cell)
            ws.write_number(r, 1, int(row["c"] or 0), cell)
            r += 1
        ws.set_column(0, 0, 80)
        ws.set_column(1, 1, 12)
        wb.close()
        buf.seek(0)
        fname = f"top_queries_{(lang_norm or 'all')}_{view}.xlsx"
        return StreamingResponse(
            buf,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )

    # ----- Normal JSON response -----
    return {
        "window": {
            "view": view,
            "year": year, "month": month, "week": week,
            "start_utc": start_utc.isoformat() + "Z",
            "end_utc":   end_utc.isoformat() + "Z",
            "lang": lang_norm,
            "active_window_seconds": aw,
        },
        "tiles": {
            "total_users": int(total_users),
            "active_users": int(active_users),
            "chats": int(chats_total),
            "understood_pct": understood_pct,
            "positive_ratings": int(positive_ratings),
        },
        "series": {
            "chats":               expand_simple(rows_chats),
            "new_users":           expand_simple(rows_new_users),
            "understood_vs_mis":   expand_um(rows_um),
            "top_queries":         [{"label": r["label"], "value": int(r["c"])} for r in rows_top],
        },
    }



@app.get("/admin/users")
def users_list(
    status: UserStatusFilter = "all",           # active | inactive | all
    sort: str = "name_asc",                     # name_asc | name_desc | active | inactive
    limit: int = 20,
    offset: int = 0,
    q: Optional[str] = None,
    export: int = 0,
    _: str = Depends(admin_guard),
):
    """
    Users list (allowlist) + conversations.
    - Rows come from project_members (your allow-listed “members”).
    - conversations = total messages for the mapped chat user (pm.chat_user_id)
      counting BOTH user and bot messages across all time.
    - If chat_user_id is NULL or unmapped, conversations will be 0.
    - Supports status filter, search, sort, pagination, and Excel export (export=1).
    """
 
    limit  = max(1, min(limit, 100))
    offset = max(0, offset)
 
    wheres = []
    params: dict = {}
 
    if status == "active":
        wheres.append("pm.is_active = 1")
    elif status == "inactive":
        wheres.append("pm.is_active = 0")
 
    if q:
        wheres.append("(pm.name LIKE :q OR pm.email LIKE :q)")
        params["q"] = f"%{q.strip()}%"
 
    where_sql = ("WHERE " + " AND ".join(wheres)) if wheres else ""
 
    # sorting
    order_sql = "pm.name ASC"
    if sort == "name_desc":
        order_sql = "pm.name DESC"
    elif sort == "active":
        order_sql = "pm.is_active DESC, pm.name ASC"
    elif sort == "inactive":
        order_sql = "pm.is_active ASC, pm.name ASC"
 
    # conversations by mapped chat user_id (pm.chat_user_id)
    # we aggregate messages via sessions.user_id
    conversations_cte = """
        SELECT
          s.user_id           AS chat_user_id,
          COUNT(*)            AS msg_cnt
        FROM sessions s
        JOIN messages m
          ON m.session_id = s.session_id
        GROUP BY s.user_id
    """
 
    # base query – keep your member fields + join to conversations
    sql_items_base = f"""
        WITH conv AS (
          {conversations_cte}
        )
        SELECT
          pm.id,
          pm.name,
          pm.email,
          pm.is_active,
          COALESCE(conv.msg_cnt, 0) AS conversations
        FROM project_members pm
        LEFT JOIN conv
          ON conv.chat_user_id = pm.chat_user_id
        {where_sql}
        ORDER BY {order_sql}
    """
 
    sql_count = f"SELECT COUNT(*) FROM project_members pm {where_sql}"
 
    if not export:
        # JSON mode with pagination
        sql_paginated = sql_items_base + " LIMIT :lim OFFSET :off"
        with ENGINE.begin() as cx:
            rows = cx.execute(text(sql_paginated), {**params, "lim": limit, "off": offset}).mappings().all()
            total_count = cx.execute(text(sql_count), params).scalar() or 0
            total_active_count = cx.execute( text("SELECT COUNT(*) FROM project_members WHERE is_active = 1") ).scalar() or 0
            total_inActive_count = cx.execute( text("SELECT COUNT(*) FROM project_members WHERE is_active = 0") ).scalar() or 0
        return {
            "total_count": int(total_count),
            "total_active_count": int(total_active_count),
            "total_inActive_count": int(total_inActive_count),
            "limit": limit,
            "offset": offset,
            "items": [
                {
                    "id": r["id"],
                    "name": r["name"],
                    "email": r["email"],
                    "is_active": int(r["is_active"] or 0),
                    "conversations": int(r["conversations"] or 0),
                } for r in rows
            ],
        }
 
    # Export mode (Excel)
    import io, xlsxwriter
    MAX_EXPORT = 50000
    sql_export = sql_items_base + f" LIMIT {MAX_EXPORT}"
 
    with ENGINE.begin() as cx:
        rows = cx.execute(text(sql_export), params).mappings().all()
        total_count = cx.execute(text(sql_count), params).scalar() or 0
 
    buf = io.BytesIO()
    wb = xlsxwriter.Workbook(buf, {"in_memory": True})
    ws = wb.add_worksheet("Users")
 
    fmt_hdr = wb.add_format({"bold": True, "bg_color": "#E6F2F5", "border": 1})
    fmt_txt = wb.add_format({"border": 1})
    fmt_num = wb.add_format({"border": 1, "num_format": "0"})
 
    headers = ["ID", "Name", "Email", "Status", "Conversations"]
    for c, h in enumerate(headers):
        ws.write(0, c, h, fmt_hdr)
 
    for r_idx, r in enumerate(rows, start=1):
        ws.write(r_idx, 0, int(r["id"]), fmt_num)
        ws.write(r_idx, 1, r["name"] or "", fmt_txt)
        ws.write(r_idx, 2, r["email"] or "", fmt_txt)
        ws.write(r_idx, 3, "Active" if int(r["is_active"] or 0) == 1 else "Inactive", fmt_txt)
        ws.write(r_idx, 4, int(r["conversations"] or 0), fmt_num)
 
    ws.set_column(0, 0, 8)
    ws.set_column(1, 1, 26)
    ws.set_column(2, 2, 30)
    ws.set_column(3, 3, 12)
    ws.set_column(4, 4, 16)
 
    ws.write(0, len(headers) + 2, "Total (filtered):", fmt_hdr)
    ws.write(0, len(headers) + 3, int(total_count), fmt_num)
 
    wb.close()
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="users_export.xlsx"'},
    )


# ----------------------------------CHATS (ADMIN DASHBOARD)----------------------------------

from user_manage import get_paginated_all_chats, export_all_sessions, export_all_messages, get_filtered_chats_, list_all_messages_  

@app.get("/admin/allchats")
def get_all_chats(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    user_id: str | None = Query(None, description="User email ID"),
    from_date: date | None = Query(None, description="YYYY-MM-DD (inclusive)"),
    to_date: date | None = Query(None, description="YYYY-MM-DD (inclusive)"),
    _: str = Depends(admin_guard),
):
    # ---- date range ----
    from_dt = datetime.combine(from_date, datetime.min.time()) if from_date else None
    to_dt = datetime.combine((to_date + timedelta(days=1)), datetime.min.time()) if to_date else None

    canon_uid: str | None = None
    print("user_id>>", user_id)
    if user_id:
        email = user_id.strip()

        with ENGINE.begin() as cx:
            # Check if the email exists in users table
            canon_uid = cx.execute(
                text("SELECT user_id FROM users WHERE email = :email LIMIT 1"),
                {"email": email},
            ).scalar()

            # If not found, throw error
            if not canon_uid:
                return {
                    "page": page,
                    "page_size": page_size,
                    "total_pages": 0,
                    "total_sessions": 0,
                    "data": [],
                }

    # Debug log
    print("Resolved user_id (canonical):", canon_uid)

    # ---- delegate to manager ----
    return get_paginated_all_chats(
        page=page,
        page_size=page_size,
        from_dt=from_dt,
        to_dt=to_dt,
        user_id=canon_uid,  # None => no user filter
    )


@app.get("/admin/export_sessions")
async def export_sessions_to_csv(_: str = Depends(admin_guard),):
    csv_data =  export_all_sessions()
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=sessions.csv"}
    )

@app.get("/admin/export_messages")
async def export_messages_to_csv(session_id: str, _: str = Depends(admin_guard),):
    csv_data, title =  export_all_messages(session_id)
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=chats_{title}.csv"}
    )

@app.get("/admin/export_top_queries")
def export_top_queries_excel(
    view: Granularity = "weekly",
    year: int | None = None,
    month: int | None = None,
    week: int | None = None,
    lang: str | None = Query(None, description="en | ja"),
    limit: int = Query(50, ge=1, le=500),
    active_window_seconds: int = Query(120, ge=5, le=3600),  # kept for parity with summary
    _: str = Depends(admin_guard),
):
    """
    Export 'Most Asked Queries' as Excel with 2 columns:
    - FAQ  (message_text shown in the tile)
    - Count
    Matches the Summary tile logic (date window + optional lang).
    """

    # 1) Time window (same helper you already use)
    start_dt, end_dt = _window_for(view=view, year=year, month=month, week=week)  # returns datetimes

    # 2) Optional language condition (same semantics as summary)
    cond_lang = " AND s.lang = :lang" if (lang and _norm_lang(lang)) else ""
    params = {
        "start": start_dt,
        "end": end_dt,
        "limit": limit,
    }
    if cond_lang:
        params["lang"] = _norm_lang(lang)

    # 3) Query = same as top-queries (role='user' only)
    sql = text(f"""
        SELECT
            m.message_text AS label,
            COUNT(*)       AS value
        FROM messages m
        LEFT JOIN sessions s ON s.session_id = m.session_id
        WHERE m.role = 'user'
          AND m.created_utc >= :start
          AND m.created_utc <  :end
          {cond_lang}
        GROUP BY m.message_text
        ORDER BY value DESC
        LIMIT :limit
    """)

    with ENGINE.begin() as cx:
        rows = cx.execute(sql, params).mappings().all()

    # 4) Build XLSX in-memory (2 columns: FAQ, Count)
    import io, xlsxwriter
    buf = io.BytesIO()
    wb = xlsxwriter.Workbook(buf, {"in_memory": True})
    ws = wb.add_worksheet("Most Asked")

    hdr = wb.add_format({"bold": True, "bg_color": "#E6F2F5", "border": 1})
    cell = wb.add_format({"border": 1, "text_wrap": True})

    ws.write(0, 0, "FAQ", hdr)
    ws.write(0, 1, "Count", hdr)

    r = 1
    for row in rows:
        # keep exactly what the tile shows
        label = (row["label"] or "").strip()
        value = int(row["value"] or 0)
        ws.write(r, 0, label, cell)
        ws.write_number(r, 1, value, cell)
        r += 1

    ws.set_column(0, 0, 80)  # FAQ width
    ws.set_column(1, 1, 12)  # Count width

    wb.close()
    buf.seek(0)
    filename = f"top_queries_{( _norm_lang(lang) or 'all')}_{view}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

@app.get("/admin/chats/filter")
def get_filtered_chats(
    chat_id: str | None = Query(None, description="Optional session_id to filter a single chat"),
    from_date: date = Query(..., description="YYYY-MM-DD (inclusive)"),
    to_date: date = Query(..., description="YYYY-MM-DD (inclusive)"),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    _: str = Depends(admin_guard),
):
    # convert date range [from_date, to_date] into datetimes (inclusive end)
    from_dt = datetime.combine(from_date, datetime.min.time())
    to_dt   = datetime.combine(to_date + timedelta(days=1), datetime.min.time())

    # call the manager function you imported
    return get_filtered_chats_(chat_id, to_dt, from_dt, page=page, page_size=page_size)

@app.get("/admin/get_all_messages")
def list_all_messages(
    chat_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=200),
    status: str = Query("all", description="all | success | failed"),
    _: str = Depends(admin_guard),
):
    st = (status or "all").strip().lower()
    if st not in ("all", "success", "failed"):
        st = "all"
    return list_all_messages_(str(chat_id), page=page, page_size=page_size, status=st)

@app.post("/auth/callback", response_model=AuthResponse)
def auth_callback(ui: UserInfoIn):
    # prefer real email if provided
    email = ui.preferredUsername or (ui.email if (ui.email and "@" in ui.email) else None)
    auth_sub = ui.user
    if not (email or auth_sub):
        raise HTTPException(400, "Missing both email and auth_sub from userinfo")

    user_id = upsert_user_return_id(email=email, auth_sub=auth_sub)
    token = create_jwt(user_id=user_id, email=email, auth_sub=auth_sub)
    return AuthResponse(access_token=token, user_id=user_id, email=email)


 # ----------  Pydantic model for the IdP "userinfo"  ----------
class UserInfoIn(BaseModel):
    # Typical fields seen from your earlier example
    user: Optional[str] = None                 # opaque subject from IdP (e.g., "xKReAO2gYJO_...")
    email: Optional[str] = None                # may be GUID in some IdPs; we prefer preferredUsername
    preferredUsername: Optional[str] = None    # real email in your case (e.g., "sumanth@tbdir.net")


# ----------  API: upsert user from userinfo  ----------
@app.post("/auth/create_user", response_model=UserUpsertOutV2)
def upsert_user_from_userinfo(ui: UserInfoIn):
    if not ui.email:
        raise HTTPException(status_code=400, detail="userinfo.email is required to map into users.user_id")

    user_pk   = ui.email                 # users.user_id (GUID/UUID style)
    email_col = ui.preferredUsername     # users.email (real email)
    auth_sub  = ui.user                  # users.auth_sub

    with ENGINE.begin() as cx:
        res = cx.execute(
            text("""
                INSERT INTO users (user_id, email, auth_sub, first_seen_utc, last_seen_utc)
                VALUES (:uid, :email, :sub, UTC_TIMESTAMP(), UTC_TIMESTAMP())
                ON DUPLICATE KEY UPDATE
                  email = VALUES(email),
                  auth_sub = COALESCE(VALUES(auth_sub), auth_sub),
                  last_seen_utc = UTC_TIMESTAMP()
            """),
            {"uid": user_pk, "email": email_col, "sub": auth_sub},
        )
        created = (res.rowcount == 1)

        # NEW: fetch role from project_members using real email
        role_val = None
        if email_col:
            role_val = _get_member_role(email_col)  # uses LOWER(email) = :em internally

    return UserUpsertOutV2(
        ok=True,
        user_id=user_pk,
        email=email_col,
        auth_sub=auth_sub,
        created=created,
        role=role_val,     # <-- FE can read this directly
    )


import uvicorn

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
