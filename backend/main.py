import os
import re
import uuid
import json
import difflib
import unicodedata
from typing import Optional, Literal, List
from pathlib import Path
from html import escape
import time
import base64
import io
import csv
from datetime import datetime, date, timedelta
import calendar


from fastapi import FastAPI, Query, HTTPException, Header, Depends
from fastapi import Response
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from dotenv import load_dotenv
import io, csv

from app.flow_handler_en import ChatFlowHandler as ENFlowHandler
from app.flow_handler_jp import ChatFlowHandler as JPFlowHandler
from app.schemas import (
    CategoriesResponse,
    SubcategoriesResponse,
    QuestionsResponse,
    AnswerResponse,
    FlowRequest,
)
# from app.db_utils import insert_message, _resolve_ids
from fastapi import FastAPI, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr
from typing import Optional, Literal
from enum import Enum

# Azure + Suggest
from azure_qna import query_kb, QnAError
from suggest import index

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


# --- .env ---
ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(ENV_PATH)

# ===== Env =====#00AA44
DEFAULT_LANG = os.getenv("DEFAULT_LANG", "en")

AZURE_QNA_ENDPOINT   = os.getenv("AZURE_QNA_ENDPOINT", "").rstrip("/")
AZURE_QNA_KEY        = os.getenv("AZURE_QNA_KEY", "")
AZURE_QNA_PROJECT_EN = os.getenv("AZURE_QNA_PROJECT_EN", "")
AZURE_QNA_PROJECT_JP = os.getenv("AZURE_QNA_PROJECT_JP", "")
AZURE_QNA_DEPLOYMENT = os.getenv("AZURE_QNA_DEPLOYMENT", "production")

CONFIDENCE_THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.60"))
TOP_K                = int(os.getenv("TOP_K", "3"))
ALLOWED_ORIGINS      = os.getenv("ALLOWED_ORIGINS", "*")

# Resolve TSV paths relative to this file (so 'data/...' works from anywhere)
BASE_DIR = Path(__file__).resolve().parent
def _resolve(p: str) -> str:
    if not p:
        return ""
    p = p.strip()
    return p if p.startswith("/") else str((BASE_DIR / p).resolve())

SUGGEST_TSV_EN = _resolve(os.getenv("SUGGEST_TSV_EN", ""))
SUGGEST_TSV_JP = _resolve(os.getenv("SUGGEST_TSV_JP", ""))

# ===== App =====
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
            index.load_tsv(SUGGEST_TSV_EN, "en")
        if SUGGEST_TSV_JP:
            index.load_tsv(SUGGEST_TSV_JP, "ja")
    except Exception as e:
        print("[startup] suggest load error:", e)

# ===== Models =====
class AskRequest(BaseModel):
    question: str = Field(..., min_length=1)
    # FE may send "jp" → accept and normalize to "ja"
    lang: Optional[Literal["en", "ja", "jp"]] = None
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


# --- Sessions/Feedback models ---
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
    message_id: int                 # Messages.id (typically bot response row)
    rating: int = Field(..., ge=-1, le=1)  # -1 (down), 0 (neutral), 1 (up)
    comments: str | None = None

# --- Flow POST model ---
class FlowRequest(BaseModel):
    lang: Literal["en", "ja"]
    category: Optional[str] = None
    subcategory: Optional[str] = None
    question: Optional[str] = None

# --- ADMIN models ---

class Role(str, Enum):
    super_admin = "super_admin"
    admin = "admin"
    member = "member"

class MemberIn(BaseModel):                   # <-- yeh "MemberIn" error fix karega
    name: str
    email: EmailStr
    role: Optional[Role] = Role.member
    is_active: bool = True    

# ========= Combined activate/deactivate endpoint =========

class MemberStatusIn(BaseModel):
    is_active: Literal[0, 1]
    

# ===== Helpers =====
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


# ===== Admin guard & members list =====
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

# ---------- HTML answer preparation (pass-through) ----------
REPLACE_INPUT_TEXT = os.getenv("REPLACE_INPUT_TEXT", "true").lower() == "true"
ADD_Q_WRAPPER      = os.getenv("ADD_Q_WRAPPER", "false").lower() == "true"

_q_prefix_re = re.compile(r'^\s*<b>\s*Q\)\s*', flags=re.IGNORECASE)

def _decode_if_html64(s: str) -> str:
    if not isinstance(s, str):
        return s or ""
    t = s.strip()

    # agar poori string quotes me hai to unhe hata do
    if (t.startswith('"') and t.endswith('"')) or (t.startswith("'") and t.endswith("'")):
        t = t[1:-1].strip()

    # HTML64 marker kahin bhi ho, nikaal lo
    idx = t.find("HTML64:")
    if idx != -1:
        payload = t[idx + len("HTML64:"):].strip()
        # trailing quotes hatado
        if (payload.startswith('"') and payload.endswith('"')) or (payload.startswith("'") and payload.endswith("'")):
            payload = payload[1:-1].strip()
        # base64 padding fix
        pad = (-len(payload)) % 4
        if pad:
            payload += "=" * pad
        try:
            return base64.b64decode(payload.encode("utf-8")).decode("utf-8", "ignore")
        except Exception:
            # decode fail to original text chhod do
            return s
    return s


def prepare_html_answer(user_q: str, answer_html: str) -> str:
    """
    - HTML64 ko decode karke EXACT HTML nikaalta hai
    - {{input.text}} ko safe user q se replace karta hai agar toggle on ho
    - Optional Q) wrapper agar toggle on ho
    """
    s = _decode_if_html64(answer_html)
    final_html = (s or "").strip()

    if REPLACE_INPUT_TEXT and "{{input.text}}" in final_html:
        final_html = final_html.replace("{{input.text}}", escape(user_q))

    if ADD_Q_WRAPPER and not _q_prefix_re.match(final_html):
        final_html = f'<b>Q) {escape(user_q)}</b><p></p>' + final_html

    return final_html


# =================== Insights: Summary (STEP 1) ===================

Granularity = Literal["weekly", "monthly", "yearly"]

def _utc_now() -> datetime:
    return datetime.utcnow()

def _window_for(
    view: Granularity = "weekly",
    year: Optional[int] = None,
    month: Optional[int] = None,
    week: Optional[int] = None,
) -> tuple[datetime, datetime]:
    """Return [start_utc, end_utc) for weekly/monthly/yearly. Default = current ISO week."""
    today = _utc_now().date()

    if view == "yearly":
        y = year or today.year
        start_d = date(y, 1, 1)
        end_d   = date(y + 1, 1, 1)

    elif view == "monthly":
        y = year or today.year
        m = month or today.month
        start_d = date(y, m, 1)
        last = calendar.monthrange(y, m)[1]
        end_d = date(y, m, last) + timedelta(days=1)

    else:  # weekly (default)
        if year and week:
            start_d = date.fromisocalendar(year, week, 1)  # Monday
        else:
            start_d = today - timedelta(days=today.weekday())
        end_d = start_d + timedelta(days=7)

    return (
        datetime.combine(start_d, datetime.min.time()),
        datetime.combine(end_d,   datetime.min.time()),
    )

# ===== Endpoints =====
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

# =================== Sessions API ===================

@app.post("/sessions/new", response_model=NewSessionOut)
def sessions_new(x_user_id: Optional[str] = Header(default=None)):
    """
    Create a new session id for the (possibly anonymous) user.
    """
    user_id, session_id = _resolve_ids(x_user_id, None)
    return {"session_id": session_id}

@app.get("/sessions")
def sessions_list(x_user_id: Optional[str] = Header(default=None), limit: int = 50, offset: int = 0):
    """
    List recent sessions for the user (sidebar).
    """
    user_id, _ = _resolve_ids(x_user_id, None)
    return {"items": _list_sessions(user_id, limit, offset)}

@app.get("/sessions/{session_id}/messages", response_model=dict)
def sessions_messages(session_id: str, x_user_id: Optional[str] = Header(default=None), limit: int = 500):
    """
    Load messages for a session.
    """
    user_id, _ = _resolve_ids(x_user_id, session_id)
    items = _get_messages(session_id, user_id, limit)
    return {"items": items}

@app.post("/sessions/{session_id}/end")
def sessions_end(session_id: str, x_user_id: Optional[str] = Header(default=None)):
    """
    Mark session as ended (optional UX).
    """
    user_id, _ = _resolve_ids(x_user_id, session_id)
    _end_session(session_id, user_id)
    return {"ok": True}

@app.delete("/sessions/{session_id}")
def sessions_delete(session_id: str, x_user_id: Optional[str] = Header(default=None)):
    """
    Hard delete a session and its messages.
    """
    user_id, _ = _resolve_ids(x_user_id, session_id)
    with ENGINE.begin() as cx:
        cx.execute(text("DELETE FROM messages WHERE session_id=:sid AND user_id=:uid"),
                   {"sid": session_id, "uid": user_id})
        cx.execute(text("DELETE FROM sessions WHERE session_id=:sid AND user_id=:uid"),
                   {"sid": session_id, "uid": user_id})
    return {"ok": True}


# =================== QnA: ask (session-aware) ===================
@app.post("/ask", response_model=AskResponse)
def ask(
    req: AskRequest,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None),
):
    # ensure user & session rows
    user_id, session_id = _resolve_ids(x_user_id, x_session_id)

    # 1) log user message
    insert_message(session_id, user_id, role="user", text_msg=req.question)

    # hooks: non-blocking
    try:
        ensure_title_from_first_user_msg(session_id)
        update_session_activity(session_id)
    except Exception:
        pass

    proj = pick_project(req.lang)

    # --- METRICS TIMER START ---
    t0 = time.perf_counter()

    try:
        # Azure CQA call
        raw = query_kb(
            question=req.question,
            project_name=proj,
            # TOP_K is your global; ensure we request at least that many
            top=max(req.top, TOP_K)
        )
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
    except QnAError:
        # upstream error → single fallback
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        bot_mid = insert_message(
            session_id, user_id, role="bot",
            text_msg="Service temporarily unavailable. Please try again.",
            is_failed=True
        )
        _update_msg_metrics(bot_mid, elapsed_ms, 0)
        try:
            update_session_activity(session_id)
        except Exception:
            pass
        return AskResponse(mode="fallback", answer="Service temporarily unavailable. Please try again.", message_id=bot_mid)

    # --- Single decision path: answer vs fallback ---
    answers = (raw or {}).get("answers") or []
    results_cnt = len(answers)

    best = answers[0] if answers else {}
    ans_html_raw = (best.get("answer") or "")
    conf = float(best.get("confidenceScore") or 0.0)
    src = best.get("source")

    # Low-confidence → fallback
    if conf < CONFIDENCE_THRESHOLD:
        fb_msg = "Sorry, I couldn't find a confident answer. Please rephrase or add more detail."
        bot_mid = insert_message(
            session_id, user_id, role="bot",
            text_msg=fb_msg,
            is_failed=True, answer_source=src, confidence=conf
        )
        _update_msg_metrics(bot_mid, elapsed_ms, results_cnt)
        try:
            update_session_activity(session_id)
        except Exception:
            pass
        return AskResponse(mode="fallback", answer=fb_msg, message_id=bot_mid)

    # ----- SUCCESS -----
    # Decode HTML64 (+ placeholder replace, optional wrapper) → EXACT HTML out
    ans_final_html = prepare_html_answer(req.question, ans_html_raw)

    bot_mid = insert_message(
        session_id, user_id, role="bot",
        text_msg=ans_final_html, answer_source=src, confidence=conf, is_failed=False
    )
    _update_msg_metrics(bot_mid, elapsed_ms, results_cnt)

    try:
        update_session_activity(session_id)
    except Exception:
        pass

    return AskResponse(mode="answer", answer=ans_final_html, confidence=conf, source=src, message_id=bot_mid)



# =================== Suggest ===================
@app.get("/suggest")
def suggest(q: str = Query(..., min_length=1), lang: str = "en", k: int = 5):
    lang = _norm_lang(lang)   # ensure "jp" hits Japanese pool
    return {"items": index.suggest(q, lang, k)}

@app.post("/suggest/reload")
def suggest_reload():
    if SUGGEST_TSV_EN:
        index.load_tsv(SUGGEST_TSV_EN, "en")
    if SUGGEST_TSV_JP:
        index.load_tsv(SUGGEST_TSV_JP, "ja")
    return {
        "ok": True,
        "en_count": len(index.q_by_lang.get("en", [])),
        "jp_count": len(index.q_by_lang.get("ja", [])),
    }


# =================== Flow (GET) ===================
@app.get("/categories", response_model=CategoriesResponse)
def get_categories(
    lang: str = "en",
    active_id: Optional[str] = None,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None)
):
    user_id, session_id = _resolve_ids(x_user_id, x_session_id)
    insert_message(session_id, user_id, role="user", text_msg="show categories")

    handler = get_handler(lang)
    data = handler.get_categories()

    buttons = []
    for btn in data["buttons"]:
        btn_copy = btn.copy()
        btn_copy["selected"] = btn["id"] == active_id
        buttons.append(btn_copy)

    insert_message(session_id, user_id, role="bot", text_msg=f"Available categories: {[b['label'] for b in buttons]}")

    return CategoriesResponse(
        global_description=data.get("global_description", ""),
        categories=buttons
    )


@app.get("/subcategories", response_model=SubcategoriesResponse)
def get_subcategories(
    category: str,
    lang: str = "en",
    active_id: Optional[str] = None,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None)
):
    user_id, session_id = _resolve_ids(x_user_id, x_session_id)
    insert_message(session_id, user_id, role="user", text_msg=f"{category}")

    handler = get_handler(lang)
    data = handler.get_subcategories(category)
    if not data["buttons"]:
        raise HTTPException(status_code=404, detail=f"No subcategories found for category '{category}'")

    buttons = []
    for btn in data["buttons"]:
        btn_copy = btn.copy()
        btn_copy["selected"] = btn["id"] == active_id
        buttons.append(btn_copy)

    insert_message(session_id, user_id, role="bot", text_msg=f"Available subcategories: {[b['label'] for b in buttons]}")

    return SubcategoriesResponse(
        sub_category_description=data.get("sub_category_description", ""),
        subcategories=buttons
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
    user_id, session_id = _resolve_ids(x_user_id, x_session_id)
    insert_message(session_id, user_id, role="user", text_msg=f"{subcategory}")

    handler = get_handler(lang)
    data = handler.get_questions(category, subcategory)
    if not data["buttons"]:
        raise HTTPException(status_code=404, detail=f"No questions found for category '{category}' and subcategory '{subcategory}'")

    buttons = []
    for btn in data["buttons"]:
        btn_copy = btn.copy()
        btn_copy["selected"] = btn["id"] == active_id
        buttons.append(btn_copy)

    insert_message(session_id, user_id, role="bot", text_msg=f"Available questions: {[b['label'] for b in buttons]}")

    return QuestionsResponse(
        description=data.get("description", ""),
        questions=buttons
    )


@app.get("/answer", response_model=AnswerResponse)
def get_answer(
    question: str,
    lang: str = "en",
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None)
):
    user_id, session_id = _resolve_ids(x_user_id, x_session_id)
    insert_message(session_id, user_id, role="user", text_msg=f"Get answer for: {question}")

    handler = get_handler(lang)
    data = handler.get_answer(question)
    if data["answer"] == "Not found":
        raise HTTPException(status_code=404, detail="No answer found for the question")

    insert_message(session_id, user_id, role="bot", text_msg=data["answer"])

    return AnswerResponse(
        answer_html=data["answer"],
        matched_question=data["question"]
    )


# =================== Flow (POST wrappers) ===================
@app.post("/flow/categories", response_model=CategoriesResponse)
def post_categories(req: FlowRequest):
    return get_categories(lang=req.lang or "en", active_id=req.active_id)


@app.post("/flow/subcategories", response_model=SubcategoriesResponse)
def post_subcategories(req: FlowRequest):
    if not req.category:
        raise HTTPException(status_code=400, detail="category is required")
    return get_subcategories(category=req.category, lang=req.lang or "en", active_id=req.active_id)


@app.post("/flow/questions", response_model=QuestionsResponse)
def post_questions(req: FlowRequest):
    if not req.category or not req.subcategory:
        raise HTTPException(status_code=400, detail="category and subcategory are required")
    return get_questions(category=req.category, subcategory=req.subcategory, lang=req.lang or "en", active_id=req.active_id)


@app.post("/flow/answer", response_model=AnswerResponse)
def post_answer(req: FlowRequest):
    if not req.question:
        raise HTTPException(status_code=400, detail="question is required")
    return get_answer(question=req.question, lang=req.lang or "en")

# =================== Diagnostics ===================
@app.get("/diag/ping")
def diag_ping(q: str = "How do I apply for leave?", lang: str = "en", top: int = 1):
    proj = pick_project(lang)
    try:
        raw = query_kb(question=q, project_name=proj, top=top)
        return {"ok": True, "project_used": proj, "upstream": raw}
    except QnAError as e:
        return {"ok": False, "project_used": proj, "error": str(e)}

# =================== Feedback ===================
@app.post("/feedback")
def give_feedback(body: FeedbackIn, x_user_id: str | None = Header(default=None)):
    user_id, _ = _resolve_ids(x_user_id, None)
    # normalize to -1 / 0 / 1
    r = -1 if body.rating < 0 else (1 if body.rating > 0 else 0)
    insert_feedback(message_id=body.message_id, user_id=user_id, rating=r, comments=body.comments)
    return {"ok": True, "rating_saved": r}




@app.get("/history", response_model=HistoryResponse)
def get_history(user_id: Optional[str] = None, limit: int = 30, offset: int = 0):
    try:
        uid = user_id or "anonymous"
        items = list_recent_sessions(uid, limit=limit, offset=offset)
        return {"items": items, "total": len(items)}
    except Exception as e:
        print("[/history] error:", repr(e))
        raise HTTPException(status_code=500, detail="history_fetch_failed")
    


# ===== Admin guard & members list =====
    
from typing import Optional, Literal
from fastapi import Query

@app.get("/admin/members")
def admin_members_list(
    _: str = Depends(admin_guard),
    only_active: int = Query(0, ge=0, le=1),
    role: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None, max_length=80),
    status: Optional[int] = Query(default=None, ge=0, le=1),  # int, not Literal[0,1]
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    sort: Literal["added_utc","name"] = "added_utc",
    order: Literal["asc","desc"] = "desc",
):
    role = (role or "").strip().lower() or None
    if role and role not in ("super_admin","admin","member"):
        raise HTTPException(status_code=400, detail="invalid_role")

    # Back-compat: only_active=1 ⇒ status=1 (agar user ne status pass nahin kiya)
    if only_active and status is None:
        status = 1

    order_by = "name" if sort == "name" else "added_utc"
    order_dir = "ASC" if order == "asc" else "DESC"

    where = []
    params = {"limit": limit, "offset": offset}

    if role is not None:
        where.append("role = :role")
        params["role"] = role

    # 👇 yahi main fix hai
    if status is not None:                       # NOT: if status:
        where.append("is_active = :status")
        params["status"] = int(status)

    if q:
        where.append("(name LIKE CONCAT('%',:q,'%') OR email LIKE CONCAT('%',:q,'%'))")
        params["q"] = q

    where_sql = (" WHERE " + " AND ".join(where)) if where else ""
    sql = f"""
      SELECT id, name, email, role, is_active, added_by, added_utc
      FROM project_members
      {where_sql}
      ORDER BY {order_by} {order_dir}
      LIMIT :limit OFFSET :offset
    """
    with ENGINE.begin() as cx:
        rows = cx.execute(text(sql), params).mappings().all()
    return {"items": [dict(r) for r in rows], "count": len(rows)}

@app.post("/admin/members")
def admin_members_add(body: MemberIn, actor: str = Depends(super_guard)):
    """
    Add/update a project member (allowlist) and return minimal fields.
    Always (re)activate the member: is_active = 1
    """
    # sanitize
    name  = (getattr(body, "name", "") or "").strip()
    email = (getattr(body, "email", "") or "").strip().lower()
    role  = (getattr(body, "role", None) or "member").strip().lower()
    if role not in ("super_admin", "admin", "member"):
        raise HTTPException(status_code=400, detail="invalid_role")
    if not name or not email:
        raise HTTPException(status_code=400, detail="name and email are required")

    # NOTE: ignore body.is_active; we always set 1 on add/update
    # (remove any old line that re-derives is_active from body)

    # ensure actor exists in users table
    try:
        ensure_user(actor)
        added_by_userid = actor
    except Exception as e:
        print("[/admin/members] ensure_user failed:", repr(e))
        added_by_userid = None

    with ENGINE.begin() as cx:
        # check existing
        existed_id = cx.execute(
            text("SELECT id FROM project_members WHERE email=:e LIMIT 1"),
            {"e": email}
        ).scalar()

        # upsert -> INSERT is_active=1 ; UPDATE is_active=1
        try:
            cx.execute(
                text("""
                    INSERT INTO project_members (name, email, role, is_active, added_by)
                    VALUES (:n, :e, :r, 1, :ab) AS pm
                    ON DUPLICATE KEY UPDATE
                      name      = pm.name,
                      role      = pm.role,
                      is_active = 1,
                      added_by  = COALESCE(project_members.added_by, pm.added_by)
                """),
                {"n": name, "e": email, "r": role, "ab": added_by_userid}
            )
        except Exception as e:
            print("[/admin/members] alias upsert failed; fallback VALUES():", repr(e))
            cx.execute(
                text("""
                    INSERT INTO project_members (name, email, role, is_active, added_by)
                    VALUES (:n, :e, :r, 1, :ab)
                    ON DUPLICATE KEY UPDATE
                      name      = VALUES(name),
                      role      = VALUES(role),
                      is_active = 1,
                      added_by  = COALESCE(project_members.added_by, VALUES(added_by))
                """),
                {"n": name, "e": email, "r": role, "ab": added_by_userid}
            )

        # fetch minimal fields INCLUDING is_active
        row = cx.execute(
            text("""
                SELECT id, name, email, role, is_active
                FROM project_members
                WHERE email=:e
                LIMIT 1
            """),
            {"e": email}
        ).mappings().first()

    if not row:
        raise HTTPException(status_code=500, detail="upsert_failed")

    return {
        "ok": True,
        "created": (existed_id is None),
        "item": {
            "id": row["id"],
            "name": row["name"],
            "email": row["email"],
            "role": row["role"],
            "is_active": int(row["is_active"]),  # <- now 1
        },
    }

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


@app.get("/insights/failed:export")
def export_failed_conversations(
    _: str = Depends(admin_guard),                         # must be admin/super_admin
    level: Literal["message", "session"] = "message",
    format: Literal["xlsx", "csv"] = "xlsx",
    date_from: Optional[str] = None,                       # YYYY-MM-DD
    date_to: Optional[str] = None,                         # YYYY-MM-DD
    lang: Optional[str] = None,                            # e.g., 'en' or 'jp'
    limit: int = 200000                                    # cap to avoid memory blowups
):
    """
    Export failed conversations.
    Design: is_failed=1 marks the BOT fallback row; we also return the USER msg that triggered it.
    - level=message → one row per failed bot reply + its previous user msg
    - level=session → one row per session that has ≥1 failed bot reply (with aggregates)
    - date filters apply on the bot reply time (messages.created_utc for failed row)
    """

    # ---- date window (defaults to last 180 days if not provided) ----
    df = _parse_date(date_from)
    dt = _parse_date(date_to)
    if df and not dt:
        dt = datetime.utcnow()
    if not df and not dt:
        dt = datetime.utcnow()
        df = dt - timedelta(days=180)

    where = ["m_bot.is_failed = 1", "m_bot.role = 'bot'"]
    params = {"limit": limit}
    if df:
        where.append("m_bot.created_utc >= :from_utc")
        params["from_utc"] = df.strftime("%Y-%m-%d 00:00:00")
    if dt:
        where.append("m_bot.created_utc < :to_utc")
        params["to_utc"]   = dt.strftime("%Y-%m-%d 23:59:59")
    if lang:
        where.append("s.lang = :lang")
        params["lang"] = lang

    if level == "message":
        # One row per failed BOT reply + the USER message that triggered it
        sql = f"""
            SELECT
                m_bot.id             AS failed_message_id,
                m_bot.session_id     AS session_id,
                m_bot.user_id        AS user_id,
                s.title              AS session_title,
                s.lang               AS session_lang,

                u.message_text       AS trigger_user_message,
                u.created_utc        AS trigger_user_utc,

                m_bot.message_text   AS fallback_bot_message,
                m_bot.answer_source  AS answer_source,
                m_bot.confidence     AS confidence,
                m_bot.created_utc    AS bot_reply_utc

            FROM messages m_bot
            JOIN sessions s
              ON s.session_id = m_bot.session_id AND s.user_id = m_bot.user_id

            /* previous USER message in same session at/just before the bot reply */
            LEFT JOIN messages u
              ON u.id = (
                  SELECT m2.id
                  FROM messages m2
                  WHERE m2.session_id = m_bot.session_id
                    AND m2.user_id    = m_bot.user_id
                    AND m2.role       = 'user'
                    AND m2.created_utc <= m_bot.created_utc
                  ORDER BY m2.created_utc DESC, m2.id DESC
                  LIMIT 1
              )

            WHERE {" AND ".join(where)}
            ORDER BY m_bot.created_utc DESC
            LIMIT :limit
        """
        columns = [
            "failed_message_id","session_id","user_id","session_title","session_lang",
            "trigger_user_message","trigger_user_utc",
            "fallback_bot_message","answer_source","confidence","bot_reply_utc"
        ]

    else:  # level == "session"
        # One row per session having ≥1 failed bot reply
        # Also include total messages in that session via correlated subquery
        sql = f"""
            SELECT
                s.session_id                          AS session_id,
                s.user_id                             AS user_id,
                MAX(s.title)                          AS session_title,
                MAX(s.lang)                           AS session_lang,
                MIN(m_bot.created_utc)                AS first_fail_utc,
                MAX(m_bot.created_utc)                AS last_fail_utc,
                COUNT(*)                              AS failed_messages,
                (
                  SELECT COUNT(*) FROM messages mx
                  WHERE mx.session_id = s.session_id AND mx.user_id = s.user_id
                )                                     AS total_messages
            FROM messages m_bot
            JOIN sessions s
              ON s.session_id = m_bot.session_id AND s.user_id = m_bot.user_id
            WHERE {" AND ".join(where)}
            GROUP BY s.session_id, s.user_id
            ORDER BY last_fail_utc DESC
            LIMIT :limit
        """
        columns = [
            "session_id","user_id","session_title","session_lang",
            "first_fail_utc","last_fail_utc","failed_messages","total_messages"
        ]

    with ENGINE.begin() as cx:
        rows = cx.execute(text(sql), params).mappings().all()
        data = [tuple(r.get(col) for col in columns) for r in rows]

    # ---- filename ----
    date_tag = ""
    if df: date_tag += df.strftime("%Y%m%d")
    if dt: date_tag += f"-{dt.strftime('%Y%m%d')}"
    if not date_tag:
        date_tag = "all"
    fname = f"failed_{level}_{date_tag}.{format}"

    # ---- CSV ----
    if format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(columns)
        writer.writerows(data)
        return StreamingResponse(
            io.BytesIO(buf.getvalue().encode("utf-8-sig")),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'}
        )

    # ---- XLSX (fallback to CSV if xlsxwriter missing) ----
    try:
        import xlsxwriter  # ensure xlsxwriter>=3.2.0 installed
        out = io.BytesIO()
        wb = xlsxwriter.Workbook(out, {'in_memory': True})
        ws = wb.add_worksheet("failed")
        # header
        for j, h in enumerate(columns):
            ws.write(0, j, h)
        # rows
        for i, row in enumerate(data, start=1):
            for j, val in enumerate(row):
                ws.write(i, j, "" if val is None else val)
        wb.close()
        out.seek(0)
        return StreamingResponse(
            out,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'}
        )
    except Exception as e:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(columns)
        writer.writerows(data)
        fallback = f"failed_{level}_{date_tag}.csv"
        return StreamingResponse(
            io.BytesIO(buf.getvalue().encode("utf-8-sig")),
            media_type="text/csv",
            headers={
                "Content-Disposition": f'attachment; filename="{fallback}"',
                "X-Note": f"xlsx unavailable: {type(e).__name__}"
            }
        )
# =================== /Insights: Summary (STEP 1) ===================

@app.get("/insights/summary")
def insights_summary(
    view: Granularity = "weekly",          # default weekly
    year: Optional[int] = None,
    month: Optional[int] = None,
    week: Optional[int] = None,
    active_window_seconds: int = 15,      # we'll use this in Step 2 (active users)
    _: str = Depends(admin_guard),         # keep your guard; middleware later
):
    start_utc, end_utc = _window_for(view, year, month, week)

    # Use plain strings to avoid any timezone coercion by the driver
    s_str = start_utc.strftime('%Y-%m-%d %H:%M:%S')
    e_str = end_utc.strftime('%Y-%m-%d %H:%M:%S')

    # clamp snapshot window 5s..1h
    aw = max(5, min(active_window_seconds, 3600))

    # one param bag for all queries
    params = {"s": s_str, "e": e_str, "aw": aw}

    with ENGINE.begin() as cx:
        # STEP 1: Total Users = active members in project_members
        total_users = cx.execute(
            text("SELECT COUNT(*) FROM project_members WHERE is_active=1")
        ).scalar() or 0

        active_users = cx.execute(
            text("""
                SELECT COUNT(DISTINCT user_id)
                FROM messages
                WHERE role = 'user'
                    AND ts >= (NOW() - INTERVAL :secs SECOND)
            """),
            {"secs": max(5, min(active_window_seconds, 3600))},  # clamp 5s..1h
        ).scalar() or 0

        # 3) Chats = total messages in the selected window
        chats = cx.execute(
            text("""
                SELECT COUNT(*)
                FROM messages
                WHERE created_utc >= :s AND created_utc < :e
            """),
            {"s": start_utc, "e": end_utc},
        ).scalar() or 0    

        # 4) Understood %: only BOT replies inside the window
        row = cx.execute(
            text("""
                SELECT
                SUM(CASE WHEN is_failed = 0 THEN 1 ELSE 0 END) AS ok_cnt,
                COUNT(*)                                       AS bot_cnt
                FROM messages
                WHERE role = 'bot'
                AND COALESCE(created_utc, ts) >= :s
                AND COALESCE(created_utc, ts) <  :e
            """),
            params,
        ).mappings().first() or {}


        # 5) Positive ratings = feedback.rating > 0 in the window
        positive_ratings = cx.execute(
            text("""
                SELECT COUNT(*)
                FROM feedback
                WHERE rating > 0
                AND created_utc >= :s
                AND created_utc <  :e
            """),
            params,
        ).scalar() or 0

        ok_cnt  = int(row.get("ok_cnt") or 0)
        bot_cnt = int(row.get("bot_cnt") or 0)
        understood_pct = round((ok_cnt * 100.0 / bot_cnt), 2) if bot_cnt else 0.0    


    # Other tiles will be implemented in Steps 2..5
    return {
        "window": {
            "view": view, "year": year, "month": month, "week": week,
            "start_utc": start_utc.isoformat() + "Z",
            "end_utc":   end_utc.isoformat() + "Z",
            "active_window_seconds": active_window_seconds,
        },
        "tiles": {
            "total_users": int(total_users),            # STEP 1  
            "active_users": int(active_users),          # STEP 2
            "chats": int(chats),                        # STEP 3
            "understood_pct": understood_pct,           # STEP 4
            "positive_ratings": int(positive_ratings),  # STEP 5
        },
    }


import uvicorn

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
