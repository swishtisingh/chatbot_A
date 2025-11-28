from __future__ import annotations

import base64
import logging
import re
import time
from html import unescape
from typing import Optional, Any, Dict

import markdown

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Query
from sqlalchemy import text

from app.services.azure_qna import QnAError
from app.core.settings import DEFAULT_LANG, SUGGEST_TSV_EN, SUGGEST_TSV_JP
from app.schemas.chat import (
    AnswerResponse,
    AskRequest,
    AskResponse,
    CategoriesResponse,
    FlowRequest,
    FeedbackIn,
    QuestionsResponse,
    SubcategoriesResponse,
)
from app.services.flows import get_handler
from app.services.sessions import _resolve_ids
from app.utils.lang import normalize_lang
from app.core.database import (
    ENGINE,
    ensure_user,
    insert_feedback,
    insert_message,
    ensure_title_from_first_user_msg,
    update_session_activity,
    list_recent_sessions,
)
from app.services.rag.rag_pipeline import get_answer_rag
from app.services.suggest import index as suggest_index

logger = logging.getLogger(__name__)
router = APIRouter(tags=["chat"])
_placeholder_re = re.compile(r"\{\{\s*input\.text\s*\}\}", re.IGNORECASE)
_question_prefix_re = re.compile(r"(^|\n)\s*Q\)\s*\{\{\s*input\.text\s*\}\}", re.IGNORECASE)
_HTML_TAG_RE = re.compile(r"<[a-zA-Z/][^>]*>")

# Fallback phrases to detect when chatbot couldn't answer properly
FALLBACK_PHRASES_EN = [
    "i apologize, but i couldn't find specific information",
    "i do not have information on this topic",
    "i do not have enough information",
    "please contact the hr service desk",
    "sorry, i couldn't find a confident answer",
    "i couldn't find specific information",
    "no information available",
]

FALLBACK_PHRASES_JA = [
    "申し訳ありませんが、この件に関する情報をドキュメントから確認できませんでした",
    "人事に関する別のキーワードでお試しください",
    "詳細はhrヘルプデスクまでお問い合わせください",
    "情報が見つかりませんでした",
]

# Confidence threshold for marking as failed
CONFIDENCE_THRESHOLD_FAILED = 0.5


def _is_fallback_answer(answer: str, confidence: float) -> bool:
    """
    Detect if the answer is a fallback/failure response.

    Returns True if:
    - Answer is empty
    - Confidence is below threshold
    - Answer contains fallback phrases
    """
    if not answer or not answer.strip():
        return True

    if confidence < CONFIDENCE_THRESHOLD_FAILED:
        return True

    answer_lower = answer.lower()

    # Check for English fallback phrases
    for phrase in FALLBACK_PHRASES_EN:
        if phrase in answer_lower:
            return True

    # Check for Japanese fallback phrases (case-sensitive)
    for phrase in FALLBACK_PHRASES_JA:
        if phrase in answer:
            return True

    return False


def _format_answer_text(answer: Optional[str]) -> str:
    if not answer:
        return ""

    text = unescape(answer)
    return text.strip()


def _render_answer_html(answer: Optional[str]) -> str:
    """
    Return an HTML-safe representation of the answer.
    If the answer already contains HTML tags, preserve them.
    Otherwise, treat the text as Markdown and convert to HTML.
    """
    if not answer:
        return ""
    text = answer.strip()
    if not text:
        return ""
    if _HTML_TAG_RE.search(text):
        return text
    try:
        return markdown.markdown(
            text,
            extensions=["extra", "sane_lists"],
            output_format="html5",
        )
    except Exception:
        return text.replace("\n", "<br>")


def _replace_input_placeholder(text: Optional[str], question: Optional[str]) -> Optional[str]:
    if not text or not isinstance(text, str):
        return text
    q = (question or "").strip()
    if not q:
        return text

    def prefix_repl(match: re.Match[str]) -> str:
        prefix = match.group(1) or ""
        return f"{prefix}Q) {q}"

    text = _question_prefix_re.sub(prefix_repl, text)
    text = _placeholder_re.sub(lambda m: q, text)
    return text


def _log_user_selection(session_id: str, user_id: str, text_msg: str) -> None:
    insert_message(session_id, user_id, role="user", text_msg=text_msg)
    try:
        ensure_title_from_first_user_msg(session_id)
    except Exception:
        logger.exception("ensure_title_from_first_user_msg failed for session %s", session_id)
    try:
        update_session_activity(session_id)
    except Exception:
        logger.exception("update_session_activity failed for session %s", session_id)


@router.post("/ask", response_model=AskResponse)
def ask(
    req: AskRequest,
    background_tasks: BackgroundTasks,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None),
) -> AskResponse:
    logger.info("[ASK] hit | lang=%s | top=%s", getattr(req, "lang", None), getattr(req, "top", None))

    # Validate query is not empty or only special characters
    cleaned_query = req.question.strip()
    if not cleaned_query or not any(c.isalnum() or c in ' \u3000' for c in cleaned_query):
        logger.warning("[ASK] Empty or invalid query after cleaning: '%s'", req.question)
        raise HTTPException(
            status_code=400,
            detail="Invalid query. Please provide a valid question with alphanumeric characters."
        )

    def _normalize_source(raw: Optional[str], obj: Optional[dict]) -> str:
        if raw:
            v = str(raw).strip().lower()
            if v in {"azure_cqa", "azure-qna", "azure_qna", "qna"}:
                return "azure_cqa"
            if v in {"rag_v2", "rag"}:
                return "rag_v2"
            if v in {"fallback"}:
                return "fallback"
            if v in {"smalltalk"}:
                return "smalltalk"
            return v
        if isinstance(obj, dict):
            meta = obj.get("metadata")
            if isinstance(meta, dict):
                pipeline_meta = meta.get("_pipeline")
                if isinstance(pipeline_meta, dict):
                    if pipeline_meta.get("rag_status") == "success":
                        return "rag_v2"
                    if pipeline_meta.get("cqa_status") == "success":
                        return "azure_cqa"
            if any(
                k in obj
                for k in (
                    "confidenceScore",
                    "qnaId",
                    "metadata",
                    "knowledgeBaseId",
                    "kb",
                )
            ):
                return "azure_cqa"
            if any(
                k in obj
                for k in (
                    "chunks",
                    "docIds",
                    "retrieved_docs",
                    "passages",
                    "top_docs",
                )
            ):
                return "rag_v2"
        return "unknown"

    def _canonical_source(value: str) -> str:
        if value == "azure_cqa":
            return "azure_cqa"
        if value in {"rag_v2", "rag"}:
            return "rag_v2"
        if value == "fallback":
            return "fallback"
        if value:
            return value
        return "rag_v2"

    def _coalesce_conf(d: dict) -> float:
        try:
            if d.get("confidenceScore") is not None:
                return float(d["confidenceScore"])
            if d.get("confidence") is not None:
                return float(d["confidence"])
        except Exception:
            pass
        return 0.0

    t0 = time.perf_counter()
    user_id, session_id = _resolve_ids(x_user_id, x_session_id)
    t_ids = time.perf_counter()

    insert_message(session_id, user_id, role="user", text_msg=req.question)
    t_log_user = time.perf_counter()

    ln = None
    try:
        if getattr(req, "lang", None):
            ln = normalize_lang(req.lang)
            with ENGINE.begin() as cx:
                cx.execute(
                    text("UPDATE sessions SET lang = :ln WHERE session_id = :sid"),
                    {"ln": ln, "sid": session_id},
                )
    except Exception:
        pass

    if background_tasks is not None:
        background_tasks.add_task(ensure_title_from_first_user_msg, session_id)
        background_tasks.add_task(update_session_activity, session_id)
    t_lang = time.perf_counter()

    ans_result = None
    conf: float = 0.0
    src: str = "unknown"
    ans_text: Optional[str] = None
    try:
        final_lang = ln if ln else DEFAULT_LANG
        ans_result = get_answer_rag(
            query=req.question,
            language=final_lang,
            session_id=session_id,
        )
    except Exception as e:
        logger.exception(
            "[ASK] get_answer_rag failed | session=%s | user=%s | question=%s | err=%s",
            session_id,
            user_id,
            req.question,
            e,
        )
        ans_result = None
        ans_text = None
        conf = 0.0
        src = "error"
    t_rag = time.perf_counter()

    try:
        if isinstance(ans_result, dict) and "answer" in ans_result:
            raw_answer = ans_result.get("answer") or ""
            if isinstance(raw_answer, str) and raw_answer.startswith("HTML64:"):
                encoded_part = raw_answer[len("HTML64:") :]
                try:
                    ans_text = base64.b64decode(encoded_part).decode("utf-8", errors="replace")
                except Exception:
                    ans_text = str(raw_answer)
            else:
                ans_text = str(raw_answer)
            conf = _coalesce_conf(ans_result)
            src = _normalize_source(ans_result.get("source"), ans_result)
        elif isinstance(ans_result, str):
            ans_text = ans_result
            conf = (
                1.0
                if ans_result.strip()
                and ans_result.strip() != "I do not have enough information."
                else 0.0
            )
            src = "rag"
        elif isinstance(ans_result, list) and ans_result:
            try:
                best = max(ans_result, key=lambda x: float(x.get("confidence", 0.0)))
                ans_text = str(best.get("answer") or "")
                conf = float(best.get("confidence") or 0)
                src = _normalize_source(best.get("source"), best)
            except Exception:
                ans_text = str(ans_result[0])
                conf = 0.0
                src = "mixed"
        else:
            ans_text = str(ans_result or "")
            conf = 0.0
            src = "unknown"
    except Exception:
        logger.exception("[ASK] normalization failed")
        ans_text = str(ans_result or "")
        conf = 0.0
        src = "unknown"
    t_norm = time.perf_counter()

    pipeline_meta: Dict[str, Any] = {}
    doc_audit: list[Any] = []
    if isinstance(ans_result, dict):
        meta_field = ans_result.get("metadata")
        if isinstance(meta_field, dict):
            doc_candidates = meta_field.get("search_results")
            if isinstance(doc_candidates, list):
                doc_audit = doc_candidates
            candidate = meta_field.get("_pipeline")
            if isinstance(candidate, dict):
                pipeline_meta = candidate
    cqa_status = str(pipeline_meta.get("cqa_status", "not_run"))
    rag_status = str(pipeline_meta.get("rag_status", "not_run"))
    is_pipeline_fallback = bool(pipeline_meta.get("is_fallback"))

    answer_source = _canonical_source(src)

    if doc_audit:
        doc_lines = "\n".join(
            f"   - {idx+1}. intent={doc.get('intent_id')} "
            f"score={doc.get('score')} rerank={doc.get('rerank_score')} "
            f"source={doc.get('source') or 'n/a'} snippet={(doc.get('snippet') or '')[:160]}"
            for idx, doc in enumerate(doc_audit[:3])
        )
        logger.info(
            "[ASK][RAG DOCS] session=%s | user=%s | source=%s\n%s",
            session_id,
            user_id,
            answer_source,
            doc_lines,
        )
    else:
        logger.info(
            "[ASK][RAG DOCS] session=%s | user=%s | source=%s | docs=none",
            session_id,
            user_id,
            answer_source,
        )

    ans_text = _replace_input_placeholder(ans_text, req.question)
    formatted_answer = _format_answer_text(ans_text)
    answer_html = _render_answer_html(ans_text)

    # Check if this is a failed/fallback response
    is_failed_response = _is_fallback_answer(formatted_answer, conf)

    # If empty answer, provide a fallback message
    if not formatted_answer:
        formatted_answer = "Sorry, I couldn't find a confident answer. Please rephrase or add more detail."
        answer_html = _render_answer_html(formatted_answer)
        answer_source = answer_source or "rag_v2"
        is_pipeline_fallback = True
        is_failed_response = True

        bot_mid = insert_message(
            session_id,
            user_id,
            role="bot",
            text_msg=formatted_answer,
            message_html=answer_html,
            is_failed=True,
            answer_source=answer_source,
            confidence=conf,
        )
        logger.info(
            "[ASK] final_source=%s | cqa=%s | rag=%s | is_failed=True | conf=%.2f | msg_id=%s",
            answer_source,
            cqa_status,
            rag_status,
            conf,
            bot_mid,
        )
        elapsed_ms_total = (time.perf_counter() - t0) * 1000
        logger.info(
            "[ASK TIMING] ids=%.1fms | log_user=%.1fms | lang=%.1fms | rag=%.1fms | normalize=%.1fms | total=%.1fms",
            (t_ids - t0) * 1000,
            (t_log_user - t_ids) * 1000,
            (t_lang - t_log_user) * 1000,
            (t_rag - t_lang) * 1000,
            (t_norm - t_rag) * 1000,
            elapsed_ms_total,
        )
        raise HTTPException(status_code=404, detail="No answer found")

    # Determine response mode based on failure detection
    response_mode = "fallback" if (is_pipeline_fallback or is_failed_response) else "answer"

    logger.info(
        "[ASK][RAG ANSWER] session=%s | user=%s | mode=%s | source=%s | conf=%.2f | is_failed=%s | snippet=%s",
        session_id,
        user_id,
        response_mode,
        answer_source,
        conf,
        is_failed_response,
        (formatted_answer or "")[:160].replace("\n", " "),
    )

    bot_mid = insert_message(
        session_id,
        user_id,
        role="bot",
        text_msg=formatted_answer,
        message_html=answer_html,
        answer_source=answer_source,
        confidence=conf,
        message_format="html",
        is_failed=is_failed_response,
    )

    logger.info(
        "[ASK] final_source=%s | cqa=%s | rag=%s | msg_id=%s",
        answer_source,
        cqa_status,
        rag_status,
        bot_mid,
    )

    elapsed_ms_total = (time.perf_counter() - t0) * 1000
    logger.info(
        "[ASK TIMING] ids=%.1fms | log_user=%.1fms | lang=%.1fms | rag=%.1fms | normalize=%.1fms | total=%.1fms",
        (t_ids - t0) * 1000,
        (t_log_user - t_ids) * 1000,
        (t_lang - t_log_user) * 1000,
        (t_rag - t_lang) * 1000,
        (t_norm - t_rag) * 1000,
        elapsed_ms_total,
    )

    return AskResponse(
        mode=response_mode,
        answer=formatted_answer,
        message_id=bot_mid,
        source=answer_source,
        confidence=conf,
    )


@router.get("/suggest")
def suggest(q: str = Query(..., min_length=1), lang: str = "en", k: int = 5):
    l = normalize_lang(lang)
    try:
        items = suggest_index.suggest(q, l, k)
    except Exception as e:
        return {"items": [], "error": f"suggest-failed: {type(e).__name__}: {e}", "lang": l}
    return {"items": items}


@router.post("/suggest/reload")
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


def _ensure_session_lang(session_id: str, user_id: str, lang: Optional[str]):
    ln = normalize_lang(lang) if isinstance(lang, str) else None
    if not ln:
        return
    with ENGINE.begin() as cx:
        cx.execute(
            text(
                """
                INSERT INTO sessions (session_id, user_id, title, started_utc, created_at, updated_at, last_activity_at)
                VALUES (:sid, :uid, NULL, NOW(), NOW(), NOW(), NOW())
                ON DUPLICATE KEY UPDATE updated_at = VALUES(updated_at)
                """
            ),
            {"sid": session_id, "uid": user_id or "anon_user"},
        )
        cx.execute(
            text("UPDATE sessions SET lang = :ln WHERE session_id = :sid"),
            {"ln": ln, "sid": session_id},
        )


def _format_buttons(buttons: list[dict], active_id: Optional[str]) -> list[dict]:
    out = []
    for btn in buttons:
        btn_copy = btn.copy()
        btn_copy["selected"] = btn["id"] == active_id
        out.append(btn_copy)
    return out


@router.get("/categories", response_model=CategoriesResponse)
def get_categories(
    lang: str = "en",
    active_id: Optional[str] = None,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None),
):
    user_id, session_id = _resolve_ids(x_user_id, x_session_id)
    _ensure_session_lang(session_id, user_id, lang)

    handler = get_handler(lang)
    data = handler.get_categories()

    buttons = _format_buttons(data["buttons"], active_id)
    global_desc = data.get("global_description", "")
    categories_list = "\n".join([f"• {b['label']}" for b in buttons])
    bot_message = f"{global_desc}\n\n{categories_list}"

    bot_mid = insert_message(
        session_id,
        user_id,
        role="bot",
        text_msg=bot_message,
        answer_source="system",
        is_failed=True,
    )

    return CategoriesResponse(
        global_description=data.get("global_description", ""),
        categories=buttons,
        message_id=bot_mid,
    )


@router.get("/subcategories", response_model=SubcategoriesResponse)
def get_subcategories(
    category: str,
    lang: str = "en",
    active_id: Optional[str] = None,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None),
):
    user_id, session_id = _resolve_ids(x_user_id, x_session_id)
    _ensure_session_lang(session_id, user_id, lang)

    handler = get_handler(lang)
    data = handler.get_subcategories(category)
    if not data["buttons"]:
        raise HTTPException(status_code=404, detail=f"No subcategories found for category '{category}'")

    buttons = _format_buttons(data["buttons"], active_id)
    _log_user_selection(session_id, user_id, category)

    sub_desc = data.get("sub_category_description", "")
    subcategories_list = "\n".join([f"• {b['label']}" for b in buttons])
    bot_message = f"{sub_desc}\n\n{subcategories_list}"

    bot_mid = insert_message(session_id, user_id, role="bot", text_msg=bot_message)

    return SubcategoriesResponse(
        sub_category_description=data.get("sub_category_description", ""),
        subcategories=buttons,
        message_id=str(bot_mid),
    )


@router.get("/questions", response_model=QuestionsResponse)
def get_questions(
    category: str,
    subcategory: str,
    lang: str = "en",
    active_id: Optional[str] = None,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None),
):
    user_id, session_id = _resolve_ids(x_user_id, x_session_id)
    _ensure_session_lang(session_id, user_id, lang)

    handler = get_handler(lang)
    data = handler.get_questions(category, subcategory)
    if not data["buttons"]:
        raise HTTPException(
            status_code=404,
            detail=f"No questions found for category '{category}' and subcategory '{subcategory}'",
        )

    buttons = _format_buttons(data["buttons"], active_id)
    _log_user_selection(session_id, user_id, subcategory)

    questions_desc = data.get("description", "")
    questions_list = "\n".join([f"• {b['label']}" for b in buttons])
    bot_message = f"{questions_desc}\n\n{questions_list}"

    bot_mid = insert_message(session_id, user_id, role="bot", text_msg=bot_message)

    return QuestionsResponse(
        description=data.get("description", ""),
        questions=buttons,
        message_id=str(bot_mid),
    )


@router.get("/answer", response_model=AnswerResponse)
def get_answer(
    question: str,
    lang: str = "en",
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None),
):
    user_id, session_id = _resolve_ids(x_user_id, x_session_id)

    ln = normalize_lang(lang) if isinstance(lang, str) else None
    if ln:
        with ENGINE.begin() as cx:
            cx.execute(
                text("UPDATE sessions SET lang = :ln WHERE session_id = :sid"),
                {"ln": ln, "sid": session_id},
            )

    _log_user_selection(session_id, user_id, question)

    handler = get_handler(lang)
    data = handler.get_answer(question)
    if data["answer"] == "Not found":
        raise HTTPException(status_code=404, detail="No answer found for the question")

    answer_text = _replace_input_placeholder(data["answer"], question)
    html_out_raw = data.get("answer_html") if isinstance(data, dict) else None
    html_out = _replace_input_placeholder(html_out_raw or answer_text, question)
    bot_mid = insert_message(
        session_id,
        user_id,
        role="bot",
        text_msg=answer_text,
        message_html=html_out,
        message_format="html",
    )

    return AnswerResponse(
        answer=answer_text,
        answer_html=html_out,
        matched_question=data["question"],
        message_id=str(bot_mid),
    )


@router.post("/flow/categories", response_model=CategoriesResponse)
def post_categories(
    req: FlowRequest,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None),
):
    return get_categories(
        lang=req.lang or "en",
        active_id=req.active_id,
        x_user_id=x_user_id,
        x_session_id=x_session_id,
    )


@router.post("/flow/subcategories", response_model=SubcategoriesResponse)
def post_subcategories(
    req: FlowRequest,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None),
):
    if not req.category:
        raise HTTPException(status_code=400, detail="category is required")
    return get_subcategories(
        category=req.category,
        lang=req.lang or "en",
        active_id=req.active_id,
        x_user_id=x_user_id,
        x_session_id=x_session_id,
    )


@router.post("/flow/questions", response_model=QuestionsResponse)
def post_questions(
    req: FlowRequest,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None),
):
    if not req.category or not req.subcategory:
        raise HTTPException(status_code=400, detail="category and subcategory are required")
    return get_questions(
        category=req.category,
        subcategory=req.subcategory,
        lang=req.lang or "en",
        active_id=req.active_id,
        x_user_id=x_user_id,
        x_session_id=x_session_id,
    )


@router.post("/flow/answer", response_model=AnswerResponse)
def post_answer(
    req: FlowRequest,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None),
):
    if not req.question:
        raise HTTPException(status_code=400, detail="question is required")
    return get_answer(
        question=req.question,
        lang=req.lang or "en",
        x_user_id=x_user_id,
        x_session_id=x_session_id,
    )


@router.get("/diag/ping")
def diag_ping(q: str = "How do I apply for leave?", lang: str = "en", top: int = 1):
    try:
        ans_result = get_answer_rag(
            query=q,
            vector_store=suggest_index,
            language=lang,
            top_k_qna=top,
            top_k_rag=5,
        )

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
            "source": source,
        }

    except QnAError as e:
        return {"ok": False, "project_used": "Hybrid QnA + RAG", "error": str(e)}
    except Exception as e:
        return {"ok": False, "project_used": "Hybrid QnA + RAG", "error": str(e)}


@router.post("/feedback")
def give_feedback(body: FeedbackIn, x_user_id: Optional[str] = Header(default=None)):
    uid = (x_user_id or "").strip()
    if not uid:
        raise HTTPException(status_code=400, detail="missing x-user-id")

    ensure_user(uid)

    try:
        raw = int(getattr(body, "rating", 0))
    except Exception:
        raw = 0
    rating = -1 if raw < 0 else (1 if raw > 0 else 0)

    comments = getattr(body, "comments", None)

    with ENGINE.begin() as cx:
        mrow = cx.execute(
            text("SELECT user_id, session_id FROM messages WHERE id=:mid"),
            {"mid": body.message_id},
        ).mappings().first()

    if not mrow:
        raise HTTPException(status_code=404, detail="message_not_found")

    msg_user = (mrow["user_id"] or "").strip()
    if msg_user != uid:
        raise HTTPException(status_code=403, detail="not_allowed_for_this_message")

    insert_feedback(
        message_id=body.message_id,
        user_id=uid,
        rating=rating,
        comments=comments,
    )

    return {
        "ok": True,
        "rating_saved": rating,
        "message_id": body.message_id,
        "session_id": mrow["session_id"],
    }


@router.get("/history")
def get_history(
    x_user_id: str | None = Header(default=None),
    limit: int = Query(default=100, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    uid = (x_user_id or "").strip()
    if not uid:
        raise HTTPException(status_code=400, detail="missing x-user-id")

    ensure_user(uid)

    items = list_recent_sessions(uid, limit=limit, offset=offset)
    result = []
    for item in items:
        if item.get("title", "New chat") == "New chat":
            continue
        result.append(item)

    return {
        "items": result,
        "limit": limit,
        "offset": offset,
    }


__all__ = ["router"]
