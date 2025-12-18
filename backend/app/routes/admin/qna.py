from __future__ import annotations

import base64
import logging
import re
import os
import asyncio
import uuid
from datetime import datetime
from typing import Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, Response, UploadFile, File
from pydantic import BaseModel

from app.services.admin_service import admin_guard, super_guard
from app.services.azure_qna import list_qnas, update_qna, delete_qna, add_qna, deploy_project
from app.services.rag.rag_pipeline import clean_qna_answer
from app.core.settings import AZURE_QNA_PROJECT_EN, AZURE_QNA_PROJECT_JP
from app.services.blob_client import upload_file_with_sas

logger = logging.getLogger(__name__)

router = APIRouter(tags=["admin"])

# In-memory job storage for bulk upload jobs
# Format: {job_id: {status, progress, result, error, created_at, updated_at}}
_upload_jobs: Dict[str, Dict[str, Any]] = {}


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
    
    # Check if metadata indicates base64 encoding
    is_base64_encoded = False
    if metadata and isinstance(metadata, dict):
        base64_flag = metadata.get("base64_encoded", "")
        if base64_flag == "true" or base64_flag is True:
            is_base64_encoded = True
    
    # Also check if answer looks like base64 (no HTML tags, base64-like string)
    # Base64 strings are typically alphanumeric with +, /, = padding
    looks_like_base64 = (
        not ("<" in answer and ">" in answer) and  # No HTML tags
        len(answer) > 20 and  # Reasonable length
        all(c.isalnum() or c in "+/=" for c in answer.replace(" ", "").replace("\n", ""))  # Base64 chars
    )
    
    if is_base64_encoded or looks_like_base64:
        try:
            # Try to decode base64
            # Handle both "HTML64:" prefix and plain base64
            b64_content = answer
            if answer.startswith("HTML64:"):
                b64_content = answer[len("HTML64:"):].strip()
            
            # Decode base64
            html_bytes = base64.b64decode(b64_content)
            html_str = html_bytes.decode("utf-8", errors="ignore")
            logger.debug(f"[Admin QnA] Decoded base64 answer (length: {len(html_str)})")
            return html_str
        except Exception as e:
            logger.warning(f"[Admin QnA] Failed to decode base64 answer: {e}")
            # If decoding fails, return original
            return answer
    
    return answer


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
    from app.services.azure_qna import parse_excel_to_qnas, batch_upload_qnas, deploy_project
    
    loop = asyncio.get_event_loop()
    
    try:
        # Update status: parsing
        _upload_jobs[job_id].update({
            "status": "parsing",
            "progress": 5,
            "updated_at": datetime.utcnow().isoformat()
        })
        
        # Step 1: Parse Excel file (run in thread pool - blocking operation)
        logger.info(f"[Admin QnA] [Job {job_id}] Parsing Excel file...")
        parse_result = await loop.run_in_executor(
            None,
            parse_excel_to_qnas,
            file_content,
            f"bulk_upload_{language}",
            filename
        )
        
        if "error" in parse_result:
            error_msg = parse_result.get("error", "Unknown error")
            logger.error(f"[Admin QnA] [Job {job_id}] Excel parsing error: {error_msg}")
            _upload_jobs[job_id].update({
                "status": "failed",
                "progress": 0,
                "error": f"Failed to parse Excel file: {error_msg}",
                "updated_at": datetime.utcnow().isoformat()
            })
            return
        
        qnas = parse_result.get("qnas", [])
        parse_errors = parse_result.get("errors", [])
        duplicate_questions = parse_result.get("duplicate_questions", [])
        duplicates_skipped = parse_result.get("duplicates_skipped", 0)
        valid_rows = parse_result.get("valid_rows", 0)
        total_rows = parse_result.get("total_rows", 0)
        
        if not qnas:
            _upload_jobs[job_id].update({
                "status": "failed",
                "progress": 0,
                "error": "No valid QnA pairs found in Excel file. Please check the file format.",
                "updated_at": datetime.utcnow().isoformat()
            })
            return
        
        logger.info(f"[Admin QnA] [Job {job_id}] Parsed {valid_rows} valid QnA pairs from {total_rows} rows")
        
        # Update status: uploading to blob
        _upload_jobs[job_id].update({
            "status": "uploading_blob",
            "progress": 10,
            "updated_at": datetime.utcnow().isoformat()
        })
        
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
        
        # Update status: uploading QnAs
        _upload_jobs[job_id].update({
            "status": "uploading_qnas",
            "progress": 20,
            "updated_at": datetime.utcnow().isoformat()
        })
        
        # Step 3: Batch upload QnAs using PATCH /qnas (with replace_existing=True to update duplicates)
        # Run in thread pool - this is a blocking operation that can take a long time
        logger.info(f"[Admin QnA] [Job {job_id}] Uploading {len(qnas)} QnA pairs in batches (will replace existing questions)...")
        upload_result = await loop.run_in_executor(
            None,
            batch_upload_qnas,
            project_name,
            qnas,
            100,  # batch_size
            3,    # max_retries
            True  # replace_existing
        )
        
        total_uploaded = upload_result.get("total_uploaded", 0)
        total_updated = upload_result.get("total_updated", 0)
        total_added = upload_result.get("total_added", 0)
        total_batches = upload_result.get("total_batches", 0)
        upload_errors = upload_result.get("errors", [])
        failed_qnas = upload_result.get("failed_qnas", [])
        
        # Update progress based on batches
        progress = min(80, 20 + int((total_batches / max(len(qnas) / 100, 1)) * 60))
        _upload_jobs[job_id].update({
            "status": "deploying",
            "progress": progress,
            "updated_at": datetime.utcnow().isoformat()
        })
        
        logger.info(f"[Admin QnA] [Job {job_id}] Successfully processed {total_uploaded} QnA pairs: {total_updated} updated, {total_added} added, in {total_batches} batches")
        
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
        
        _upload_jobs[job_id].update({
            "status": "completed",
            "progress": 100,
            "result": result,
            "updated_at": datetime.utcnow().isoformat()
        })
        
        logger.info(f"[Admin QnA] [Job {job_id}] Bulk upload completed successfully")
        
    except Exception as exc:
        logger.exception(f"[Admin QnA] [Job {job_id}] Bulk upload error: {exc}")
        _upload_jobs[job_id].update({
            "status": "failed",
            "progress": 0,
            "error": f"Internal server error: {str(exc)}",
            "updated_at": datetime.utcnow().isoformat()
        })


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
    
    # Initialize job status
    _upload_jobs[job_id] = {
        "status": "pending",
        "progress": 0,
        "result": None,
        "error": None,
        "created_at": datetime.utcnow().isoformat(),
        "updated_at": datetime.utcnow().isoformat(),
        "filename": file.filename,
        "language": language
    }
    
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
    if job_id not in _upload_jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    
    job = _upload_jobs[job_id]
    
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

