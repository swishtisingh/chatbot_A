# main.py
# ------------------------------------------------------------------
# FastAPI server exposing RAG + Azure QnA API endpoints
# ------------------------------------------------------------------

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel
from typing import Optional
import os
import requests

from rag_pipeline import qa_chain  # Your RAG pipeline chain
from azure_search_utils import load_vectorstore

# -------------------- 1. Initialize FastAPI --------------------
app = FastAPI(
    title="RAG Chatbot API",
    description="FastAPI backend for chatbot using Azure QnA + RAG pipeline",
    version="1.0.0"
)

# -------------------- 2. Request / Response Models --------------------
class ChatRequest(BaseModel):
    user_id: str
    query: str
    session_id: Optional[str] = None

class ChatResponse(BaseModel):
    answer: str
    source_documents: Optional[list] = []

# -------------------- 3. Azure QnA Helper --------------------
def ask_azure_qna(question: str) -> dict:
    """
    Calls Azure QnA Maker / Cognitive Service.
    Returns JSON response with answer and confidence score.
    """
    endpoint = os.getenv("AZURE_QNA_ENDPOINT")
    key = os.getenv("AZURE_QNA_KEY")
    kb_id = os.getenv("AZURE_QNA_KB_ID")

    if not endpoint or not key or not kb_id:
        raise ValueError("Missing Azure QnA environment variables.")

    url = f"{endpoint}/qnamaker/knowledgebases/{kb_id}/generateAnswer"
    headers = {"Authorization": f"EndpointKey {key}", "Content-Type": "application/json"}
    payload = {"question": question, "top": 1}

    response = requests.post(url, headers=headers, json=payload, timeout=10)
    if response.status_code != 200:
        raise HTTPException(status_code=response.status_code, detail=f"Azure QnA error: {response.text}")

    return response.json()

# -------------------- 4. Chat Endpoint --------------------
@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    question = request.query

    # Step 1: Ask Azure QnA first
    qna_response = ask_azure_qna(question)
    answer_data = qna_response.get("answers", [{}])[0]
    confidence = answer_data.get("score", 0)
    answer_text = answer_data.get("answer", "")

    # Step 2: If QnA confidence is < 0.6, fallback to RAG
    if confidence < 0.6 or answer_text.lower() in ["no good match found", "none"]:
        rag_result = qa_chain.run(question)
        # Optional: you can also retrieve source docs if your chain supports it
        return ChatResponse(answer=rag_result, source_documents=[])  # Add docs if you want
    else:
        return ChatResponse(answer=answer_text, source_documents=[])

# -------------------- 5. Healthcheck --------------------
@app.get("/health")
def health_check():
    return {"status": "ok", "message": "API is running"}

# -------------------- 6. Optional: Simple query test --------------------
@app.get("/ask")
def ask_query(query: str = Query(..., description="Your question for the chatbot")):
    """
    Simple GET endpoint for testing via browser or Postman.
    """
    # Use same logic as /chat endpoint
    qna_response = ask_azure_qna(query)
    answer_data = qna_response.get("answers", [{}])[0]
    confidence = answer_data.get("score", 0)
    answer_text = answer_data.get("answer", "")

    if confidence < 0.85 or answer_text.lower() in ["no good match found", "none"]:
        rag_result = qa_chain.run(query)
        return {"query": query, "answer": rag_result, "source_documents": []}
    else:
        return {"query": query, "answer": answer_text, "source_documents": []}
