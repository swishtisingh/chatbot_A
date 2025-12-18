from __future__ import annotations

import base64
import logging
import re
import os
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response, UploadFile, File
from pydantic import BaseModel

from app.services.admin_service import admin_guard, super_guard
from app.services.azure_qna import list_qnas, update_qna, delete_qna, add_qna, deploy_project
from app.services.rag.rag_pipeline import clean_qna_answer
from app.core.settings import AZURE_QNA_PROJECT_EN, AZURE_QNA_PROJECT_JP
from app.services.blob_client import upload_file_with_sas

logger = logging.getLogger(__name__)

router = APIRouter(tags=["admin"])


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


@router.post("/admin/qna/bulk-upload")
async def bulk_upload_qnas(
    file: UploadFile = File(...),
    language: str = Query("en", description="Language: en or ja"),
    _: str = Depends(super_guard),
):
    """
    Bulk upload QnA pairs from Excel file using batch PATCH /qnas.
    
    Process:
    1. Validate Excel file
    2. Parse Excel to QnA format
    3. Upload QnAs in batches using PATCH /qnas
    4. Deploy project
    
    Excel file should have columns:
    - "Question(s)" or "Question" (required)
    - "Answer" (required)
    - Other columns will be added to metadata
    """
    import logging
    logger = logging.getLogger(__name__)
    
    from app.services.azure_qna import parse_excel_to_qnas, batch_upload_qnas, deploy_project
    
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
    
    logger.info(f"[Admin QnA] Bulk upload started: file={file.filename}, size={file_size_mb:.2f}MB, project={project_name}, language={language}")
    
    try:
        # Step 1: Parse Excel file
        logger.info(f"[Admin QnA] Parsing Excel file...")
        parse_result = parse_excel_to_qnas(
            excel_data=file_content,
            source_name=f"bulk_upload_{language}",
            filename=file.filename
        )
        
        if "error" in parse_result:
            error_msg = parse_result.get("error", "Unknown error")
            logger.error(f"[Admin QnA] Excel parsing error: {error_msg}")
            raise HTTPException(status_code=400, detail=f"Failed to parse Excel file: {error_msg}")
        
        qnas = parse_result.get("qnas", [])
        parse_errors = parse_result.get("errors", [])
        duplicate_questions = parse_result.get("duplicate_questions", [])
        duplicates_skipped = parse_result.get("duplicates_skipped", 0)
        valid_rows = parse_result.get("valid_rows", 0)
        total_rows = parse_result.get("total_rows", 0)
        
        if not qnas:
            raise HTTPException(status_code=400, detail="No valid QnA pairs found in Excel file. Please check the file format.")
        
        logger.info(f"[Admin QnA] Parsed {valid_rows} valid QnA pairs from {total_rows} rows")
        if parse_errors:
            logger.warning(f"[Admin QnA] Found {len(parse_errors)} warnings during parsing")
        if duplicates_skipped > 0:
            logger.warning(f"[Admin QnA] Skipped {duplicates_skipped} duplicate questions within Excel file")
        
        # Step 2: Upload to Azure Blob Storage (for audit trail)
        try:
            logger.info(f"[Admin QnA] Uploading file to blob storage for audit trail...")
            blob_name = f"qna-imports/{language}/{file.filename}"
            blob_url = upload_file_with_sas(
                file_data=file_content,
                blob_name=blob_name,
                content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if file_ext == ".xlsx" else "application/vnd.ms-excel",
                sas_expiry_hours=24
            )
            logger.info(f"[Admin QnA] File uploaded to blob: {blob_url[:100]}...")
        except Exception as blob_err:
            logger.warning(f"[Admin QnA] Failed to upload to blob storage (non-critical): {blob_err}")
            # Continue even if blob upload fails
        
        # Step 3: Batch upload QnAs using PATCH /qnas (with replace_existing=True to update duplicates)
        logger.info(f"[Admin QnA] Uploading {len(qnas)} QnA pairs in batches (will replace existing questions)...")
        upload_result = batch_upload_qnas(
            project_name=project_name,
            qnas=qnas,
            batch_size=100,
            max_retries=3,
            replace_existing=True  # Replace existing QnAs instead of skipping
        )
        
        total_uploaded = upload_result.get("total_uploaded", 0)
        total_updated = upload_result.get("total_updated", 0)
        total_added = upload_result.get("total_added", 0)
        total_batches = upload_result.get("total_batches", 0)
        upload_errors = upload_result.get("errors", [])
        failed_qnas = upload_result.get("failed_qnas", [])  # Get failed QnAs with questions
        
        if not upload_result.get("ok"):
            error_msg = f"Batch upload partially failed: {total_uploaded}/{len(qnas)} uploaded. Errors: {', '.join(upload_errors[:3])}"
            logger.error(f"[Admin QnA] {error_msg}")
            # Don't raise exception - return partial success with failed records
            # This allows frontend to show which records failed
        
        logger.info(f"[Admin QnA] Successfully processed {total_uploaded} QnA pairs: {total_updated} updated, {total_added} added, in {total_batches} batches")
        if failed_qnas:
            logger.warning(f"[Admin QnA] {len(failed_qnas)} QnA pairs failed to upload")
        
        # Step 4: Deploy project
        logger.info(f"[Admin QnA] Deploying project after successful upload...")
        deploy_result = deploy_project(project_name=project_name, deployment_name="production")
        
        if "error" in deploy_result:
            logger.warning(f"[Admin QnA] Deployment failed after upload: {deploy_result.get('error')}")
            # Still return success for upload, but include deployment warning
            return {
                "status": "success" if not failed_qnas else "partial",
                "fileName": file.filename,
                "imported": True,  # Frontend expects this boolean field
                "uploaded": total_uploaded,  # Also include count for reference
                "updated": total_updated,  # Number of QnAs updated (replaced)
                "added": total_added,  # Number of new QnAs added
                "failed": len(failed_qnas),  # Number of failed records
                "totalRows": total_rows,
                "validRows": valid_rows,
                "batches": total_batches,
                "deployed": False,
                "deployment_warning": f"Upload succeeded but deployment failed: {deploy_result.get('error')}",
                "errors": parse_errors,
                "uploadErrors": upload_errors,  # Upload-specific errors
                "failedQnas": failed_qnas,  # Failed QnAs with their questions
                "warnings": parse_errors + duplicate_questions if duplicate_questions else parse_errors,
                "duplicatesSkipped": duplicates_skipped
            }
        
        # Trigger async cache sync in background
        print(f"\n[Admin QnA] 📦 BULK UPLOAD completed - Triggering cache sync (lang={language})")
        from app.services.qna_cache_service import trigger_cache_sync
        trigger_cache_sync(language.lower())

        # Success - return summary
        logger.info(f"[Admin QnA] Bulk upload completed successfully")
        return {
            "status": "success" if not failed_qnas else "partial",
            "fileName": file.filename,
            "imported": True,  # Frontend expects this boolean field
            "uploaded": total_uploaded,  # Also include count for reference
            "updated": total_updated,  # Number of QnAs updated (replaced)
            "added": total_added,  # Number of new QnAs added
            "failed": len(failed_qnas),  # Number of failed records
            "totalRows": total_rows,
            "validRows": valid_rows,
            "batches": total_batches,
            "deployed": True,
            "errors": parse_errors,
            "uploadErrors": upload_errors,  # Upload-specific errors
            "failedQnas": failed_qnas,  # Failed QnAs with their questions
            "warnings": parse_errors + duplicate_questions if duplicate_questions else (parse_errors if parse_errors else []),
            "duplicatesSkipped": duplicates_skipped
        }

    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(f"[Admin QnA] Bulk upload error: {exc}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(exc)}")

