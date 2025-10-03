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

from fastapi import FastAPI, Query, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from dotenv import load_dotenv

# Azure + Suggest
from azure_qna import query_kb, QnAError
from suggest import index

# DB utils
from sqlalchemy import text
from db import ENGINE, insert_message, ensure_user, ensure_session, insert_feedback, update_session_activity, ensure_title_from_first_user_msg, update_session_lang, list_recent_sessions

# --- .env ---
ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(ENV_PATH)

# ===== Env =====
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

class CategoriesResponse(BaseModel):
    global_description: str
    categories: List[str]

class SubcategoriesResponse(BaseModel):
    subcategories: List[str]
    sub_category_description: Optional[str] = None

class QuestionsResponse(BaseModel):
    description: str
    questions: List[str]

class AnswerResponse(BaseModel):
    answer_html: Optional[str] = None
    matched_question: Optional[str] = None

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

class FeedbackIn(BaseModel):
    message_id: int                 # Messages.id (typically bot response row)
    rating: int = Field(..., ge=0)  # clamp 0..5
    comments: str | None = None

# --- Flow POST model ---
class FlowRequest(BaseModel):
    lang: Literal["en", "ja"]
    category: Optional[str] = None
    subcategory: Optional[str] = None
    question: Optional[str] = None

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
            SELECT id, role, message_text, answer_source, confidence, is_failed, created_utc
            FROM messages
            WHERE session_id = :sid AND user_id = :uid
            ORDER BY id ASC
            LIMIT :lim
        """), {"sid": session_id, "uid": user_id, "lim": limit}).mappings().all()
        return [dict(r) for r in rows]

def load_flow_data(lang: str) -> List[dict]:
    try:
        file_suffix = "en" if lang.lower() == "en" else "jp"
        file_path = BASE_DIR / "data" / f"flow_{file_suffix}.json"
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"Error loading flow data for {lang}: {e}")
        return []

def load_faq_data(lang: str) -> dict:
    try:
        file_suffix = "en" if lang.lower() == "en" else "jp"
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

# ---------- HTML answer preparation (pass-through) ----------
REPLACE_INPUT_TEXT = os.getenv("REPLACE_INPUT_TEXT", "true").lower() == "true"
ADD_Q_WRAPPER      = os.getenv("ADD_Q_WRAPPER", "false").lower() == "true"

_q_prefix_re = re.compile(r'^\s*<b>\s*Q\)\s*', flags=re.IGNORECASE)

def prepare_html_answer(user_q: str, answer_html: str) -> str:
    """
    - Pass-through HTML from CQA
    - Optionally replace {{input.text}} with safe user question
    - Optionally add a 'Q) {question}' header (HTML) if enabled
    """
    final_html = (answer_html or "").strip()

    # Replace Cognigy-style placeholder if present
    if REPLACE_INPUT_TEXT and "{{input.text}}" in final_html:
        final_html = final_html.replace("{{input.text}}", escape(user_q))

    # Optionally prepend bold Q) line (kept OFF by default because v2 TSV already has no wrapper)
    if ADD_Q_WRAPPER and not _q_prefix_re.match(final_html):
        final_html = f'<b>Q) {escape(user_q)}</b><p></p>' + final_html

    return final_html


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
        raw = query_kb(
            question=req.question,
            project_name=proj,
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
        return AskResponse(mode="fallback", answer="Service temporarily unavailable. Please try again.")

    # --- Single decision path: answer vs fallback ---
    answers = (raw or {}).get("answers") or []
    results_cnt = len(answers)

    best = answers[0] if answers else {}
    ans_html_raw = (best.get("answer") or "")
    conf = float(best.get("confidenceScore") or 0.0)
    src = best.get("source")

    # Only two outcomes in your bot: answer OR fallback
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
        return AskResponse(mode="fallback", answer=fb_msg)

    # ----- SUCCESS -----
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

    return AskResponse(mode="answer", answer=ans_final_html, confidence=conf, source=src)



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
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None)
):
    user_id, session_id = _resolve_ids(x_user_id, x_session_id)
 
    # User action
    insert_message(session_id, user_id, role="user", text_msg="To start the search about HR queries, please type the short sentence in the search box or click on a related topic from the buttons below.")
 
    flow_data = load_flow_data(lang)
    if not flow_data:
        raise HTTPException(status_code=500, detail="Could not load flow data")
    categories = list(dict.fromkeys([item["category"] for item in flow_data]))
    global_description = flow_data[0].get("global_description", "")
 
    # Bot response
    insert_message(session_id, user_id, role="bot", text_msg=f"Here are the available categories: {categories}")
 
    return CategoriesResponse(global_description=global_description, categories=categories)
 
@app.get("/subcategories", response_model=SubcategoriesResponse)
def get_subcategories(
    category: str,
    lang: str = "en",
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None)
):
    user_id, session_id = _resolve_ids(x_user_id, x_session_id)
 
    # User action
    insert_message(session_id, user_id, role="user", text_msg=f"Show me the available subcategories for {category}")
 
    flow_data = load_flow_data(lang)
    category_items = [item for item in flow_data if item["category"] == category]
    if not category_items:
        raise HTTPException(status_code=404, detail=f"Category '{category}' not found")
    subcategories = list(dict.fromkeys([item["sub_category"] for item in category_items]))
    sub_category_description = category_items[0].get("sub_category_description", "")
 
    # Bot response
    insert_message(session_id, user_id, role="bot", text_msg=f"Here are the available subcategories: {subcategories}")
 
    return SubcategoriesResponse(subcategories=subcategories, sub_category_description=sub_category_description)
 
 
@app.get("/questions", response_model=QuestionsResponse)
def get_questions(
    category: str,
    subcategory: str,
    lang: str = "en",
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None)
):
    user_id, session_id = _resolve_ids(x_user_id, x_session_id)
 
    # User action
    insert_message(
        session_id,
        user_id,
        role="user",
        text_msg=f"Show me the available questions for {category} → {subcategory}"
    )
 
    flow_data = load_flow_data(lang)
    for item in flow_data:
        if item["category"] == category and item["sub_category"] == subcategory:
            questions = item.get("questions", [])
            description = item.get("description", "")
 
            # Bot response
            insert_message(session_id, user_id, role="bot", text_msg=f"Here are the available questions: {questions}")
 
            return QuestionsResponse(description=description, questions=questions)
 
    raise HTTPException(status_code=404, detail=f"No questions found for category '{category}' and subcategory '{subcategory}'")
 
 
@app.get("/answer", response_model=AnswerResponse)
def get_answer(
    question: str,
    lang: str = "en",
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None)
):
    user_id, session_id = _resolve_ids(x_user_id, x_session_id)
 
    # User action
    insert_message(session_id, user_id, role="user", text_msg=f"I want to know the answer for: {question}")
 
    faq_data = load_faq_data(lang)
    if not faq_data:
        raise HTTPException(status_code=500, detail="FAQ data not loaded")
 
    norm_q = normalize_text(question)
 
    # Try exact normalized match
    for faq_question, answer in faq_data.items():
        if normalize_text(faq_question) == norm_q:
            insert_message(session_id, user_id, role="bot", text_msg=answer)
            return AnswerResponse(answer_html=answer, matched_question=faq_question)
 
    # Try fuzzy match
    questions = list(faq_data.keys())
    norm_questions = [normalize_text(q) for q in questions]
    matches = difflib.get_close_matches(norm_q, norm_questions, n=1, cutoff=0.6)
 
    if matches:
        best_norm = matches[0]
        for fq, norm_fq in zip(questions, norm_questions):
            if norm_fq == best_norm:
                answer = faq_data[fq]
                insert_message(session_id, user_id, role="bot", text_msg=answer)
                return AnswerResponse(answer_html=answer, matched_question=fq)
 
    raise HTTPException(status_code=404, detail="No answer found for the question")
 
# =================== Flow (POST wrappers) ===================
@app.post("/flow/categories", response_model=CategoriesResponse)
def post_categories(req: FlowRequest):
    return get_categories(req.lang)
 
@app.post("/flow/subcategories", response_model=SubcategoriesResponse)
def post_subcategories(req: FlowRequest):
    if not req.category:
        raise HTTPException(status_code=400, detail="category is required")
    return get_subcategories(req.category, req.lang)
 
@app.post("/flow/questions", response_model=QuestionsResponse)
def post_questions(req: FlowRequest):
    if not req.category or not req.subcategory:
        raise HTTPException(status_code=400, detail="category and subcategory are required")
    return get_questions(req.category, req.subcategory, req.lang)
 
@app.post("/flow/answer", response_model=AnswerResponse)
def post_answer(req: FlowRequest):
    if not req.question:
        raise HTTPException(status_code=400, detail="question is required")
    return get_answer(req.question, req.lang)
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
    r = max(0, min(5, body.rating))
    insert_feedback(message_id=body.message_id, user_id=user_id, rating=r, comments=body.comments)
    return {"ok": True}


@app.get("/history", response_model=HistoryResponse)
def get_history(user_id: Optional[str] = None, limit: int = 30, offset: int = 0):
    try:
        uid = user_id or "anonymous"
        items = list_recent_sessions(uid, limit=limit, offset=offset)
        return {"items": items, "total": len(items)}
    except Exception as e:
        print("[/history] error:", repr(e))
        raise HTTPException(status_code=500, detail="history_fetch_failed")

