import os, requests, time, re, logging
from typing import Any, Dict, List, Optional


class QnAError(RuntimeError):
    pass


def query_kb(
    question: str,
    project_name: str,
    top: int = 3,
    timeout: float = 10.0,
    topic: Optional[str] = None,
    metadata: Optional[List[dict]] = None,
) -> Dict[str, Any]:
    """
    Query Azure Custom QnA; return response JSON or error payload.
    """
    try:
        endpoint = os.getenv("AZURE_QNA_ENDPOINT", "").rstrip("/")
        key = os.getenv("AZURE_QNA_KEY", "")
        deployment = os.getenv("AZURE_QNA_DEPLOYMENT", "production")

        if not endpoint or not key:
            return {"error": "Missing Azure QnA credentials"}
        if not project_name:
            return {"error": "Missing project_name"}

        url = (
            f"{endpoint}/language/:query-knowledgebases"
            f"?projectName={project_name}&deploymentName={deployment}&api-version=2021-10-01"
        )
        headers = {
            "Ocp-Apim-Subscription-Key": key,
            "Content-Type": "application/json",
            "Accept-Encoding": "gzip",
        }

        payload: Dict[str, Any] = {"question": question, "top": int(top)}
        meta_items: List[dict] = list(metadata or [])
        if topic:
            meta_items.append({"key": "topic", "value": topic})
        if meta_items:
            payload["filters"] = {
                "metadataFilter": {
                    "logicalOperation": "AND",
                    "metadata": meta_items,
                }
            }

        resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
        if resp.status_code == 200:
            return resp.json()
        if resp.status_code == 408:
            return {"error": f"Request timed out after {timeout} seconds"}
        return {"error": f"Azure QnA returned status {resp.status_code}", "details": resp.text}

    except requests.Timeout:
        return {"error": f"Request timed out after {timeout} seconds"}
    except Exception as exc:
        return {"error": f"Azure QnA query failed: {exc}"}


def _get_authoring_headers() -> Dict[str, str]:
    """Get headers for Azure QnA authoring API."""
    # Try AZURE_LANGUAGE_KEY first (used by upload script), then fallback to AZURE_QNA_KEY
    key = os.getenv("AZURE_LANGUAGE_KEY") or os.getenv("AZURE_QNA_KEY", "")
    return {
        "Ocp-Apim-Subscription-Key": key,
        "Content-Type": "application/json",
    }


def _get_authoring_url(project_name: str, path: str = "") -> str:
    """Build Azure QnA authoring API URL for update/delete operations."""
    # Use the same endpoint as query operations since listing works there
    # The project exists in this resource, so updates should use the same endpoint
    endpoint = os.getenv("AZURE_QNA_ENDPOINT", "").rstrip("/")
    if not endpoint:
        raise QnAError("Missing AZURE_QNA_ENDPOINT")
    
    # Use the same path structure as query endpoint
    # Note: Azure Language Service Custom QnA may not support direct REST API updates
    # If this fails, updates may need to be done via Azure Portal or SDK
    base_path = f"/language/query-knowledgebases/projects/{project_name}"
    return f"{endpoint}{base_path}{path}"


def _get_query_url(project_name: str, path: str = "") -> str:
    """Build Azure QnA query API URL for read operations (list)."""
    endpoint = os.getenv("AZURE_QNA_ENDPOINT", "").rstrip("/")
    if not endpoint:
        raise QnAError("Missing AZURE_QNA_ENDPOINT")
    # Use /language/query-knowledgebases/projects/ for query/read operations
    base_path = f"/language/query-knowledgebases/projects/{project_name}"
    return f"{endpoint}{base_path}{path}"


def list_qnas(project_name: str, source: Optional[str] = None, top: int = 100, skip: int = 0) -> Dict[str, Any]:
    """
    List all QnA pairs from Azure Custom QnA project.
    
    Args:
        project_name: Azure QnA project name
        source: Optional source filter
        top: Maximum number of results
        skip: Number of results to skip
        
    Returns:
        Dict with QnA pairs list (format: {"value": [...], "nextLink": ...})
    """
    import logging
    logger = logging.getLogger(__name__)
    
    try:
        # Use query endpoint for listing (read operation)
        url = _get_query_url(project_name, "/qnas")
        headers = _get_authoring_headers()
        
        params = {"api-version": "2023-04-01", "top": top, "skip": skip}
        if source:
            params["source"] = source
        
        logger.info(f"[Azure QnA] Listing QnAs: project={project_name}, url={url}, params={params}")
        
        resp = requests.get(url, headers=headers, params=params, timeout=30.0)
        logger.info(f"[Azure QnA] Response status: {resp.status_code}")
        
        if resp.status_code == 200:
            try:
                data = resp.json()
                logger.info(f"[Azure QnA] Response type: {type(data)}, keys: {list(data.keys()) if isinstance(data, dict) else 'not a dict'}")
                # Log first QnA structure to understand ID format
                if isinstance(data, dict) and "value" in data and len(data["value"]) > 0:
                    first_qna = data["value"][0]
                    logger.info(f"[Azure QnA] First QnA sample keys: {list(first_qna.keys()) if isinstance(first_qna, dict) else 'not a dict'}")
                    logger.info(f"[Azure QnA] First QnA ID: {first_qna.get('id') if isinstance(first_qna, dict) else 'N/A'}")
                # Ensure response has 'value' key for consistency
                if isinstance(data, dict) and "value" in data:
                    return data
                elif isinstance(data, list):
                    return {"value": data, "nextLink": None}
                else:
                    return {"value": [], "nextLink": None}
            except ValueError as json_err:
                logger.error(f"[Azure QnA] JSON decode error: {json_err}, response text: {resp.text[:500]}")
                return {"error": f"Invalid JSON response: {json_err}", "details": resp.text[:500]}
        
        error_text = resp.text[:1000] if resp.text else "No error details"
        logger.error(f"[Azure QnA] API error: status={resp.status_code}, response={error_text}")
        return {"error": f"Failed to list QnAs: {resp.status_code}", "details": error_text}
    except QnAError as qna_err:
        logger.error(f"[Azure QnA] QnAError: {qna_err}")
        return {"error": str(qna_err)}
    except requests.exceptions.RequestException as req_err:
        logger.error(f"[Azure QnA] Request exception: {req_err}")
        return {"error": f"Request failed: {req_err}"}
    except Exception as exc:
        logger.exception(f"[Azure QnA] Unexpected error: {exc}")
        return {"error": f"List QnAs failed: {type(exc).__name__}: {exc}"}


def update_qna(project_name: str, qna_id: str, questions: Optional[List[str]] = None, answer: Optional[str] = None, metadata: Optional[Dict] = None) -> Dict[str, Any]:
    """
    Update an existing QnA pair.
    
    Args:
        project_name: Azure QnA project name
        qna_id: QnA pair ID
        questions: List of question variations (optional)
        answer: Answer text (optional)
        metadata: Metadata dict (optional)
        
    Returns:
        Dict with operation status
    """
    import logging
    logger = logging.getLogger(__name__)
    
    try:
        # First, fetch the existing QnA to get its full structure
        # Azure might require the full object for updates
        logger.info(f"[Azure QnA] Fetching existing QnA: qna_id={qna_id}")
        list_result = list_qnas(project_name, top=10000, skip=0)
        
        if "error" in list_result:
            return {"error": f"Failed to fetch QnA for update: {list_result['error']}"}
        
        all_qnas = list_result.get("value", [])
        existing_qna = None
        
        logger.info(f"[Azure QnA] Searching for QnA id={qna_id} (type={type(qna_id).__name__}) in {len(all_qnas)} QnAs")
        
        # Find the QnA by ID (try both string and int comparison)
        # Azure returns IDs as integers, so we need to handle both formats
        qna_id_int = None
        try:
            qna_id_int = int(qna_id)
        except (ValueError, TypeError):
            pass
        
        for qna in all_qnas:
            qna_id_from_api = qna.get("id")
            # Try multiple comparison methods
            if (qna_id_from_api == qna_id or 
                qna_id_from_api == qna_id_int or
                str(qna_id_from_api) == str(qna_id) or
                str(qna_id_from_api) == str(qna_id_int)):
                existing_qna = qna
                logger.info(f"[Azure QnA] Found QnA: id={qna_id_from_api} (type={type(qna_id_from_api).__name__})")
                break
        
        if not existing_qna:
            # Log some sample IDs to help debug
            sample_ids = [str(q.get("id")) for q in all_qnas[:10]]
            logger.error(f"[Azure QnA] QnA with id {qna_id} not found in project {project_name}")
            logger.error(f"[Azure QnA] Sample IDs in project: {sample_ids}")
            logger.error(f"[Azure QnA] Total QnAs fetched: {len(all_qnas)}")
            return {"error": f"QnA with id {qna_id} not found in project {project_name}. Total QnAs in project: {len(all_qnas)}"}
        
        logger.info(f"[Azure QnA] Found existing QnA: id={existing_qna.get('id')}, keys={list(existing_qna.keys())}")
        
        # Build update payload - only include fields that can be updated
        # Azure might not accept read-only fields like activeLearningSuggestions, isDocumentText, etc.
        update_payload: Dict[str, Any] = {
            "id": existing_qna.get("id"),
        }
        
        # Update fields
        if questions is not None:
            update_payload["questions"] = questions
        else:
            update_payload["questions"] = existing_qna.get("questions", [])
            
        if answer is not None:
            update_payload["answer"] = answer
        else:
            update_payload["answer"] = existing_qna.get("answer", "")
            
        if metadata is not None:
            update_payload["metadata"] = metadata
        elif "metadata" in existing_qna:
            update_payload["metadata"] = existing_qna.get("metadata")
        
        # Include source info if present (might be required)
        if "source" in existing_qna:
            update_payload["source"] = existing_qna.get("source")
        if "sourceDisplayName" in existing_qna:
            update_payload["sourceDisplayName"] = existing_qna.get("sourceDisplayName")
        
        # Use the actual ID from the fetched QnA
        actual_id = existing_qna.get("id")
        
        # Use authoring endpoint for update operations
        url = _get_authoring_url(project_name, f"/qnas/{actual_id}")
        headers = _get_authoring_headers()
        
        logger.info(f"[Azure QnA] Updating QnA: project={project_name}, actual_id={actual_id}, url={url}")
        logger.info(f"[Azure QnA] Update payload (cleaned): {list(update_payload.keys())}")
        
        params = {"api-version": "2023-04-01"}
        
        # Use PATCH on authoring endpoint
        resp = requests.patch(url, headers=headers, json=update_payload, params=params, timeout=30.0)
        logger.info(f"[Azure QnA] PATCH {url} -> status: {resp.status_code}")
        
        logger.info(f"[Azure QnA] Update response status: {resp.status_code}")
        
        if resp.status_code in (200, 202):
            try:
                result = resp.json() if resp.content else {}
                logger.info(f"[Azure QnA] Update response: {result}")
                # Check if async operation, wait for completion
                if "operationId" in result:
                    return _wait_for_operation(project_name, result["operationId"])
                return result
            except ValueError as json_err:
                logger.error(f"[Azure QnA] JSON decode error: {json_err}, response text: {resp.text[:500]}")
                return {"error": f"Invalid JSON response: {json_err}", "details": resp.text[:500]}
        
        error_text = resp.text[:1000] if resp.text else "No error details"
        logger.error(f"[Azure QnA] Update failed: status={resp.status_code}, response={error_text}")
        return {"error": f"Failed to update QnA: {resp.status_code}", "details": error_text}
    except requests.exceptions.RequestException as req_err:
        logger.error(f"[Azure QnA] Request exception: {req_err}")
        return {"error": f"Request failed: {req_err}"}
    except Exception as exc:
        logger.exception(f"[Azure QnA] Unexpected error: {exc}")
        return {"error": f"Update QnA failed: {type(exc).__name__}: {exc}"}


def delete_qna(project_name: str, qna_id: str) -> Dict[str, Any]:
    """
    Delete a QnA pair.
    
    Args:
        project_name: Azure QnA project name
        qna_id: QnA pair ID
        
    Returns:
        Dict with operation status
    """
    import logging
    logger = logging.getLogger(__name__)
    
    try:
        # Try multiple endpoint variations (similar to update)
        endpoint = os.getenv("AZURE_QNA_ENDPOINT", "").rstrip("/")
        
        # Use authoring endpoint for delete operations
        url = _get_authoring_url(project_name, f"/qnas/{qna_id}")
        headers = _get_authoring_headers()
        params = {"api-version": "2023-04-01"}
        
        logger.info(f"[Azure QnA] Deleting QnA: project={project_name}, qna_id={qna_id}, url={url}")
        
        # Use DELETE on authoring endpoint
        resp = requests.delete(url, headers=headers, params=params, timeout=30.0)
        logger.info(f"[Azure QnA] DELETE {url} -> status: {resp.status_code}")
        
        if resp.status_code in (200, 202, 204):
            try:
                result = resp.json() if resp.content else {}
                logger.info(f"[Azure QnA] Delete response: {result}")
                if "operationId" in result:
                    return _wait_for_operation(project_name, result["operationId"])
                return {"ok": True, "status": "deleted"}
            except ValueError as json_err:
                # 204 No Content is valid for DELETE
                if resp.status_code == 204:
                    return {"ok": True, "status": "deleted"}
                logger.error(f"[Azure QnA] JSON decode error: {json_err}, response text: {resp.text[:500]}")
                return {"error": f"Invalid JSON response: {json_err}", "details": resp.text[:500]}
        
        error_text = resp.text[:1000] if resp.text else "No error details"
        logger.error(f"[Azure QnA] Delete failed: status={resp.status_code}, response={error_text}")
        return {"error": f"Failed to delete QnA: {resp.status_code}", "details": error_text}
    except requests.exceptions.RequestException as req_err:
        logger.error(f"[Azure QnA] Request exception: {req_err}")
        return {"error": f"Request failed: {req_err}"}
    except Exception as exc:
        logger.exception(f"[Azure QnA] Unexpected error: {exc}")
        return {"error": f"Delete QnA failed: {type(exc).__name__}: {exc}"}


def _wait_for_operation(project_name: str, operation_id: str, max_wait: int = 60) -> Dict[str, Any]:
    """
    Wait for async operation to complete.
    
    Args:
        project_name: Azure QnA project name
        operation_id: Operation ID from async response
        max_wait: Maximum seconds to wait
        
    Returns:
        Dict with operation result
    """
    url = _get_authoring_url(project_name, f"/jobs/{operation_id}")
    headers = _get_authoring_headers()
    
    params = {"api-version": "2023-04-01"}
    start_time = time.time()
    while time.time() - start_time < max_wait:
        resp = requests.get(url, headers=headers, params=params, timeout=10.0)
        if resp.status_code == 200:
            result = resp.json()
            status = result.get("status", "").lower()
            if status == "succeeded":
                return {"ok": True, "status": "succeeded"}
            if status in ("failed", "cancelled"):
                return {"error": f"Operation {status}", "details": result.get("errors", [])}
            # Still running, wait a bit
            time.sleep(2)
        else:
            return {"error": f"Failed to check operation status: {resp.status_code}"}
    
    return {"error": "Operation timeout"}
