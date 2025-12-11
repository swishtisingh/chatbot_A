from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.services.admin_service import admin_guard
from app.services.azure_qna import list_qnas, update_qna, delete_qna
from app.services.rag.rag_pipeline import clean_qna_answer
from app.core.settings import AZURE_QNA_PROJECT_EN, AZURE_QNA_PROJECT_JP

router = APIRouter(tags=["admin"])


class UpdateQnARequest(BaseModel):
    questions: Optional[list[str]] = None
    answer: Optional[str] = None
    metadata: Optional[dict] = None


@router.get("/admin/qna")
def get_qnas(
    language: str = Query("en", description="Language: en or ja"),
    source: Optional[str] = Query(None, description="Filter by source"),
    top: int = Query(100, ge=1, le=1000, description="Maximum results per page"),
    skip: int = Query(0, ge=0, description="Skip results for pagination"),
    search: Optional[str] = Query(None, description="Search in questions and answers"),
    _: str = Depends(admin_guard),
):
    """List QnA pairs from Azure QnA project with pagination and search."""
    import logging
    import re
    logger = logging.getLogger(__name__)
    
    project_name = AZURE_QNA_PROJECT_EN if language.lower() == "en" else AZURE_QNA_PROJECT_JP
    
    if not project_name:
        logger.error(f"[Admin QnA] Project not configured for language: {language}")
        raise HTTPException(status_code=400, detail=f"Azure QnA project not configured for language: {language}")
    
    logger.info(f"[Admin QnA] Fetching QnAs: project={project_name}, language={language}, top={top}, skip={skip}, search={search}")
    
    try:
        # Always fetch all records to get total count and enable proper pagination
        fetch_top = 10000  # Fetch large batch to get all records
        fetch_skip = 0
        
        result = list_qnas(project_name, source=source, top=fetch_top, skip=fetch_skip)
        
        if "error" in result:
            error_msg = result.get("error", "Unknown error")
            error_details = result.get("details", "")
            logger.error(f"[Admin QnA] Error from list_qnas: {error_msg}, details: {error_details}")
            raise HTTPException(
                status_code=500,
                detail=f"{error_msg}. Details: {error_details[:200]}" if error_details else error_msg
            )
        
        all_qnas = result.get("value", [])
        
        # Clean answers to remove "Q) {{input.text}}" pattern
        for qna in all_qnas:
            if "answer" in qna:
                answer = qna["answer"]
                # Decode HTML64 if needed
                decoded_answer = clean_qna_answer(answer)
                # Remove "Q) {{input.text}}" pattern
                cleaned = re.sub(
                    r'<b>\s*Q\)\s*\{\{input\.text\}\}\s*</b>',
                    '',
                    decoded_answer,
                    flags=re.IGNORECASE
                )
                cleaned = re.sub(
                    r'Q\)\s*\{\{input\.text\}\}',
                    '',
                    cleaned,
                    flags=re.IGNORECASE
                )
                # Remove empty <p></p> tags
                cleaned = re.sub(r'<p>\s*</p>', '', cleaned)
                cleaned = re.sub(r'<p>\s*<p>', '<p>', cleaned)
                cleaned = re.sub(r'</p>\s*</p>', '</p>', cleaned)
                cleaned = cleaned.strip()
                qna["answer"] = cleaned
        
        # Apply search filter if provided
        if search and all_qnas:
            search_lower = search.lower().strip()
            
            filtered_qnas = []
            for qna in all_qnas:
                # Search in questions
                questions_match = any(search_lower in q.lower() for q in qna.get("questions", []))
                
                # Search in answer (already decoded and cleaned)
                answer_text = qna.get("answer", "")
                # Remove HTML tags for search
                answer_text_only = re.sub(r'<[^>]+>', '', answer_text).lower()
                answer_match = search_lower in answer_text_only
                
                if questions_match or answer_match:
                    filtered_qnas.append(qna)
            
            all_qnas = filtered_qnas
        
        # Get total count before pagination
        total_count = len(all_qnas)
        
        # Apply pagination (always paginate in memory after filtering)
        paginated_qnas = all_qnas[skip:skip + top]
        
        logger.info(f"[Admin QnA] Total records: {total_count}, returning {len(paginated_qnas)} records (skip={skip}, top={top})")
        
        return {
            "value": paginated_qnas,
            "totalCount": total_count,
            "skip": skip,
            "top": top,
            "hasMore": (skip + top) < total_count,
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"[Admin QnA] Unexpected error: {exc}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(exc)}")


@router.patch("/admin/qna/{qna_id}")
def patch_qna(
    qna_id: str,
    body: UpdateQnARequest,
    language: str = Query("en", description="Language: en or ja"),
    _: str = Depends(admin_guard),
):
    """Update a QnA pair."""
    import logging
    logger = logging.getLogger(__name__)
    
    project_name = AZURE_QNA_PROJECT_EN if language.lower() == "en" else AZURE_QNA_PROJECT_JP
    
    if not project_name:
        raise HTTPException(status_code=400, detail=f"Azure QnA project not configured for language: {language}")
    
    logger.info(f"[Admin QnA] Updating QnA: qna_id={qna_id}, project={project_name}, language={language}")
    
    try:
        result = update_qna(
            project_name=project_name,
            qna_id=qna_id,
            questions=body.questions,
            answer=body.answer,
            metadata=body.metadata,
        )
        
        if "error" in result:
            error_msg = result.get("error", "Unknown error")
            error_details = result.get("details", "")
            logger.error(f"[Admin QnA] Update error: {error_msg}, details: {error_details}")
            raise HTTPException(
                status_code=500,
                detail=f"{error_msg}. Details: {error_details[:200]}" if error_details else error_msg
            )
        
        return result
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"[Admin QnA] Unexpected error: {exc}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(exc)}")


@router.delete("/admin/qna/{qna_id}")
def remove_qna(
    qna_id: str,
    language: str = Query("en", description="Language: en or ja"),
    _: str = Depends(admin_guard),
):
    """Delete a QnA pair."""
    import logging
    logger = logging.getLogger(__name__)
    
    project_name = AZURE_QNA_PROJECT_EN if language.lower() == "en" else AZURE_QNA_PROJECT_JP
    
    if not project_name:
        raise HTTPException(status_code=400, detail=f"Azure QnA project not configured for language: {language}")
    
    logger.info(f"[Admin QnA] Deleting QnA: qna_id={qna_id}, project={project_name}, language={language}")
    
    try:
        result = delete_qna(project_name=project_name, qna_id=qna_id)
        
        if "error" in result:
            error_msg = result.get("error", "Unknown error")
            error_details = result.get("details", "")
            logger.error(f"[Admin QnA] Delete error: {error_msg}, details: {error_details}")
            raise HTTPException(
                status_code=500,
                detail=f"{error_msg}. Details: {error_details[:200]}" if error_details else error_msg
            )
        
        return result
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"[Admin QnA] Unexpected error: {exc}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(exc)}")

