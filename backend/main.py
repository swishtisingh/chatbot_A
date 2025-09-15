import os
import json
import re
from typing import Optional, Literal, List
from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from dotenv import load_dotenv
from pathlib import Path

from azure_qna import query_kb, QnAError
from suggest import index

import difflib
import unicodedata

# --- load .env relative to THIS file ---
ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(ENV_PATH)

# === Env ===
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

# === App ===
app = FastAPI(title="HR Chatbot Backend", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if ALLOWED_ORIGINS == "*" else [o.strip() for o in ALLOWED_ORIGINS.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ===== Lang helpers (from version A) =====
def _norm_lang(v: Optional[str]) -> str:
    """
    Normalize FE values:
      - 'jp', 'jpn', 'ja-jp' => 'ja'
      - 'en', 'en-US'        => 'en'
      - else DEFAULT_LANG
    """
    l = (v or DEFAULT_LANG).lower()
    if l in ("ja", "jp", "jpn", "ja-jp"):
        return "ja"
    if l.startswith("en"):
        return "en"
    return DEFAULT_LANG

def pick_project(lang: Optional[str]) -> str:
    """Select Azure QnA project per language (ja -> JP project, else EN)."""
    nl = _norm_lang(lang)
    if nl == "ja" and AZURE_QNA_PROJECT_JP:
        return AZURE_QNA_PROJECT_JP
    return AZURE_QNA_PROJECT_EN

def _mask(s: str, keep: int = 4) -> str:
    if not s: return ""
    return (s[:keep] + "..." + s[-keep:]) if len(s) > keep*2 else "*" * len(s)

# ===== Suggest preload on startup (from version A) =====
@app.on_event("startup")
def _load_suggest():
    try:
        index.load_tsv(SUGGEST_TSV_EN, "en")
        index.load_tsv(SUGGEST_TSV_JP, "ja")  # keep 'ja' as key in index
    except Exception as e:
        print("[startup] suggest load error:", e)

# ===== Models =====
class AskRequest(BaseModel):
    question: str = Field(..., min_length=1)
    # Accept "jp" too; will be normalized to "ja"
    lang: Optional[Literal["en", "ja", "jp"]] = None
    top: int = TOP_K

class AskResponse(BaseModel):
    mode: Literal["answer", "fallback"]
    answer: Optional[str] = None         # markdown preserved
    confidence: Optional[float] = None
    source: Optional[str] = None

# ---- Flow/FAQ response models (from version B) ----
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

# --- POST flow request model ---
class FlowRequest(BaseModel):
    lang: Literal["en", "ja"]
    category: Optional[str] = None
    subcategory: Optional[str] = None
    question: Optional[str] = None


# ===== Content loaders (from version B, kept as-is) =====
def load_flow_data(lang: str) -> List[dict]:
    try:
        file_suffix = "en" if lang.lower() == "en" else "jp"
        file_path = Path(__file__).parent / "data" / f"flow_{file_suffix}.json"
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"Error loading flow data for {lang}: {e}")
        return []

def load_faq_data(lang: str) -> dict:
    try:
        file_suffix = "en" if lang.lower() == "en" else "jp"
        file_path = Path(__file__).parent / "data" / f"HR_FAQ_{file_suffix}.md"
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


# === Endpoints ===
@app.get("/health")
def health():
    return {"ok": True, "version": "1.0.0"}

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

@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest):
    proj = pick_project(req.lang)  # normalization inside
    try:
        raw = query_kb(
            question=req.question,
            project_name=proj,
            top=max(req.top, TOP_K)
        )
    except QnAError as e:
        print("AZURE_QNA_ERROR:", e)
        return AskResponse(mode="fallback", answer="Service temporarily unavailable. Please try again.")

    answers = raw.get("answers") or []
    if not answers:
        return AskResponse(mode="fallback", answer="No answer found. Please rephrase.")

    best = answers[0]
    ans = (best.get("answer") or "").strip()
    conf = float(best.get("confidenceScore") or 0.0)
    src = best.get("source")

    if conf < CONFIDENCE_THRESHOLD:
        return AskResponse(mode="fallback", answer="No confident answer found. Try refining your question.")

    return AskResponse(mode="answer", answer=ans, confidence=conf, source=src)

@app.get("/suggest")
def suggest(q: str = Query(..., min_length=1), lang: str = "en", k: int = 5):
    lang = _norm_lang(lang)   # ensure "jp" hits Japanese pool
    return {"items": index.suggest(q, lang, k)}

@app.post("/suggest/reload")
def suggest_reload():
    """
    Reload EN+JA suggestion TSVs at runtime (no restart needed).
    Use when you update files in ./data.
    """
    index.load_tsv(SUGGEST_TSV_EN, "en")
    index.load_tsv(SUGGEST_TSV_JP, "ja")
    return {
        "ok": True,
        "en_count": len(index.q_by_lang.get("en", [])),
        "jp_count": len(index.q_by_lang.get("ja", [])),
    }


# --- Flow GET endpoints ---
@app.get("/categories", response_model=CategoriesResponse)
def get_categories(lang: str = "en"):
    flow_data = load_flow_data(lang)
    if not flow_data:
        raise HTTPException(status_code=500, detail="Could not load flow data")
    categories = list(dict.fromkeys([item["category"] for item in flow_data]))
    global_description = flow_data[0].get("global_description", "")
    return CategoriesResponse(global_description=global_description, categories=categories)

@app.get("/subcategories", response_model=SubcategoriesResponse)
def get_subcategories(category: str, lang: str = "en"):
    flow_data = load_flow_data(lang)
    category_items = [item for item in flow_data if item["category"] == category]
    if not category_items:
        raise HTTPException(status_code=404, detail=f"Category '{category}' not found")
    subcategories = list(dict.fromkeys([item["sub_category"] for item in category_items]))
    sub_category_description = category_items[0].get("sub_category_description", "")
    return SubcategoriesResponse(subcategories=subcategories, sub_category_description=sub_category_description)

@app.get("/questions", response_model=QuestionsResponse)
def get_questions(category: str, subcategory: str, lang: str = "en"):
    flow_data = load_flow_data(lang)
    for item in flow_data:
        if item["category"] == category and item["sub_category"] == subcategory:
            return QuestionsResponse(description=item.get("description", ""), questions=item.get("questions", []))
    raise HTTPException(status_code=404, detail=f"No questions found for category '{category}' and subcategory '{subcategory}'")

def normalize_text(s: str) -> str:
    """Normalize Japanese/English text for comparison."""
    if not s:
        return ""
    # Normalize fullwidth/halfwidth forms
    s = unicodedata.normalize("NFKC", s)
    # Remove extra spaces
    s = re.sub(r"\s+", "", s)
    return s.strip().lower()

@app.get("/answer", response_model=AnswerResponse)
def get_answer(question: str, lang: str = "en"):
    faq_data = load_faq_data(lang)
    if not faq_data:
        raise HTTPException(status_code=500, detail="FAQ data not loaded")

    norm_q = normalize_text(question)

    # Try exact normalized match
    for faq_question, answer in faq_data.items():
        if normalize_text(faq_question) == norm_q:
            return AnswerResponse(answer_html=answer, matched_question=faq_question)

    # Try fuzzy match
    questions = list(faq_data.keys())
    norm_questions = [normalize_text(q) for q in questions]
    matches = difflib.get_close_matches(norm_q, norm_questions, n=1, cutoff=0.6)

    if matches:
        best_norm = matches[0]
        # Map back to original question
        for fq, norm_fq in zip(questions, norm_questions):
            if norm_fq == best_norm:
                return AnswerResponse(answer_html=faq_data[fq], matched_question=fq)

    raise HTTPException(status_code=404, detail="No answer found for the question")

# --- Flow POST endpoints (for frontend) ---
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


@app.get("/diag/ping")
def diag_ping(q: str = "How do I apply for leave?", lang: str = "en", top: int = 1):
    proj = pick_project(lang)
    try:
        raw = query_kb(question=q, project_name=proj, top=top)
        return {"ok": True, "project_used": proj, "upstream": raw}
    except QnAError as e:
        return {"ok": False, "project_used": proj, "error": str(e)}

