"""
Service for managing QnA pairs stored in database.
"""

from __future__ import annotations

import re
from typing import Optional, List, Dict, Any
from sqlalchemy import text

from app.core.database import ENGINE
from app.core.models import QnAIntent


def clean_answer_html(answer_html: str) -> str:
    """
    Clean answer HTML by removing template placeholders like "Q) {{input.text}}".
    
    Args:
        answer_html: Raw answer HTML
        
    Returns:
        Cleaned answer HTML
    """
    if not answer_html:
        return ""
    
    # Remove "Q) {{input.text}}" pattern (case insensitive, with optional HTML tags)
    # Matches patterns like:
    # - <b>Q) {{input.text}}</b>
    # - Q) {{input.text}}
    # - <b>Q) {{input.text}}</b><p></p>
    cleaned = re.sub(
        r'<b>\s*Q\)\s*\{\{input\.text\}\}\s*</b>',
        '',
        answer_html,
        flags=re.IGNORECASE
    )
    cleaned = re.sub(
        r'Q\)\s*\{\{input\.text\}\}',
        '',
        cleaned,
        flags=re.IGNORECASE
    )
    
    # Remove empty <p></p> tags that might be left after removal
    cleaned = re.sub(r'<p>\s*</p>', '', cleaned)
    cleaned = re.sub(r'<p>\s*<p>', '<p>', cleaned)
    cleaned = re.sub(r'</p>\s*</p>', '</p>', cleaned)
    
    # Clean up any leading/trailing whitespace
    cleaned = cleaned.strip()
    
    return cleaned


def list_qnas(
    language_code: str,
    search: Optional[str] = None,
    top: int = 100,
    skip: int = 0,
) -> Dict[str, Any]:
    """
    List QnA pairs from database with pagination and search.
    
    Args:
        language_code: Language code ('en' or 'ja')
        search: Optional search query to filter by question or answer
        top: Maximum number of results per page
        skip: Number of results to skip for pagination
        
    Returns:
        Dict with QnA pairs list and pagination info
    """
    with ENGINE.begin() as conn:
        # Build base query
        query = text("""
            SELECT id, canonical_question, answer_html, language_code
            FROM qna_intent
            WHERE language_code = :lang_code
        """)
        
        params = {"lang_code": language_code}
        
        # Add search filter if provided
        if search:
            search_term = f"%{search.lower()}%"
            query = text("""
                SELECT id, canonical_question, answer_html, language_code
                FROM qna_intent
                WHERE language_code = :lang_code
                AND (
                    LOWER(canonical_question) LIKE :search
                    OR LOWER(answer_html) LIKE :search
                )
            """)
            params["search"] = search_term
        
        # Get total count
        count_query = text("""
            SELECT COUNT(*) as total
            FROM qna_intent
            WHERE language_code = :lang_code
        """)
        
        if search:
            count_query = text("""
                SELECT COUNT(*) as total
                FROM qna_intent
                WHERE language_code = :lang_code
                AND (
                    LOWER(canonical_question) LIKE :search
                    OR LOWER(answer_html) LIKE :search
                )
            """)
        
        count_result = conn.execute(count_query, params)
        total_count = count_result.scalar() or 0
        
        # Add pagination - build final query
        if search:
            final_query = text("""
                SELECT id, canonical_question, answer_html, language_code
                FROM qna_intent
                WHERE language_code = :lang_code
                AND (
                    LOWER(canonical_question) LIKE :search
                    OR LOWER(answer_html) LIKE :search
                )
                ORDER BY id DESC
                LIMIT :limit OFFSET :offset
            """)
        else:
            final_query = text("""
                SELECT id, canonical_question, answer_html, language_code
                FROM qna_intent
                WHERE language_code = :lang_code
                ORDER BY id DESC
                LIMIT :limit OFFSET :offset
            """)
        
        params["limit"] = top
        params["offset"] = skip
        
        # Execute query
        result = conn.execute(final_query, params)
        rows = result.fetchall()
        
        # Convert to list of dicts matching the expected format
        qnas = []
        for row in rows:
            # Clean the answer HTML to remove template placeholders
            cleaned_answer = clean_answer_html(row.answer_html)
            qnas.append({
                "id": str(row.id),
                "questions": [row.canonical_question],  # Single question as list for compatibility
                "answer": cleaned_answer,
                "source": "database",
                "language_code": row.language_code,
            })
        
        return {
            "value": qnas,
            "totalCount": total_count,
            "skip": skip,
            "top": top,
            "hasMore": (skip + top) < total_count,
        }


def get_qna(qna_id: int, language_code: str) -> Optional[Dict[str, Any]]:
    """
    Get a single QnA pair by ID.
    
    Args:
        qna_id: QnA ID
        language_code: Language code ('en' or 'ja')
        
    Returns:
        QnA dict or None if not found
    """
    with ENGINE.begin() as conn:
        result = conn.execute(
            text("""
                SELECT id, canonical_question, answer_html, language_code
                FROM qna_intent
                WHERE id = :qna_id AND language_code = :lang_code
            """),
            {"qna_id": qna_id, "lang_code": language_code}
        )
        row = result.fetchone()
        
        if not row:
            return None
        
        # Clean the answer HTML to remove template placeholders
        cleaned_answer = clean_answer_html(row.answer_html)
        
        return {
            "id": str(row.id),
            "questions": [row.canonical_question],
            "answer": cleaned_answer,
            "source": "database",
            "language_code": row.language_code,
        }


def update_qna(
    qna_id: int,
    language_code: str,
    canonical_question: Optional[str] = None,
    answer_html: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Update a QnA pair.
    
    Args:
        qna_id: QnA ID
        language_code: Language code ('en' or 'ja')
        canonical_question: Updated question (optional)
        answer_html: Updated answer (optional)
        
    Returns:
        Dict with operation status
    """
    with ENGINE.begin() as conn:
        # Check if QnA exists
        existing = get_qna(qna_id, language_code)
        if not existing:
            return {"error": f"QnA with id {qna_id} not found"}
        
        # Build update query dynamically based on what's provided
        updates = []
        params = {"qna_id": qna_id, "lang_code": language_code}
        
        if canonical_question is not None:
            updates.append("canonical_question = :question")
            params["question"] = canonical_question
        
        if answer_html is not None:
            # Clean the answer HTML to remove template placeholders before saving
            cleaned_answer = clean_answer_html(answer_html)
            updates.append("answer_html = :answer")
            params["answer"] = cleaned_answer
        
        if not updates:
            return {"error": "No fields to update"}
        
        update_clause = ", ".join(updates)
        query = text(f"""
            UPDATE qna_intent
            SET {update_clause}
            WHERE id = :qna_id AND language_code = :lang_code
        """)
        
        conn.execute(query, params)
        
        return {"ok": True, "status": "updated"}


def delete_qna(qna_id: int, language_code: str) -> Dict[str, Any]:
    """
    Delete a QnA pair.
    
    Args:
        qna_id: QnA ID
        language_code: Language code ('en' or 'ja')
        
    Returns:
        Dict with operation status
    """
    with ENGINE.begin() as conn:
        # Check if QnA exists
        existing = get_qna(qna_id, language_code)
        if not existing:
            return {"error": f"QnA with id {qna_id} not found"}
        
        conn.execute(
            text("""
                DELETE FROM qna_intent
                WHERE id = :qna_id AND language_code = :lang_code
            """),
            {"qna_id": qna_id, "lang_code": language_code}
        )
        
        return {"ok": True, "status": "deleted"}

