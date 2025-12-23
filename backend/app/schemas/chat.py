from __future__ import annotations

from app.core.settings import TOP_K
from pydantic import BaseModel, Field
from typing import List, Literal, Optional


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1)
    lang: Optional[Literal["en", "ja", "jp"]] = None
    top: int = TOP_K


class AskResponse(BaseModel):
    mode: Literal["answer", "fallback"]
    answer: Optional[str] = None
    answer_html: Optional[str] = None  # HTML formatted answer for frontend display
    confidence: Optional[float] = None
    source: Optional[str] = None
    message_id: int


class FeedbackIn(BaseModel):
    message_id: int
    rating: int = Field(..., ge=-1, le=1)
    comments: Optional[str] = None


class CategoriesResponse(BaseModel):
    global_description: str
    categories: List[dict]
    message_id: Optional[int] = None


class SubcategoriesResponse(BaseModel):
    sub_category_description: str
    subcategories: List[dict]
    message_id: Optional[str] = None


class QuestionsResponse(BaseModel):
    description: str
    questions: List[dict]
    message_id: Optional[str] = None


class AnswerResponse(BaseModel):
    answer_html: str
    matched_question: str
    message_id: Optional[str] = None

class FlowRequest(BaseModel):
    lang: Optional[str] = "en"
    category: Optional[str] = None
    subcategory: Optional[str] = None
    question: Optional[str] = None
    active_id: Optional[str] = None


__all__ = [
    "AnswerResponse",
    "AskRequest",
    "AskResponse",
    "CategoriesResponse",
    "FlowRequest",
    "FeedbackIn",
    "QuestionsResponse",
    "SubcategoriesResponse",
]
