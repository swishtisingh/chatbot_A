# app/schemas.py
from typing import List, Optional
from pydantic import BaseModel

# --- Button metadata ---
class Button(BaseModel):
    id: str
    label: str
    selected: bool = False

# --- Flow request for POST endpoints ---
class FlowRequest(BaseModel):
    lang: Optional[str] = "en"
    category: Optional[str] = None
    subcategory: Optional[str] = None
    question: Optional[str] = None
    active_id: Optional[str] = None  # currently selected button id

# --- Responses ---
class CategoriesResponse(BaseModel):
    global_description: str
    categories: List[Button]

class SubcategoriesResponse(BaseModel):
    sub_category_description: str
    subcategories: List[Button]

class QuestionsResponse(BaseModel):
    description: str
    questions: List[Button]

class AnswerResponse(BaseModel):
    answer_html: str
    matched_question: str
