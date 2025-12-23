from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Query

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
from app.services.chat_service import (
    handle_ask,
    handle_suggest,
    reload_suggest,
    get_categories,
    get_subcategories,
    get_questions,
    get_answer,
    give_feedback as service_give_feedback,
    get_history as service_get_history,
)
from app.services.azure_qna import QnAError
from app.services.suggest import index as suggest_index
from app.services.rag.rag_pipeline import get_answer_rag

router = APIRouter(tags=["chat"])


@router.post("/ask", response_model=AskResponse)
def ask(
    req: AskRequest,
    background_tasks: BackgroundTasks,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None),
) -> AskResponse:
    return handle_ask(req, background_tasks, x_user_id, x_session_id)


@router.get("/suggest")
def suggest(q: str = Query(..., min_length=1), lang: str = "en", k: int = 5):
    return handle_suggest(q, lang, k)


@router.post("/suggest/reload")
def suggest_reload():
    return reload_suggest()


@router.get("/categories", response_model=CategoriesResponse)
def get_categories_route(
    lang: str = "en",
    active_id: Optional[str] = None,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None),
):
    return get_categories(lang, active_id, x_user_id, x_session_id)


@router.get("/subcategories", response_model=SubcategoriesResponse)
def get_subcategories_route(
    category: str,
    lang: str = "en",
    active_id: Optional[str] = None,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None),
):
    return get_subcategories(category, lang, active_id, x_user_id, x_session_id)


@router.get("/questions", response_model=QuestionsResponse)
def get_questions_route(
    category: str,
    subcategory: str,
    lang: str = "en",
    active_id: Optional[str] = None,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None),
):
    return get_questions(category, subcategory, lang, active_id, x_user_id, x_session_id)


@router.get("/answer", response_model=AskResponse)
def get_answer_route(
    question: str,
    lang: str = "en",
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None),
    background_tasks: BackgroundTasks = None,
):
    """
    GET /answer endpoint - converts to AskRequest and calls handle_ask.
    This ensures consistent behavior with POST /ask endpoint.
    """
    # Convert GET parameters to AskRequest
    req = AskRequest(question=question, lang=lang, top=3)

    # Call handle_ask (same as POST /ask)
    return handle_ask(req, background_tasks or BackgroundTasks(), x_user_id, x_session_id)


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

        return {"ok": True, "project_used": "Hybrid QnA + RAG", "answer": answer_text, "source": source}

    except QnAError as e:
        return {"ok": False, "project_used": "Hybrid QnA + RAG", "error": str(e)}
    except Exception as e:
        return {"ok": False, "project_used": "Hybrid QnA + RAG", "error": str(e)}


@router.post("/feedback")
def give_feedback(body: FeedbackIn, x_user_id: Optional[str] = Header(default=None)):
    return service_give_feedback(body, x_user_id)


@router.get("/history")
def get_history(
    x_user_id: str | None = Header(default=None),
    limit: int = Query(default=100, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    return service_get_history(x_user_id, limit, offset)


__all__ = ["router"]
