# entrypoint (FastAPI app)

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel
from typing import List, Optional
from app.flow_handler_en import ChatFlowHandler
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="Jinji-san Flow API")
handler = ChatFlowHandler()


# --- Add CORS ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  
    allow_credentials=True,
    allow_methods=["*"],   
    allow_headers=["*"],  
)

handler = ChatFlowHandler()

# --- Response models ---

class CategoriesResponse(BaseModel):
    global_description: str
    categories: List[str]

class SubcategoriesResponse(BaseModel):
    sub_category_description: str
    subcategories: List[str]

class QuestionsResponse(BaseModel):
    description: str
    questions: List[str]

class AnswerResponse(BaseModel):
    matched_question: Optional[str]
    answer_html: Optional[str]

# --- Endpoints ---

@app.get("/categories", response_model=CategoriesResponse)
def categories():
    data = handler.get_categories()
    return CategoriesResponse(
        global_description=data["global_description"],
        categories=data["categories"]
    )

@app.get("/subcategories", response_model=SubcategoriesResponse)
def subcategories(category: str = Query(..., description="Category name")):
    data = handler.get_subcategories(category)
    if not data["subcategories"]:
        raise HTTPException(status_code=404, detail="Category not found or has no subcategories")
    return SubcategoriesResponse(
        sub_category_description=data["sub_category_description"],
        subcategories=data["subcategories"]
    )

@app.get("/questions", response_model=QuestionsResponse)
def questions(category: str = Query(...), subcategory: str = Query(...)):
    data = handler.get_questions(category, subcategory)
    if not data["questions"]:
        raise HTTPException(status_code=404, detail="No questions found for given category/subcategory")
    return QuestionsResponse(
        description=data["description"],
        questions=data["questions"]
    )

@app.get("/answer", response_model=AnswerResponse)
def answer(question: str = Query(..., description="Exact question text or free text query")):
    matched, ans = handler.get_answer(question)
    if matched is None:
        return AnswerResponse(matched_question=None, answer_html=None)
    return AnswerResponse(matched_question=matched, answer_html=ans)

    