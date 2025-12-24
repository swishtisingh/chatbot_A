from __future__ import annotations

import base64
import logging
import re
import os
import asyncio
import uuid
import time
from datetime import datetime
from typing import Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, Response, UploadFile, File
from pydantic import BaseModel

from app.services.admin_service import admin_guard, super_guard
from app.services.azure_qna import list_qnas, update_qna, delete_qna, add_qna, deploy_project, _safe_base64_decode_to_bytes, _decode_answer_from_base64
from app.services.rag.rag_pipeline import clean_qna_answer
from app.core.settings import AZURE_QNA_PROJECT_EN, AZURE_QNA_PROJECT_JP
from app.services.blob_client import upload_file_with_sas
from app.core.database import ENGINE
from app.core.models import BulkUploadJob
from sqlalchemy.orm import sessionmaker
from sqlalchemy import text
import json

logger = logging.getLogger(__name__)

router = APIRouter(tags=["admin"])

# Database session factory for job storage
SessionLocal = sessionmaker(bind=ENGINE)


# Helper functions for database job storage
def _get_db_session():
    """Get a database session for job operations."""
    return SessionLocal()


def _create_job(job_id: str, filename: str, language: str) -> None:
    """Create a new job in the database."""
    db = _get_db_session()
    try:
        job = BulkUploadJob(
            job_id=job_id,
            status="pending",
            progress=0,
            result=None,
            error=None,
            filename=filename,
            language=language
        )
        db.add(job)
        db.commit()
    except Exception as e:
        db.rollback()
        logger.error(f"[Admin QnA] Failed to create job {job_id} in database: {e}")
        raise
    finally:
        db.close()


def _get_job(job_id: str) -> Optional[Dict[str, Any]]:
    """Get a job from the database."""
    db = _get_db_session()
    try:
        job = db.query(BulkUploadJob).filter(BulkUploadJob.job_id == job_id).first()
        if not job:
            return None
        
        # Parse result JSON if it exists
        result = None
        if job.result:
            try:
                result = json.loads(job.result)
            except (json.JSONDecodeError, TypeError):
                result = job.result
        
        return {
            "status": job.status,
            "progress": job.progress,
            "result": result,
            "error": job.error,
            "created_at": job.created_at.isoformat() if job.created_at else None,
            "updated_at": job.updated_at.isoformat() if job.updated_at else None,
            "filename": job.filename,
            "language": job.language
        }
    except Exception as e:
        logger.error(f"[Admin QnA] Failed to get job {job_id} from database: {e}")
        return None
    finally:
        db.close()


def _update_job(job_id: str, **kwargs) -> None:
    """Update job fields in the database."""
    db = _get_db_session()
    try:
        job = db.query(BulkUploadJob).filter(BulkUploadJob.job_id == job_id).first()
        if not job:
            logger.warning(f"[Admin QnA] Job {job_id} not found in database for update")
            return
        
        # Update fields
        if "status" in kwargs:
            job.status = kwargs["status"]
        if "progress" in kwargs:
            job.progress = kwargs["progress"]
        if "result" in kwargs:
            # Serialize result to JSON string
            result_value = kwargs["result"]
            if result_value is not None:
                if isinstance(result_value, (dict, list)):
                    job.result = json.dumps(result_value)
                else:
                    job.result = str(result_value)
            else:
                job.result = None
        if "error" in kwargs:
            job.error = kwargs["error"]
        if "filename" in kwargs:
            job.filename = kwargs["filename"]
        if "language" in kwargs:
            job.language = kwargs["language"]
        
        # Always update updated_at timestamp
        job.updated_at = datetime.utcnow()
        
        db.commit()
    except Exception as e:
        db.rollback()
        logger.error(f"[Admin QnA] Failed to update job {job_id} in database: {e}")
    finally:
        db.close()


def decode_base64_answer(answer: str, metadata: Optional[dict] = None) -> str:
    """
    Decode base64-encoded answer if metadata indicates it's base64 encoded.
    
    Args:
        answer: The answer text (may be base64 encoded)
        metadata: Metadata dict that may contain 'base64_encoded' flag
        
    Returns:
        Decoded HTML string if base64 encoded, otherwise original answer
    """
    if not answer:
        return answer
    # Reuse the shared decoder with a guard to avoid false positives
    return _decode_answer_from_base64(answer, metadata or {}, source="admin_qna")


class UpdateQnARequest(BaseModel):
    questions: Optional[list[str]] = None
    answer: Optional[str] = None
    metadata: Optional[dict] = None


class AddQnARequest(BaseModel):
    questions: list[str]
    answer: str
    source: Optional[str] = "Editorial"
    metadata: Optional[dict] = None


@router.get("/admin/qna")
def get_qnas(
    language: str = Query("en", description="Language: en or ja"),
    source: Optional[str] = Query(None, description="Filter by source"),
    top: int = Query(100, ge=1, le=1000, description="Maximum results per page"),
    skip: int = Query(0, ge=0, description="Skip results for pagination"),
    search: Optional[str] = Query(None, description="Search in questions and answers"),
    _: str = Depends(super_guard),
    response: Response = Response(),
):
    """List QnA pairs from Azure QnA project with pagination and search."""
    
    project_name = AZURE_QNA_PROJECT_EN if language.lower() == "en" else AZURE_QNA_PROJECT_JP
    
    if not project_name:
        logger.error(f"[Admin QnA] Project not configured for language: {language}")
        raise HTTPException(status_code=400, detail=f"Azure QnA project not configured for language: {language}")
    
    logger.info(f"[Admin QnA] Fetching QnAs: project={project_name}, language={language}, top={top}, skip={skip}, search={search}")
    
    try:
        # CRITICAL: Fetch ALL records using proper pagination (Azure has max limit of ~1000 per request)
        # We need to paginate properly to get complete dataset
        all_qnas = []
        fetch_skip = 0
        batch_size = 1000  # Maximum batch size for Azure QnA API
        max_batches = 50  # Safety limit (50 * 1000 = 50,000 max QnAs)

        for batch_num in range(1, max_batches + 1):
            # Add delay between requests to avoid rate limiting (except for first request)
            if batch_num > 1:
                delay_seconds = 1.2  # Slightly more than Azure's 1 second requirement
                logger.debug(f"[Admin QnA] Waiting {delay_seconds}s before next batch to avoid rate limiting...")
                time.sleep(delay_seconds)
            
            result = list_qnas(project_name, source=source, top=batch_size, skip=fetch_skip)

            if "error" in result:
                error_msg = result.get("error", "Unknown error")
                error_details = result.get("details", "")
                
                # Check if it's a 429 rate limit error - retry with backoff
                if "429" in error_msg or "rate limit" in error_msg.lower():
                    logger.warning(f"[Admin QnA] Rate limit hit (429), retrying with backoff...")
                    max_retries = 3
                    retry_delay = 2.0  # Start with 2 seconds
                    
                    for retry in range(max_retries):
                        time.sleep(retry_delay)
                        logger.info(f"[Admin QnA] Retry {retry + 1}/{max_retries} after {retry_delay}s delay...")
                        result = list_qnas(project_name, source=source, top=batch_size, skip=fetch_skip)
                        
                        if "error" not in result:
                            logger.info(f"[Admin QnA] Retry successful!")
                            break
                        
                        # Exponential backoff: 2s, 4s, 8s
                        retry_delay *= 2
                    
                    # If still error after retries, check if we have partial results
                    if "error" in result:
                        if all_qnas:
                            logger.warning(f"[Admin QnA] Rate limit persists after retries. Returning {len(all_qnas)} QnAs fetched so far.")
                            break  # Return partial results
                        else:
                            logger.error(f"[Admin QnA] Rate limit error after retries: {error_msg}")
                            raise HTTPException(
                                status_code=429,
                                detail=f"Rate limit exceeded. Please try again later. {error_details[:200]}" if error_details else error_msg
                            )
                else:
                    # Non-rate-limit error
                    logger.error(f"[Admin QnA] Error from list_qnas: {error_msg}, details: {error_details}")
                    raise HTTPException(
                        status_code=500,
                        detail=f"{error_msg}. Details: {error_details[:200]}" if error_details else error_msg
                    )

            batch_qnas = result.get("value", [])
            if not batch_qnas:
                # No more records
                logger.info(f"[Admin QnA] Fetched all QnAs in {batch_num - 1} batches, total: {len(all_qnas)}")
                break

            all_qnas.extend(batch_qnas)

            # Check if we got fewer results than requested - means we've reached the end
            if len(batch_qnas) < batch_size:
                logger.info(f"[Admin QnA] Fetched all QnAs in {batch_num} batches (partial batch), total: {len(all_qnas)}")
                break

            fetch_skip += batch_size

            # Log progress every 5 batches
            if batch_num % 5 == 0:
                logger.info(f"[Admin QnA] Fetched {batch_num} batches, total: {len(all_qnas)} QnAs so far...")

        logger.info(f"[Admin QnA] Total QnAs fetched: {len(all_qnas)}")
        
        # Helper function to normalize metadata (Azure QnA may return it as list or dict)
        def normalize_metadata(metadata):
            """Convert metadata from list format to dict if needed."""
            if not metadata:
                return {}
            if isinstance(metadata, dict):
                return metadata
            if isinstance(metadata, list):
                # Convert list of {key, value} objects to dict
                result_dict = {}
                for item in metadata:
                    if isinstance(item, dict) and "key" in item and "value" in item:
                        result_dict[item["key"]] = item["value"]
                return result_dict
            return {}
        
        # Decode base64 answers and clean them, and normalize metadata
        for qna in all_qnas:
            # Normalize metadata first
            raw_metadata = qna.get("metadata", {})
            metadata = normalize_metadata(raw_metadata)
            qna["metadata"] = metadata  # Update with normalized metadata
            
            if "answer" in qna:
                answer = qna["answer"]
                
                # First decode base64 if metadata indicates it's encoded
                decoded_answer = decode_base64_answer(answer, metadata)
                
                # Then use clean_qna_answer for "HTML64:" prefix format (if still needed)
                decoded_answer = clean_qna_answer(decoded_answer)
                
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
        
        # Sort by lastModified timestamp (if available) or ID in descending order (newest first)
        # This ensures newly added and recently edited items appear at the top
        qnas_with_timestamp = 0
        qnas_by_id_only = 0
        
        def get_sort_key(qna):
            # First priority: lastModified timestamp (for edited items)
            metadata = qna.get("metadata", {})
            if not isinstance(metadata, dict):
                metadata = normalize_metadata(metadata)
            
            last_modified = metadata.get("lastModified")
            if last_modified:
                try:
                    # Parse Unix timestamp (milliseconds since epoch) stored as string
                    # Convert to int for numeric sorting - higher number = newer
                    timestamp_ms = int(last_modified)
                    return (1, timestamp_ms)  # Priority 1 = has timestamp
                except (ValueError, TypeError):
                    pass
            
            # Second priority: ID (for newly added items that haven't been edited)
            qna_id = qna.get("id")
            if qna_id is not None:
                try:
                    # Try to convert to int for numeric sorting
                    id_value = int(qna_id)
                    return (0, id_value)  # Priority 0 = ID only
                except (ValueError, TypeError):
                    # If it's a string or other type, try to extract number or use 0
                    if isinstance(qna_id, str) and qna_id.isdigit():
                        return (0, int(qna_id))
            
            return (0, 0)
        
        # Count QnAs with timestamps before sorting
        for qna in all_qnas:
            metadata = qna.get("metadata", {})
            if not isinstance(metadata, dict):
                metadata = normalize_metadata(metadata)
            if metadata.get("lastModified"):
                qnas_with_timestamp += 1
            else:
                qnas_by_id_only += 1
        
        # Sort in descending order (newest first)
        all_qnas.sort(key=get_sort_key, reverse=True)
        
        # Log sorting results
        first_3_ids = [q.get('id') for q in all_qnas[:3]]
        first_3_metadata = []
        for q in all_qnas[:3]:
            meta = q.get("metadata", {})
            if not isinstance(meta, dict):
                meta = normalize_metadata(meta)
            first_3_metadata.append(meta.get("lastModified", "none"))
        
        logger.info(f"[Admin QnA] Sorted {len(all_qnas)} QnAs - QnAs with lastModified: {qnas_with_timestamp}, by ID only: {qnas_by_id_only}")
        logger.info(f"[Admin QnA] First 3 IDs: {first_3_ids}, their lastModified: {first_3_metadata}")
        
        # Get total count before pagination
        total_count = len(all_qnas)
        
        # Apply pagination (always paginate in memory after filtering)
        paginated_qnas = all_qnas[skip:skip + top]
        
        logger.info(f"[Admin QnA] Total records: {total_count}, returning {len(paginated_qnas)} records (skip={skip}, top={top})")
        
        # Set cache-control headers to prevent caching, especially important on dev
        if response:
            response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        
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
async def patch_qna(
    qna_id: str,
    body: UpdateQnARequest,
    language: str = Query("en", description="Language: en or ja"),
    _: str = Depends(super_guard),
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

        # Deploy project after successful update
        logger.info(f"[Admin QnA] QnA updated successfully, deploying project: {project_name}")
        deploy_result = deploy_project(project_name=project_name, deployment_name="production")

        if "error" in deploy_result:
            # Log deployment error but don't fail the update operation
            logger.warning(f"[Admin QnA] Deployment failed after update: {deploy_result.get('error')}")
            # Still return success for the update, but include deployment warning
            result["deployment_warning"] = f"Update succeeded but deployment failed: {deploy_result.get('error')}"
        else:
            logger.info(f"[Admin QnA] Project deployed successfully after update")
            result["deployed"] = True

        # Trigger async cache sync in background
        print(f"\n[Admin QnA] ✏️  UPDATE completed - Triggering cache sync (lang={language})")
        from app.services.qna_cache_service import trigger_cache_sync
        trigger_cache_sync(language.lower())

        return result
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"[Admin QnA] Unexpected error: {exc}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(exc)}")


@router.post("/admin/qna")
async def create_qna(
    body: AddQnARequest,
    language: str = Query("en", description="Language: en or ja"),
    _: str = Depends(super_guard),
):
    """Add a new QnA pair."""
    import logging
    logger = logging.getLogger(__name__)

    project_name = AZURE_QNA_PROJECT_EN if language.lower() == "en" else AZURE_QNA_PROJECT_JP

    if not project_name:
        raise HTTPException(status_code=400, detail=f"Azure QnA project not configured for language: {language}")

    if not body.questions or len(body.questions) == 0:
        raise HTTPException(status_code=400, detail="At least one question is required")

    if not body.answer or not body.answer.strip():
        raise HTTPException(status_code=400, detail="Answer is required")

    logger.info(f"[Admin QnA] Adding QnA: project={project_name}, language={language}, questions_count={len(body.questions)}")

    try:
        result = add_qna(
            project_name=project_name,
            questions=body.questions,
            answer=body.answer,
            source=body.source or "Editorial",
            metadata=body.metadata,
        )

        if "error" in result:
            error_msg = result.get("error", "Unknown error")
            error_details = result.get("details", "")
            logger.error(f"[Admin QnA] Add error: {error_msg}, details: {error_details}")
            raise HTTPException(
                status_code=500,
                detail=f"{error_msg}. Details: {error_details[:200]}" if error_details else error_msg
            )

        # Deploy project after successful add
        logger.info(f"[Admin QnA] QnA added successfully, deploying project: {project_name}")
        deploy_result = deploy_project(project_name=project_name, deployment_name="production")

        if "error" in deploy_result:
            # Log deployment error but don't fail the add operation
            logger.warning(f"[Admin QnA] Deployment failed after add: {deploy_result.get('error')}")
            # Still return success for the add, but include deployment warning
            result["deployment_warning"] = f"Add succeeded but deployment failed: {deploy_result.get('error')}"
        else:
            logger.info(f"[Admin QnA] Project deployed successfully after add")
            result["deployed"] = True

        # Trigger async cache sync in background
        print(f"\n[Admin QnA] ➕ CREATE completed - Triggering cache sync (lang={language})")
        from app.services.qna_cache_service import trigger_cache_sync
        trigger_cache_sync(language.lower())

        return result
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"[Admin QnA] Unexpected error: {exc}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(exc)}")


@router.delete("/admin/qna/{qna_id}")
async def remove_qna(
    qna_id: str,
    language: str = Query("en", description="Language: en or ja"),
    _: str = Depends(super_guard),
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

        # Deploy project after successful delete
        logger.info(f"[Admin QnA] QnA deleted successfully, deploying project: {project_name}")
        deploy_result = deploy_project(project_name=project_name, deployment_name="production")

        if "error" in deploy_result:
            # Log deployment error but don't fail the delete operation
            logger.warning(f"[Admin QnA] Deployment failed after delete: {deploy_result.get('error')}")
            # Still return success for the delete, but include deployment warning
            result["deployment_warning"] = f"Delete succeeded but deployment failed: {deploy_result.get('error')}"
        else:
            logger.info(f"[Admin QnA] Project deployed successfully after delete")
            result["deployed"] = True

        # Trigger async cache sync in background
        print(f"\n[Admin QnA] ➖ DELETE completed - Triggering cache sync (lang={language})")
        from app.services.qna_cache_service import trigger_cache_sync
        trigger_cache_sync(language.lower())

        return result
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"[Admin QnA] Unexpected error: {exc}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(exc)}")


def _parse_excel_batch_rows(batch_df, batch_num, total_batches, question_col, answer_col, answer_col_idx,
                            worksheet, has_text_headers, source_name, seen_questions_shared, lock, excel_data=None):
    """
    Parse a batch of Excel rows.
    This function processes a subset of rows and returns QnAs, errors, and duplicates.

    NOTE: Duplicates within the Excel file are allowed - they will be handled during
    the upload phase where replace_existing=True will update existing Azure QnAs.
    Duplicates within the file are tracked for reporting but not rejected.

    Args:
        excel_data: Original Excel file bytes (required for reading rich text from shared strings)
    """
    from app.services.azure_qna import (
        _convert_excel_cell_to_html, _process_structured_links,
        _add_answer_prefix, _encode_answer_to_base64, _chunk_base64_answer,
        _sanitize_metadata_value, _truncate_metadata_value
    )
    import pandas as pd
    import re
    from openpyxl.utils import get_column_letter

    qnas = []
    errors = []
    duplicate_questions = []
    header_offset = 1 if has_text_headers else 0
    
    for idx, row in batch_df.iterrows():
        try:
            question = str(row[question_col]).strip() if pd.notna(row[question_col]) else ""
            
            # Skip empty rows
            if not question or question.lower() == 'nan':
                continue
            
            # Get answer cell from openpyxl worksheet for formatting
            excel_row_num = idx + header_offset + 1
            
            # Get answer cell object from openpyxl
            answer_cell = None
            cell_coord = None
            if answer_col_idx is not None and excel_row_num <= worksheet.max_row:
                answer_col_letter = get_column_letter(answer_col_idx + 1)
                cell_coord = f"{answer_col_letter}{excel_row_num}"
                try:
                    answer_cell = worksheet[cell_coord]
                except Exception:
                    pass
            
            # Get default answer text from pandas
            default_answer = str(row[answer_col]).strip() if pd.notna(row[answer_col]) else ""

            # Convert Excel cell formatting to HTML
            if answer_cell:
                answer_html = _convert_excel_cell_to_html(answer_cell, default_answer, worksheet=worksheet, cell_coord=cell_coord, excel_data=excel_data)
            else:
                answer_html = f"<p>{default_answer}</p>" if default_answer else ""

            # Skip if answer is empty
            if not answer_html or answer_html == "<p></p>":
                continue

            # Get Answer_Text cell (if exists) for structured link processing
            answer_text_cell = None
            answer_text_col_idx = None
            for col_idx, col in enumerate(batch_df.columns):
                col_lower = str(col).strip().lower()
                if col_lower in ['answer_text', 'answer text']:
                    answer_text_col_idx = col_idx
                    break

            if answer_text_col_idx is not None and excel_row_num <= worksheet.max_row:
                answer_text_col_letter = get_column_letter(answer_text_col_idx + 1)
                answer_text_cell_coord = f"{answer_text_col_letter}{excel_row_num}"
                try:
                    answer_text_cell = worksheet[answer_text_cell_coord]
                except Exception:
                    pass

            # Process structured link columns
            answer_html = _process_structured_links(answer_html, row, list(batch_df.columns),
                                                    answer_text_cell=answer_text_cell,
                                                    worksheet=worksheet,
                                                    excel_data=excel_data)
            
            # Normalize question for duplicate checking
            question_normalized = question.lower().strip()

            # Check for duplicates (thread-safe)
            # NOTE: We allow duplicates - just track them for reporting
            # The upload phase will handle updates via replace_existing=True
            with lock:
                if question_normalized in seen_questions_shared:
                    duplicate_questions.append(f"Row {idx + 2}: Duplicate question '{question[:50]}...' (will be processed as separate entry)")
                # Always track this question
                seen_questions_shared.add(question_normalized)
            
            # Truncate question to 1,000 characters
            if len(question) > 1000:
                question = question[:1000]
                errors.append(f"Row {idx + 2}: Question truncated to 1000 characters")
            
            # Add prefix and encode
            answer_html = _add_answer_prefix(answer_html)
            encoded_answer, was_encoded = _encode_answer_to_base64(answer_html)
            chunks = _chunk_base64_answer(encoded_answer, chunk_size=20000)
            
            # Build metadata from other columns
            excluded_cols = [question_col, answer_col, 'Answer_Text', 'Answer Text']
            for col in batch_df.columns:
                col_lower = str(col).strip().lower()
                if re.match(r'link[_\s]*(text|url)[_\s]*\d+|link[_\s]*\d+', col_lower):
                    excluded_cols.append(col)
            
            metadata = {}
            for col in batch_df.columns:
                col_lower = str(col).strip().lower()
                if col in excluded_cols or col_lower in [c.lower() for c in excluded_cols]:
                    continue
                
                if pd.notna(row[col]):
                    raw_value = str(row[col])
                    sanitized_value = _sanitize_metadata_value(raw_value)
                    truncated_value = _truncate_metadata_value(sanitized_value, max_length=500)
                    metadata[str(col).lower().replace(' ', '_')] = truncated_value
            
            # Always set base64_encoded since we always encode now
            metadata['base64_encoded'] = 'true'
            
            # Truncate all metadata values one more time to ensure compliance
            final_metadata = {}
            for key, value in metadata.items():
                final_metadata[key] = _truncate_metadata_value(value, max_length=500)
            metadata = final_metadata
            
            # Handle chunking if answer is too large
            if len(chunks) == 1:
                # Single QnA - no chunking needed
                qna_entry = {
                    "questions": [question],
                    "answer": encoded_answer,
                    "source": source_name,
                    "metadata": metadata
                }
                qnas.append(qna_entry)
            else:
                # Multiple chunks - create separate QnAs
                base_question = question
                for chunk_index, chunk in enumerate(chunks):
                    chunk_metadata = metadata.copy()
                    chunk_metadata['chunk_index'] = str(chunk_index)
                    chunk_metadata['chunk_total'] = str(len(chunks))

                    if chunk_index == 0:
                        chunk_questions = [question]
                    else:
                        chunk_questions = [f"{base_question} [part {chunk_index + 1}]"]

                    qna_entry = {
                        "questions": chunk_questions,
                        "answer": chunk,
                        "source": source_name,
                        "metadata": chunk_metadata
                    }
                    qnas.append(qna_entry)
            
        except Exception as row_err:
            errors.append(f"Row {idx + 2}: Error processing row: {str(row_err)[:200]}")
            logger.warning(f"[Excel Parser] Batch {batch_num}, Row {idx + 2}: Error: {row_err}")

    return {
        "qnas": qnas,
        "errors": errors,
        "duplicate_questions": duplicate_questions,
        "batch_num": batch_num
    }


def _parse_excel_with_progress(excel_data: bytes, source_name: str, filename: str, job_id: str):
    """
    Parse Excel file with progress updates using batch-wise multithreading.
    Processes rows in batches using ThreadPoolExecutor for parallel processing.
    """
    import pandas as pd
    from io import BytesIO
    from openpyxl import load_workbook
    from openpyxl.utils import get_column_letter
    from concurrent.futures import ThreadPoolExecutor, as_completed
    import threading
    
    # Update initial parsing status
    _update_job(job_id, status="parsing", progress=5)
    
    try:
        # Load workbook with openpyxl
        workbook = load_workbook(BytesIO(excel_data), data_only=False, keep_links=True)
        worksheet = workbook.active
        
        # Read Excel file with pandas
        df_raw = pd.read_excel(BytesIO(excel_data), engine='openpyxl', header=None)
        
        # Check if first row looks like headers
        has_text_headers = False
        if len(df_raw) > 0:
            first_row = df_raw.iloc[0]
            has_text_headers = any(
                pd.notna(val) and isinstance(val, str) and len(str(val).strip()) > 0 
                for val in first_row.values
            )
            
            if has_text_headers:
                df_raw.columns = [str(val).strip() if pd.notna(val) else f"Column_{i}" for i, val in enumerate(first_row)]
                df = df_raw[1:].reset_index(drop=True)
            else:
                df = df_raw.copy()
                if len(df.columns) >= 2:
                    df.columns = ['question', 'answer'] + [f"Column_{i}" for i in range(2, len(df.columns))]
                else:
                    df.columns = [f"Column_{i}" for i in range(len(df.columns))]
        else:
            df = df_raw
        
        # Clean up column names
        df.columns = [str(col).strip() if pd.notna(col) and str(col).strip() != 'nan' else f"Column_{i}" 
                      for i, col in enumerate(df.columns)]
        df = df.dropna(axis=1, how='all')
        
        # Find question and answer columns
        question_col = None
        answer_col = None
        for col in df.columns:
            col_lower = str(col).strip().lower()
            if col_lower in ['question(s)', 'question', 'questions', 'q', 'qno']:
                question_col = col
            elif col_lower in ['answer', 'answers', 'a', 'ans']:
                answer_col = col
        
        # Infer columns if not found
        if not question_col and len(df.columns) >= 1:
            first_col = str(df.columns[0]).strip().lower()
            if first_col not in ['unnamed: 0', 'index', 'id', 'no', 'number', 'unnamed', 'nan', 'column_0']:
                question_col = df.columns[0]
            elif first_col == 'column_0':
                question_col = df.columns[0]
        
        if not answer_col and len(df.columns) >= 2:
            second_col = str(df.columns[1]).strip().lower()
            if second_col not in ['unnamed: 0', 'index', 'id', 'no', 'number', 'unnamed', 'nan', 'column_1']:
                answer_col = df.columns[1]
            elif second_col == 'column_1':
                answer_col = df.columns[1]
        
        if not question_col:
            return {
                "error": f"Excel file must have a 'Question(s)' or 'Question' column. Found columns: {list(df.columns)}"
            }
        
        if not answer_col:
            return {
                "error": f"Excel file must have an 'Answer' column. Found columns: {list(df.columns)}"
            }
        
        # Find column indices
        question_col_idx = None
        answer_col_idx = None
        for i, col in enumerate(df.columns):
            if col == question_col:
                question_col_idx = i
            if col == answer_col:
                answer_col_idx = i
        
        total_rows = len(df)
        if total_rows == 0:
            return {
                "error": "Excel file has no data rows"
            }
        
        # Split into batches for parallel processing
        # Use batch size of 500 rows per thread for good balance
        batch_size = 500
        total_batches = (total_rows + batch_size - 1) // batch_size
        
        logger.info(f"[Admin QnA] [Job {job_id}] Parsing {total_rows} rows in {total_batches} batches using multithreading...")

        # Shared state for duplicate detection (thread-safe)
        seen_questions_shared = set()  # Track which questions we've seen for reporting
        lock = threading.Lock()

        all_qnas = []
        all_errors = []
        all_duplicate_questions = []
        
        # Process batches in parallel using ThreadPoolExecutor
        # Use min(8, total_batches) threads to avoid overwhelming the system
        max_workers = min(8, total_batches)
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit all batch tasks
            future_to_batch = {}
            for batch_num in range(total_batches):
                start_idx = batch_num * batch_size
                end_idx = min(start_idx + batch_size, total_rows)
                batch_df = df.iloc[start_idx:end_idx].copy()
                
                future = executor.submit(
                    _parse_excel_batch_rows,
                    batch_df, batch_num + 1, total_batches,
                    question_col, answer_col, answer_col_idx,
                    worksheet, has_text_headers, source_name,
                    seen_questions_shared, lock, excel_data
                )
                future_to_batch[future] = batch_num + 1
            
            # Process completed batches and update progress
            completed_batches = 0
            for future in as_completed(future_to_batch):
                batch_num = future_to_batch[future]
                try:
                    batch_result = future.result()
                    all_qnas.extend(batch_result["qnas"])
                    all_errors.extend(batch_result["errors"])
                    all_duplicate_questions.extend(batch_result["duplicate_questions"])
                    
                    completed_batches += 1
                    # Update progress: 5% (start) to 15% (complete)
                    # Progress increases as batches complete
                    progress = 5 + int((completed_batches / total_batches) * 10)
                    progress = min(15, max(5, progress))
                    _update_job(job_id, status="parsing", progress=progress)
                    
                    logger.info(f"[Admin QnA] [Job {job_id}] Batch {batch_num}/{total_batches} completed: {len(batch_result['qnas'])} QnAs parsed")
                    
                except Exception as batch_err:
                    logger.error(f"[Admin QnA] [Job {job_id}] Batch {batch_num} failed: {batch_err}")
                    all_errors.append(f"Batch {batch_num}: {str(batch_err)[:200]}")
        
        logger.info(f"[Admin QnA] [Job {job_id}] Parsing complete: {len(all_qnas)} QnAs, {len(all_errors)} errors, {len(all_duplicate_questions)} duplicates")

        # De-duplicate QnAs within the parsed data (keep last occurrence)
        # This prevents Azure from rejecting duplicate questions in the same batch
        qna_map = {}
        for qna in all_qnas:
            questions = qna.get("questions", [])
            if questions:
                # Use first question as key (normalized)
                question_normalized = questions[0].lower().strip()
                # Last occurrence wins (overwrites previous)
                qna_map[question_normalized] = qna

        deduplicated_qnas = list(qna_map.values())
        duplicates_merged = len(all_qnas) - len(deduplicated_qnas)

        if duplicates_merged > 0:
            logger.info(f"[Admin QnA] [Job {job_id}] Merged {duplicates_merged} duplicate questions (kept last occurrence)")

        # Update final parsing progress
        _update_job(job_id, status="parsing", progress=15)

        return {
            "qnas": deduplicated_qnas,
            "errors": all_errors,
            "duplicate_questions": all_duplicate_questions,
            "total_rows": total_rows,
            "valid_rows": len(deduplicated_qnas),
            "duplicates_skipped": len(all_duplicate_questions),
            "duplicates_merged": duplicates_merged
        }
        
    except Exception as exc:
        logger.exception(f"[Admin QnA] [Job {job_id}] Excel parsing error: {exc}")
        return {
            "error": f"Failed to parse Excel file: {type(exc).__name__}: {exc}"
        }


def _batch_upload_with_progress(project_name: str, qnas: list, batch_size: int, max_retries: int, replace_existing: bool, job_id: str):
    """
    Batch upload QnAs with progress updates.
    Updates job progress incrementally as batches complete.
    Progress formula: (uploaded + failed) / total * 100, mapped to 20-80% range
    """
    from app.services.azure_qna import (
        _build_question_to_qna_map, _get_authoring_url, _get_authoring_headers,
        _add_answer_prefix, _is_base64_encoded, _truncate_metadata_value,
        _wait_for_operation
    )
    import requests
    import time
    import base64
    
    total_qnas = len(qnas)
    if total_qnas == 0:
        _update_job(job_id, status="uploading_qnas", progress=80)
        return {
            "ok": True,
            "total_uploaded": 0,
            "total_updated": 0,
            "total_added": 0,
            "total_batches": 0,
            "errors": [],
            "failed_qnas": []
        }
    
    # Update status to uploading - start at 20%
    _update_job(job_id, status="uploading_qnas", progress=20)
    
    # Build question map if replacing existing
    question_map = {}
    if replace_existing:
        question_map = _build_question_to_qna_map(project_name)
    
    # Split QnAs into updates and adds
    qnas_to_update = []
    qnas_to_add = []
    
    for qna in qnas:
        questions = qna.get("questions", [])
        if not questions:
            continue
        
        # Check if any question variation exists
        found_match = None
        for question in questions:
            normalized = question.lower().strip()
            if normalized in question_map:
                found_match = question_map[normalized]
                break
        
        if found_match:
            qna_with_id = qna.copy()
            qna_with_id["id"] = found_match["id"]
            qnas_to_update.append(qna_with_id)
        else:
            qnas_to_add.append(qna)
    
    url = _get_authoring_url(project_name, "/qnas")
    headers = _get_authoring_headers()
    params = {"api-version": "2021-10-01"}
    
    errors = []
    failed_qnas = []
    total_uploaded = 0
    total_updated = 0
    total_added = 0
    total_processed = 0  # Track uploaded + failed
    
    # Process updates in batches
    if qnas_to_update:
        update_batches = (len(qnas_to_update) + batch_size - 1) // batch_size
        logger.info(f"[Admin QnA] [Job {job_id}] Processing {len(qnas_to_update)} updates in {update_batches} batches...")
        
        for batch_num in range(update_batches):
            start_idx = batch_num * batch_size
            end_idx = min(start_idx + batch_size, len(qnas_to_update))
            batch_qnas = qnas_to_update[start_idx:end_idx]
            
            # Build update payload
            payload = []
            for qna in batch_qnas:
                qna_id = qna.get("id")
                if not qna_id:
                    continue
                
                answer = qna.get("answer", "")
                metadata = qna.get("metadata", {})
                is_base64 = metadata.get("base64_encoded") == "true"
                if is_base64 and _is_base64_encoded(answer):
                    try:
                        decoded = base64.b64decode(answer).decode('utf-8')
                        decoded = _add_answer_prefix(decoded)
                        answer = base64.b64encode(decoded.encode('utf-8')).decode('ascii')
                    except Exception:
                        pass
                else:
                    answer = _add_answer_prefix(answer)
                
                update_metadata = qna.get("metadata", {})
                
                # Filter out system metadata keys that Azure rejects (case-insensitive)
                # - system_metadata_* (Azure rejects these)
                # - lastModified/lastmodified (internal timestamp, not for filtering) - case-insensitive
                # - base64_encoded (internal flag, not for filtering)
                # - Tracking metadata fields starting with _ (internal use only)
                filtered_update_metadata = {
                    k: v for k, v in update_metadata.items() 
                    if not k.startswith('system_metadata_') 
                    and not k.startswith('_')  # Remove tracking fields like _row_number, _question_preview, etc.
                    and k.lower() not in ['lastmodified', 'base64_encoded']
                }
                
                truncated_update_metadata = {}
                for key, value in filtered_update_metadata.items():
                    truncated_update_metadata[key] = _truncate_metadata_value(value, max_length=500)
                
                update_value = {
                    "id": qna_id,
                    "answer": answer,
                    "questions": qna.get("questions"),
                    "source": qna.get("source", "Editorial"),
                }
                
                # Only include metadata if there are user-provided entries (not empty)
                if truncated_update_metadata:
                    update_value["metadata"] = truncated_update_metadata
                
                payload.append({"op": "replace", "value": update_value})
            
            if not payload:
                continue
            
            # Upload batch with retries
            batch_success = False
            for retry in range(max_retries):
                try:
                    response = requests.patch(url, json=payload, headers=headers, params=params, timeout=60)
                    if response.status_code in [200, 202, 207]:
                        # CRITICAL: Wait for Azure operation to complete before next batch
                        operation_location = response.headers.get("operation-location") or response.headers.get("Operation-Location")
                        if operation_location:
                            logger.info(f"[Admin QnA] [Job {job_id}] Batch {batch_num + 1} accepted, waiting for operation to complete...")
                            wait_result = _wait_for_operation(project_name, operation_location, max_wait=300)
                            if "error" in wait_result:
                                logger.warning(f"[Admin QnA] [Job {job_id}] Batch {batch_num + 1} operation check failed: {wait_result.get('error')}")

                        batch_success = True
                        batch_uploaded = len(payload)
                        total_uploaded += batch_uploaded
                        total_updated += batch_uploaded
                        total_processed += batch_uploaded
                        break
                    else:
                        # Parse error response properly
                        try:
                            error_json = response.json()
                            error_details = error_json.get("error", {})
                            error_code = error_details.get("code", "UnknownError")
                            error_message = error_details.get("message", "Unknown error")
                            details_list = error_details.get("details", [])
                            
                            # Extract detailed error messages
                            detail_messages = []
                            for detail in details_list:
                                if isinstance(detail, dict):
                                    detail_msg = detail.get("message", str(detail))
                                    detail_messages.append(detail_msg)
                                else:
                                    detail_messages.append(str(detail))
                            
                            if detail_messages:
                                full_error = f"{error_code}: {error_message}. Details: {'; '.join(detail_messages)}"
                            else:
                                full_error = f"{error_code}: {error_message}"
                        except:
                            # Fallback to text if JSON parsing fails
                            full_error = response.text[:500] if response.text else f"HTTP {response.status_code}"
                        
                        error_msg = f"Batch {batch_num + 1} failed (HTTP {response.status_code}): {full_error}"
                        
                        # Check if error indicates KB is already processing (should wait, not retry immediately)
                        if "already" in full_error.lower() and ("deploying" in full_error.lower() or "importing" in full_error.lower() or "processing" in full_error.lower() or "updated" in full_error.lower() or "updating" in full_error.lower()):
                            logger.warning(f"[Admin QnA] [Job {job_id}] {error_msg} - KB is busy, waiting longer before retry...")
                            if retry < max_retries - 1:
                                time.sleep(15 + (3 ** retry))  # Longer wait for busy KB: 18, 24, 42 seconds
                                continue
                        
                        if retry < max_retries - 1:
                            logger.warning(f"[Admin QnA] [Job {job_id}] {error_msg}, retrying...")
                            time.sleep(2 ** retry)  # Exponential backoff
                        else:
                            errors.append(error_msg)
                            logger.error(f"[Admin QnA] [Job {job_id}] {error_msg} - Max retries reached")
                            # Mark all QnAs in this batch as failed
                            for qna in batch_qnas:
                                failed_qnas.append({
                                    "question": qna.get("questions", [""])[0] if qna.get("questions") else "Unknown",
                                    "error": error_msg
                                })
                            total_processed += len(batch_qnas)
                except Exception as e:
                    error_msg = f"Batch {batch_num + 1} exception: {str(e)[:200]}"
                    if retry < max_retries - 1:
                        logger.warning(f"[Admin QnA] [Job {job_id}] {error_msg}, retrying...")
                        time.sleep(2 ** retry)
                    else:
                        errors.append(error_msg)
                        for qna in batch_qnas:
                            failed_qnas.append({
                                "question": qna.get("questions", [""])[0] if qna.get("questions") else "Unknown",
                                "error": error_msg
                            })
                        total_processed += len(batch_qnas)
            
            # Update progress after each batch: (uploaded + failed) / total * 100
            # Progress range: 20% (start) to 80% (end of upload)
            if total_qnas > 0:
                progress_percent = (total_processed / total_qnas) * 60  # 60% range (20% to 80%)
                upload_progress = 20 + int(progress_percent)
                upload_progress = min(80, max(20, upload_progress))
                _update_job(job_id, status="uploading_qnas", progress=upload_progress)
                logger.info(f"[Admin QnA] [Job {job_id}] Batch {batch_num + 1}/{update_batches} complete: {upload_progress}% ({total_processed}/{total_qnas} processed)")

    # Process adds in batches
    if qnas_to_add:
        add_batches = (len(qnas_to_add) + batch_size - 1) // batch_size
        logger.info(f"[Admin QnA] [Job {job_id}] Processing {len(qnas_to_add)} adds in {add_batches} batches...")
        
        for batch_num in range(add_batches):
            start_idx = batch_num * batch_size
            end_idx = min(start_idx + batch_size, len(qnas_to_add))
            batch_qnas = qnas_to_add[start_idx:end_idx]
            
            # Build add payload
            payload = []
            for qna in batch_qnas:
                answer = qna.get("answer", "")
                metadata = qna.get("metadata", {})
                is_base64 = metadata.get("base64_encoded") == "true"
                if is_base64 and _is_base64_encoded(answer):
                    try:
                        decoded = base64.b64decode(answer).decode('utf-8')
                        decoded = _add_answer_prefix(decoded)
                        answer = base64.b64encode(decoded.encode('utf-8')).decode('ascii')
                    except Exception:
                        pass
                else:
                    answer = _add_answer_prefix(answer)
                
                add_metadata = qna.get("metadata", {})
                
                # Filter out system metadata keys that Azure rejects (case-insensitive)
                # - system_metadata_* (Azure rejects these)
                # - lastModified/lastmodified (internal timestamp, not for filtering) - case-insensitive
                # - base64_encoded (internal flag, not for filtering)
                # - Tracking metadata fields starting with _ (internal use only)
                filtered_add_metadata = {
                    k: v for k, v in add_metadata.items() 
                    if not k.startswith('system_metadata_') 
                    and not k.startswith('_')  # Remove tracking fields like _row_number, _question_preview, etc.
                    and k.lower() not in ['lastmodified', 'base64_encoded']
                }
                
                truncated_add_metadata = {}
                for key, value in filtered_add_metadata.items():
                    truncated_add_metadata[key] = _truncate_metadata_value(value, max_length=500)
                
                add_value = {
                    "answer": answer,
                    "questions": qna.get("questions"),
                    "source": qna.get("source", "Editorial"),
                }
                
                # Only include metadata if there are user-provided entries (not empty)
                if truncated_add_metadata:
                    add_value["metadata"] = truncated_add_metadata
                payload.append({"op": "add", "value": add_value})
            
            if not payload:
                continue
            
            # Upload batch with retries
            batch_success = False
            for retry in range(max_retries):
                try:
                    response = requests.patch(url, json=payload, headers=headers, params=params, timeout=60)
                    if response.status_code in [200, 202, 207]:
                        # CRITICAL: Wait for Azure operation to complete before next batch
                        operation_location = response.headers.get("operation-location") or response.headers.get("Operation-Location")
                        if operation_location:
                            logger.info(f"[Admin QnA] [Job {job_id}] Add batch {batch_num + 1} accepted, waiting for operation to complete...")
                            wait_result = _wait_for_operation(project_name, operation_location, max_wait=300)
                            if "error" in wait_result:
                                logger.warning(f"[Admin QnA] [Job {job_id}] Add batch {batch_num + 1} operation check failed: {wait_result.get('error')}")

                        batch_success = True
                        batch_uploaded = len(payload)
                        total_uploaded += batch_uploaded
                        total_added += batch_uploaded
                        total_processed += batch_uploaded
                        break
                    else:
                        # Parse error response properly
                        try:
                            error_json = response.json()
                            error_details = error_json.get("error", {})
                            error_code = error_details.get("code", "UnknownError")
                            error_message = error_details.get("message", "Unknown error")
                            details_list = error_details.get("details", [])
                            
                            # Extract detailed error messages
                            detail_messages = []
                            for detail in details_list:
                                if isinstance(detail, dict):
                                    detail_msg = detail.get("message", str(detail))
                                    detail_messages.append(detail_msg)
                                else:
                                    detail_messages.append(str(detail))
                            
                            if detail_messages:
                                full_error = f"{error_code}: {error_message}. Details: {'; '.join(detail_messages)}"
                            else:
                                full_error = f"{error_code}: {error_message}"
                        except:
                            # Fallback to text if JSON parsing fails
                            full_error = response.text[:500] if response.text else f"HTTP {response.status_code}"
                        
                        error_msg = f"Add batch {batch_num + 1} failed (HTTP {response.status_code}): {full_error}"
                        
                        # Check if error indicates KB is already processing (should wait, not retry immediately)
                        if "already" in full_error.lower() and ("deploying" in full_error.lower() or "importing" in full_error.lower() or "processing" in full_error.lower() or "updated" in full_error.lower() or "updating" in full_error.lower()):
                            logger.warning(f"[Admin QnA] [Job {job_id}] {error_msg} - KB is busy, waiting longer before retry...")
                            if retry < max_retries - 1:
                                time.sleep(15 + (3 ** retry))  # Longer wait for busy KB: 18, 24, 42 seconds
                                continue
                        
                        if retry < max_retries - 1:
                            logger.warning(f"[Admin QnA] [Job {job_id}] {error_msg}, retrying...")
                            time.sleep(2 ** retry)
                        else:
                            errors.append(error_msg)
                            logger.error(f"[Admin QnA] [Job {job_id}] {error_msg} - Max retries reached")
                            for qna in batch_qnas:
                                failed_qnas.append({
                                    "question": qna.get("questions", [""])[0] if qna.get("questions") else "Unknown",
                                    "error": error_msg
                                })
                            total_processed += len(batch_qnas)
                except Exception as e:
                    error_msg = f"Add batch {batch_num + 1} exception: {str(e)[:200]}"
                    if retry < max_retries - 1:
                        logger.warning(f"[Admin QnA] [Job {job_id}] {error_msg}, retrying...")
                        time.sleep(2 ** retry)
                    else:
                        errors.append(error_msg)
                        for qna in batch_qnas:
                            failed_qnas.append({
                                "question": qna.get("questions", [""])[0] if qna.get("questions") else "Unknown",
                                "error": error_msg
                            })
                        total_processed += len(batch_qnas)
            
            # Update progress after each batch
            if total_qnas > 0:
                progress_percent = (total_processed / total_qnas) * 60  # 60% range (20% to 80%)
                upload_progress = 20 + int(progress_percent)
                upload_progress = min(80, max(20, upload_progress))
                _update_job(job_id, status="uploading_qnas", progress=upload_progress)
                logger.info(f"[Admin QnA] [Job {job_id}] Add batch {batch_num + 1}/{add_batches} complete: {upload_progress}% ({total_processed}/{total_qnas} processed)")

    # Final progress update
    total_batches = (len(qnas_to_update) + batch_size - 1) // batch_size + (len(qnas_to_add) + batch_size - 1) // batch_size
    final_progress = 80 if total_processed == total_qnas else (20 + int((total_processed / total_qnas) * 60))
    
    _update_job(job_id, status="uploading_qnas", progress=final_progress)
    logger.info(f"[Admin QnA] [Job {job_id}] Upload complete: {final_progress}% ({total_uploaded} uploaded, {len(failed_qnas)} failed, {total_processed}/{total_qnas} processed)")
    
    return {
        "ok": len(failed_qnas) == 0,
        "total_uploaded": total_uploaded,
        "total_updated": total_updated,
        "total_added": total_added,
        "total_batches": total_batches,
        "errors": errors,
        "failed_qnas": failed_qnas
    }


async def _process_bulk_upload_background(
    job_id: str,
    file_content: bytes,
    filename: str,
    file_ext: str,
    project_name: str,
    language: str
):
    """
    Background task to process bulk upload asynchronously.
    Updates job status as it progresses.
    Runs blocking operations in thread pool executor to avoid blocking the event loop.
    """
    from app.services.azure_qna import deploy_project
    
    loop = asyncio.get_event_loop()
    
    try:
        # Step 1: Parse Excel file with progress updates (run in thread pool)
        logger.info(f"[Admin QnA] [Job {job_id}] Parsing Excel file...")
        parse_result = await loop.run_in_executor(
            None,
            _parse_excel_with_progress,
            file_content,
            f"bulk_upload_{language}",
            filename,
            job_id
        )
        
        if "error" in parse_result:
            error_msg = parse_result.get("error", "Unknown error")
            logger.error(f"[Admin QnA] [Job {job_id}] Excel parsing error: {error_msg}")
            _update_job(job_id, status="failed", progress=0, error=f"Failed to parse Excel file: {error_msg}")
            return
        
        qnas = parse_result.get("qnas", [])
        parse_errors = parse_result.get("errors", [])
        duplicate_questions = parse_result.get("duplicate_questions", [])
        duplicates_skipped = parse_result.get("duplicates_skipped", 0)
        valid_rows = parse_result.get("valid_rows", 0)
        total_rows = parse_result.get("total_rows", 0)
        
        if not qnas:
            _update_job(job_id, status="failed", progress=0, error="No valid QnA pairs found in Excel file. Please check the file format.")
            return
        
        logger.info(f"[Admin QnA] [Job {job_id}] Parsed {valid_rows} valid QnA pairs from {total_rows} rows")
        
        # Update status: uploading to blob
        _update_job(job_id, status="uploading_blob", progress=18)
        
        # Step 2: Upload to Azure Blob Storage (for audit trail) - run in thread pool
        try:
            logger.info(f"[Admin QnA] [Job {job_id}] Uploading file to blob storage for audit trail...")
            blob_name = f"qna-imports/{language}/{filename}"
            blob_url = await loop.run_in_executor(
                None,
                lambda: upload_file_with_sas(
                    file_data=file_content,
                    blob_name=blob_name,
                    content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if file_ext == ".xlsx" else "application/vnd.ms-excel",
                    sas_expiry_hours=24
                )
            )
            logger.info(f"[Admin QnA] [Job {job_id}] File uploaded to blob: {blob_url[:100]}...")
        except Exception as blob_err:
            logger.warning(f"[Admin QnA] [Job {job_id}] Failed to upload to blob storage (non-critical): {blob_err}")
            # Continue even if blob upload fails
        
        # Step 3: Batch upload QnAs with progress updates (run in thread pool)
        logger.info(f"[Admin QnA] [Job {job_id}] Uploading {len(qnas)} QnA pairs in batches (will replace existing questions)...")
        upload_result = await loop.run_in_executor(
            None,
            _batch_upload_with_progress,
            project_name,
            qnas,
            100,  # batch_size
            3,    # max_retries
            True, # replace_existing
            job_id
        )
        
        total_uploaded = upload_result.get("total_uploaded", 0)
        total_updated = upload_result.get("total_updated", 0)
        total_added = upload_result.get("total_added", 0)
        total_batches = upload_result.get("total_batches", 0)
        upload_errors = upload_result.get("errors", [])
        failed_qnas = upload_result.get("failed_qnas", [])
        
        logger.info(f"[Admin QnA] [Job {job_id}] Successfully processed {total_uploaded} QnA pairs: {total_updated} updated, {total_added} added, in {total_batches} batches")
        
        # Update status: deploying
        _update_job(job_id, status="deploying", progress=85)
        
        # Step 4: Deploy project - run in thread pool (blocking operation)
        logger.info(f"[Admin QnA] [Job {job_id}] Deploying project after successful upload...")
        deploy_result = await loop.run_in_executor(
            None,
            deploy_project,
            project_name,
            "production"
        )
        
        # Trigger async cache sync in background
        print(f"\n[Admin QnA] 📦 BULK UPLOAD completed - Triggering cache sync (lang={language})")
        from app.services.qna_cache_service import trigger_cache_sync
        trigger_cache_sync(language.lower())
        
        # Update status: completed
        result = {
            "status": "success" if not failed_qnas else "partial",
            "fileName": filename,
            "imported": True,
            "uploaded": total_uploaded,
            "updated": total_updated,
            "added": total_added,
            "failed": len(failed_qnas),
            "totalRows": total_rows,
            "validRows": valid_rows,
            "batches": total_batches,
            "deployed": "error" not in deploy_result,
            "errors": parse_errors,
            "uploadErrors": upload_errors,
            "failedQnas": failed_qnas,
            "warnings": parse_errors + duplicate_questions if duplicate_questions else (parse_errors if parse_errors else []),
            "duplicatesSkipped": duplicates_skipped
        }
        
        if "error" in deploy_result:
            result["deployment_warning"] = f"Upload succeeded but deployment failed: {deploy_result.get('error')}"
        
        _update_job(job_id, status="completed", progress=100, result=result)
        
        logger.info(f"[Admin QnA] [Job {job_id}] Bulk upload completed successfully")
        
    except Exception as exc:
        logger.exception(f"[Admin QnA] [Job {job_id}] Bulk upload error: {exc}")
        _update_job(job_id, status="failed", progress=0, error=f"Internal server error: {str(exc)}")


@router.post("/admin/qna/bulk-upload")
async def bulk_upload_qnas(
    file: UploadFile = File(...),
    language: str = Query("en", description="Language: en or ja"),
    _: str = Depends(super_guard),
):
    """
    Bulk upload QnA pairs from Excel file using batch PATCH /qnas.
    
    This endpoint accepts the upload and returns immediately with a job ID.
    The actual processing happens in the background. Use the status endpoint
    to poll for progress and completion.
    
    Excel file should have columns:
    - "Question(s)" or "Question" (required)
    - "Answer" (required)
    - Other columns will be added to metadata
    """
    project_name = AZURE_QNA_PROJECT_EN if language.lower() == "en" else AZURE_QNA_PROJECT_JP
    
    if not project_name:
        raise HTTPException(status_code=400, detail=f"Azure QnA project not configured for language: {language}")
    
    # Validate file
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")
    
    file_ext = os.path.splitext(file.filename)[1].lower()
    if file_ext not in [".xlsx", ".xls"]:
        raise HTTPException(status_code=400, detail="Only Excel files (.xlsx, .xls) are supported")
    
    # Check file size (max 50MB)
    file_content = await file.read()
    file_size_mb = len(file_content) / (1024 * 1024)
    if file_size_mb > 50:
        raise HTTPException(status_code=400, detail=f"File size ({file_size_mb:.2f}MB) exceeds maximum (50MB)")
    
    # Generate job ID
    job_id = str(uuid.uuid4())
    
    # Initialize job status in database
    _create_job(job_id, file.filename, language)
    
    logger.info(f"[Admin QnA] Bulk upload job created: job_id={job_id}, file={file.filename}, size={file_size_mb:.2f}MB, project={project_name}, language={language}")
    
    # Start background task
    asyncio.create_task(_process_bulk_upload_background(
        job_id=job_id,
        file_content=file_content,
        filename=file.filename,
        file_ext=file_ext,
        project_name=project_name,
        language=language
    ))
    
    # Return immediately with job ID
    return {
        "jobId": job_id,
        "status": "pending",
        "message": "Upload job accepted and processing in background"
    }


@router.get("/admin/qna/bulk-upload/{job_id}/status")
async def get_bulk_upload_status(
    job_id: str,
    _: str = Depends(super_guard),
):
    """
    Get the status of a bulk upload job.
    
    Returns:
    - status: "pending", "parsing", "uploading_blob", "uploading_qnas", "deploying", "completed", "failed"
    - progress: 0-100 percentage
    - result: Final result when completed (same format as old bulk-upload response)
    - error: Error message if failed
    """
    job = _get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    return {
        "jobId": job_id,
        "status": job["status"],
        "progress": job["progress"],
        "result": job.get("result"),
        "error": job.get("error"),
        "createdAt": job["created_at"],
        "updatedAt": job["updated_at"],
        "filename": job.get("filename"),
        "language": job.get("language")
    }


@router.post("/admin/qna/sync")
async def sync_qna_project(
    language: str = Query("en", description="Language: en or ja"),
    _: str = Depends(super_guard),
):
    """
    Deploy/sync the Azure QnA project to production.
    
    This endpoint calls deploy_project to deploy the project to Azure,
    making any changes available for querying.
    """
    project_name = AZURE_QNA_PROJECT_EN if language.lower() == "en" else AZURE_QNA_PROJECT_JP
    
    if not project_name:
        raise HTTPException(status_code=400, detail=f"Azure QnA project not configured for language: {language}")
    
    logger.info(f"[Admin QnA] Syncing/deploying project: {project_name} for language: {language}")
    
    try:
        result = deploy_project(project_name=project_name, deployment_name="production")
        
        if "error" in result:
            error_msg = result.get("error", "Unknown error")
            error_details = result.get("details", "")
            logger.error(f"[Admin QnA] Sync failed: {error_msg}, details: {error_details}")
            raise HTTPException(
                status_code=500,
                detail=f"{error_msg}. {error_details[:200]}" if error_details else error_msg
            )
        
        logger.info(f"[Admin QnA] Project synced successfully: {project_name}")
        return {
            "ok": True,
            "status": "deployed",
            "message": f"Project '{project_name}' deployed successfully",
            "deployment_name": result.get("deployment_name", "production"),
            "async": result.get("async", False)
        }
    
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"[Admin QnA] Unexpected error during sync: {exc}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(exc)}")