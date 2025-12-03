from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Header, Query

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
from app.services import chat as chat_service

router = APIRouter(tags=["chat"])


@router.post("/ask", response_model=AskResponse)
def ask(
    req: AskRequest,
    background_tasks: BackgroundTasks,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None),
) -> AskResponse:
    return chat_service.ask(req, background_tasks, x_user_id, x_session_id)


@router.get("/suggest")
def suggest(q: str = Query(..., min_length=1), lang: str = "en", k: int = 5):
    return chat_service.suggest(q, lang, k)


@router.post("/suggest/reload")
def suggest_reload():
    return chat_service.suggest_reload()


@router.get("/categories", response_model=CategoriesResponse)
def get_categories(
    lang: str = "en",
    active_id: Optional[str] = None,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None),
):
    return chat_service.get_categories(
        lang=lang,
        active_id=active_id,
        x_user_id=x_user_id,
        x_session_id=x_session_id,
    )


@router.get("/subcategories", response_model=SubcategoriesResponse)
def get_subcategories(
    category: str,
    lang: str = "en",
    active_id: Optional[str] = None,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None),
):
    return chat_service.get_subcategories(
        category=category,
        lang=lang,
        active_id=active_id,
        x_user_id=x_user_id,
        x_session_id=x_session_id,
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
    return chat_service.get_questions(
        category=category,
        subcategory=subcategory,
        lang=lang,
        active_id=active_id,
        x_user_id=x_user_id,
        x_session_id=x_session_id,
    )


@router.get("/answer", response_model=AnswerResponse)
def get_answer(
    question: str,
    lang: str = "en",
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None),
):
    return chat_service.get_answer(
        question=question,
        lang=lang,
        x_user_id=x_user_id,
        x_session_id=x_session_id,
    )


@router.post("/flow/categories", response_model=CategoriesResponse)
def post_categories(
    req: FlowRequest,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None),
):
    return chat_service.post_categories(req, x_user_id, x_session_id)


@router.post("/flow/subcategories", response_model=SubcategoriesResponse)
def post_subcategories(
    req: FlowRequest,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None),
):
    return chat_service.post_subcategories(req, x_user_id, x_session_id)


@router.post("/flow/questions", response_model=QuestionsResponse)
def post_questions(
    req: FlowRequest,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None),
):
    return chat_service.post_questions(req, x_user_id, x_session_id)


@router.post("/flow/answer", response_model=AnswerResponse)
def post_answer(
    req: FlowRequest,
    x_user_id: Optional[str] = Header(default=None),
    x_session_id: Optional[str] = Header(default=None),
):
    return chat_service.post_answer(req, x_user_id, x_session_id)


@router.get("/diag/ping")
def diag_ping(q: str = "How do I apply for leave?", lang: str = "en", top: int = 1):
    return chat_service.diag_ping(q, lang, top)


@router.post("/feedback")
def give_feedback(body: FeedbackIn, x_user_id: Optional[str] = Header(default=None)):
    return chat_service.give_feedback(body, x_user_id)


@router.get("/history")
def get_history(
    x_user_id: str | None = Header(default=None),
    limit: int = Query(default=100, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    return chat_service.get_history(x_user_id, limit, offset)


__all__ = ["router"]
