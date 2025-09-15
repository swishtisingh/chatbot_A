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

# --- load .env relative to THIS file (safer) ---
ENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(ENV_PATH)  # <- no need to cd into the folder anymore

# === Env: EXACTLY as in your working setup ===
DEFAULT_LANG = os.getenv("DEFAULT_LANG", "en")

AZURE_QNA_ENDPOINT   = os.getenv("AZURE_QNA_ENDPOINT", "").rstrip("/")
AZURE_QNA_KEY        = os.getenv("AZURE_QNA_KEY", "")
AZURE_QNA_PROJECT_EN = os.getenv("AZURE_QNA_PROJECT_EN", "")
AZURE_QNA_PROJECT_JP = os.getenv("AZURE_QNA_PROJECT_JP", "")
AZURE_QNA_DEPLOYMENT = os.getenv("AZURE_QNA_DEPLOYMENT", "production")

CONFIDENCE_THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.60"))
TOP_K                = int(os.getenv("TOP_K", "3"))
ALLOWED_ORIGINS      = os.getenv("ALLOWED_ORIGINS", "*")

# === Resolve TSV paths relative to this file (so 'data/...' works from anywhere) ===
BASE_DIR = Path(__file__).resolve().parent
def _resolve(p: str) -> str:
    if not p:
        return ""
    p = p.strip()
    return p if p.startswith("/") else str((BASE_DIR / p).resolve())

SUGGEST_TSV_EN = _resolve(os.getenv("SUGGEST_TSV_EN", ""))
SUGGEST_TSV_JP = _resolve(os.getenv("SUGGEST_TSV_JP", ""))

# === App ===
app = FastAPI(title="Azure KB Backend (minimal)", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if ALLOWED_ORIGINS == "*" else [o.strip() for o in ALLOWED_ORIGINS.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# === Lang helpers ===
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

# --- strip auto-intros like "Thank you for your question..." / JP polite intros ---
INTRO_PATTERNS = [
    # EN variants
    r"^\s*Thank you for your question[:：].*?(?:I'm here to help.*?(?:information\.)?)?\s*",
    r"^\s*Thank you for your question\.?\s*",
    r"^\s*I['’]m here to help.*?\s*",
    # JP variants
    r"^\s*ご質問いただきありがとうございます[。．]?\s*",
    r"^\s*ご質問ありがとうございます[。．]?\s*",
    r"^\s*お問い合わせありがとうございます[。．]?\s*",
]
def clean_answer(s: str) -> str:
    if not s:
        return s
    out = s
    for pat in INTRO_PATTERNS:
        out = re.sub(pat, "", out, flags=re.IGNORECASE | re.DOTALL)
    return out.strip()

# === Suggest index boot (moved to startup; safer for docker/uvicorn) ===
@app.on_event("startup")
def _load_suggest():
    try:
        if SUGGEST_TSV_EN:
            index.load_tsv(SUGGEST_TSV_EN, "en")
        if SUGGEST_TSV_JP:
            index.load_tsv(SUGGEST_TSV_JP, "ja")
    except Exception as e:
        print("[startup] suggest load error:", e)

# === Models ===
class AskRequest(BaseModel):
    question: str = Field(..., min_length=1)
    lang: Optional[Literal["en", "ja", "jp"]] = None
    top: int = TOP_K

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
    answer_html: str
    matched_question: str

# === Helpers for Flow/FAQ ===
def load_flow_data(lang: str) -> List[dict]:
    """Load flow data from JSON files"""
    try:
        file_suffix = "en" if lang.lower() == "en" else "jp"
        file_path = BASE_DIR / "data" / f"flow_{file_suffix}.json"
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"Error loading flow data for {lang}: {e}")
        return []

def load_faq_data(lang: str) -> dict:
    """Load FAQ data from markdown files"""
    try:
        file_suffix = "en" if lang.lower() == "en" else "jp"
        file_path = BASE_DIR / "data" / f"HR_FAQ_{file_suffix}.md"
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()

        # Parse markdown content into Q&A pairs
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
    # Verify the app sees the same values as your test script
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
    proj = pick_project(req.lang)
    try:
        raw = query_kb(
            question=req.question,
            project_name=proj,
            top=max(req.top, TOP_K)
        )
    except QnAError as e:
        print("AZURE_QNA_ERROR:", e)  # show upstream status/body in console
        return AskResponse(mode="fallback", answer="Service temporarily unavailable. Please try again.")

    answers = raw.get("answers") or []
    if not answers:
        return AskResponse(mode="fallback", answer="No answer found. Please rephrase.")

    best = answers[0]
    ans = clean_answer((best.get("answer") or "").strip())  # << change #2: strip intros
    conf = float(best.get("confidenceScore") or 0.0)
    src = best.get("source")

    if conf < CONFIDENCE_THRESHOLD:
        return AskResponse(mode="fallback", answer="No confident answer found. Try refining your question.")

    return AskResponse(mode="answer", answer=ans, confidence=conf, source=src)

@app.get("/suggest")
def suggest(q: str = Query(..., min_length=1), lang: str = "en", k: int = 5):
    lang = _norm_lang(lang) 
    return {"items": index.suggest(q, lang, k)}

@app.post("/suggest/reload")
def suggest_reload():
    # runtime reload (no restart needed)
    if SUGGEST_TSV_EN:
        index.load_tsv(SUGGEST_TSV_EN, "en")
    if SUGGEST_TSV_JP:
        index.load_tsv(SUGGEST_TSV_JP, "ja")
    return {"ok": True, "en_count": len(index.q_by_lang.get("en", [])), "jp_count": len(index.q_by_lang.get("ja", []))}

@app.get("/categories", response_model=CategoriesResponse)
def get_categories(lang: str = "en"):
    """Get all categories with global description"""
    flow_data = load_flow_data(lang)
    if not flow_data:
        raise HTTPException(status_code=500, detail="Could not load flow data")

    # Get unique categories and global description
    categories = list(dict.fromkeys([item["category"] for item in flow_data]))
    global_description = flow_data[0].get("global_description", "") if flow_data else ""

    return CategoriesResponse(
        global_description=global_description,
        categories=categories
    )

@app.get("/subcategories", response_model=SubcategoriesResponse)
def get_subcategories(category: str, lang: str = "en"):
    """Get subcategories for a specific category"""
    flow_data = load_flow_data(lang)
    if not flow_data:
        raise HTTPException(status_code=500, detail="Could not load flow data")

    # Filter by category and get unique subcategories
    category_items = [item for item in flow_data if item["category"] == category]
    if not category_items:
        raise HTTPException(status_code=404, detail=f"Category '{category}' not found")

    subcategories = list(dict.fromkeys([item["sub_category"] for item in category_items]))
    sub_category_description = category_items[0].get("sub_category_description", "")

    return SubcategoriesResponse(
        subcategories=subcategories,
        sub_category_description=sub_category_description
    )

@app.get("/questions", response_model=QuestionsResponse)
def get_questions(category: str, subcategory: str, lang: str = "en"):
    """Get questions for a specific category and subcategory"""
    flow_data = load_flow_data(lang)
    if not flow_data:
        raise HTTPException(status_code=500, detail="Could not load flow data")

    # Find matching item
    matching_item = None
    for item in flow_data:
        if item["category"] == category and item["sub_category"] == subcategory:
            matching_item = item
            break

    if not matching_item:
        raise HTTPException(status_code=404, detail=f"No questions found for category '{category}' and subcategory '{subcategory}'")

    return QuestionsResponse(
        description=matching_item.get("description", ""),
        questions=matching_item.get("questions", [])
    )

@app.get("/answer", response_model=AnswerResponse)
def get_answer(question: str, lang: str = "en"):
    """Get answer for a specific question from FAQ data"""
    faq_data = load_faq_data(lang)
    if not faq_data:
        raise HTTPException(status_code=500, detail="Could not load FAQ data")

    # Try to find exact match first
    if question in faq_data:
        return AnswerResponse(
            answer_html=faq_data[question],
            matched_question=question
        )

    # Try to find partial match
    for faq_question, answer in faq_data.items():
        if question.lower() in faq_question.lower() or faq_question.lower() in question.lower():
            return AnswerResponse(
                answer_html=answer,
                matched_question=faq_question
            )

    # If no match found, return a generic response
    raise HTTPException(status_code=404, detail="No answer found for the question")

@app.get("/diag/ping")
def diag_ping(q: str = "How do I apply for leave?", lang: str = "en", top: int = 1):
    proj = pick_project(lang)
    try:
        raw = query_kb(question=q, project_name=proj, top=top)
        return {"ok": True, "project_used": proj, "upstream": raw}
    except QnAError as e:
        return {"ok": False, "project_used": proj, "error": str(e)}
