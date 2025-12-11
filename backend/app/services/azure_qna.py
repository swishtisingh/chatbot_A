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
    """Build Azure QnA authoring API URL for CRUD operations."""
    endpoint = os.getenv("AZURE_QNA_ENDPOINT", "").rstrip("/")
    if not endpoint:
        raise QnAError("Missing AZURE_QNA_ENDPOINT")

    # Authoring operations use: /language/query-knowledgebases/projects/{project}
    # This is the correct path for create, update, delete operations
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
        # GET {endpoint}/language/query-knowledgebases/projects/{projectName}/qnas
        url = _get_authoring_url(project_name, "/qnas")
        headers = _get_authoring_headers()

        params = {"api-version": "2021-10-01"}
        if source:
            params["source"] = source
        if top:
            params["top"] = top
        if skip:
            params["skip"] = skip

        logger.info(f"[Azure QnA] Listing QnAs: GET {url}")
        logger.info(f"[Azure QnA] Params: {params}")

        resp = requests.get(url, headers=headers, params=params, timeout=30.0)
        logger.info(f"[Azure QnA] Response status: {resp.status_code}")

        if resp.status_code == 200:
            try:
                data = resp.json()
                # API returns {"value": [...QnA pairs...], "nextLink": "..."}
                if isinstance(data, dict) and "value" in data:
                    logger.info(f"[Azure QnA] Successfully retrieved {len(data['value'])} QnA pairs")
                    return data
                elif isinstance(data, list):
                    # Handle edge case where API returns array directly
                    return {"value": data, "nextLink": None}
                else:
                    logger.warning(f"[Azure QnA] Unexpected response format: {type(data)}")
                    return {"value": [], "nextLink": None}
            except ValueError as json_err:
                logger.error(f"[Azure QnA] JSON decode error: {json_err}")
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
    Update an existing QnA pair using Azure Custom QnA REST API.

    Args:
        project_name: Azure QnA project name
        qna_id: QnA pair ID (int or str)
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
        logger.info(f"[Azure QnA] Fetching existing QnA: qna_id={qna_id}")
        list_result = list_qnas(project_name, top=10000, skip=0)

        if "error" in list_result:
            return {"error": f"Failed to fetch QnA for update: {list_result['error']}"}

        all_qnas = list_result.get("value", [])
        existing_qna = None

        # Convert qna_id to int for comparison (Azure API uses integer IDs)
        try:
            qna_id_int = int(qna_id)
        except (ValueError, TypeError):
            return {"error": f"Invalid QnA ID: {qna_id}. ID must be a number."}

        # Find the QnA by ID
        for qna in all_qnas:
            if qna.get("id") == qna_id_int:
                existing_qna = qna
                logger.info(f"[Azure QnA] Found QnA: id={qna_id_int}")
                break

        if not existing_qna:
            logger.error(f"[Azure QnA] QnA with id {qna_id_int} not found in project {project_name}")
            return {"error": f"QnA with id {qna_id_int} not found in project {project_name}"}

        # Build update payload using JSON Patch format
        # PATCH {endpoint}/language/query-knowledgebases/projects/{project}/qnas?api-version=2021-10-01
        # Request body: [{"op": "replace", "value": {...}}]

        updated_qna = {
            "id": qna_id_int,
            "answer": answer if answer is not None else existing_qna.get("answer"),
            "source": existing_qna.get("source", ""),
            "questions": questions if questions is not None else existing_qna.get("questions", []),
            "metadata": metadata if metadata is not None else existing_qna.get("metadata", {}),
        }

        # Optional fields
        if "dialog" in existing_qna:
            updated_qna["dialog"] = existing_qna["dialog"]

        payload = [
            {
                "op": "replace",
                "value": updated_qna
            }
        ]

        url = _get_authoring_url(project_name, "/qnas")
        headers = _get_authoring_headers()
        params = {"api-version": "2021-10-01"}

        logger.info(f"[Azure QnA] Updating QnA: PATCH {url}")
        logger.info(f"[Azure QnA] Payload: {payload}")

        resp = requests.patch(url, headers=headers, json=payload, params=params, timeout=30.0)
        logger.info(f"[Azure QnA] Response status: {resp.status_code}")

        if resp.status_code in (200, 202):
            # Check for operation-location header
            operation_location = resp.headers.get("operation-location") or resp.headers.get("Operation-Location")

            if operation_location:
                logger.info(f"[Azure QnA] Async operation started: {operation_location}")
                # Wait for operation to complete
                result = _wait_for_operation(project_name, operation_location)
                return result
            else:
                # Sync operation
                return {"ok": True, "status": "updated"}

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
    Delete a QnA pair using Azure Custom QnA REST API.

    Args:
        project_name: Azure QnA project name
        qna_id: QnA pair ID (int or str)

    Returns:
        Dict with operation status
    """
    import logging
    logger = logging.getLogger(__name__)

    try:
        # Convert qna_id to int (Azure API uses integer IDs)
        try:
            qna_id_int = int(qna_id)
        except (ValueError, TypeError):
            return {"error": f"Invalid QnA ID: {qna_id}. ID must be a number."}

        # Delete using JSON Patch format with "delete" operation
        # PATCH {endpoint}/language/query-knowledgebases/projects/{project}/qnas?api-version=2021-10-01
        # Request body: [{"op": "delete", "value": {"id": <id>, "source": "<source>"}}]

        # First, get the existing QnA to retrieve its source
        logger.info(f"[Azure QnA] Fetching QnA to delete: qna_id={qna_id_int}")
        list_result = list_qnas(project_name, top=10000, skip=0)

        if "error" in list_result:
            return {"error": f"Failed to fetch QnA for deletion: {list_result['error']}"}

        all_qnas = list_result.get("value", [])
        existing_qna = None

        for qna in all_qnas:
            if qna.get("id") == qna_id_int:
                existing_qna = qna
                break

        if not existing_qna:
            return {"error": f"QnA with id {qna_id_int} not found in project {project_name}"}

        payload = [
            {
                "op": "delete",
                "value": {
                    "id": qna_id_int,
                    "source": existing_qna.get("source", "")
                }
            }
        ]

        url = _get_authoring_url(project_name, "/qnas")
        headers = _get_authoring_headers()
        params = {"api-version": "2021-10-01"}

        logger.info(f"[Azure QnA] Deleting QnA: PATCH {url}")
        logger.info(f"[Azure QnA] Payload: {payload}")

        resp = requests.patch(url, headers=headers, json=payload, params=params, timeout=30.0)
        logger.info(f"[Azure QnA] Response status: {resp.status_code}")

        if resp.status_code in (200, 202, 204):
            # Check for operation-location header
            operation_location = resp.headers.get("operation-location") or resp.headers.get("Operation-Location")

            if operation_location:
                logger.info(f"[Azure QnA] Async operation started: {operation_location}")
                result = _wait_for_operation(project_name, operation_location)
                return result
            else:
                return {"ok": True, "status": "deleted"}

        error_text = resp.text[:1000] if resp.text else "No error details"
        logger.error(f"[Azure QnA] Delete failed: status={resp.status_code}, response={error_text}")
        return {"error": f"Failed to delete QnA: {resp.status_code}", "details": error_text}
    except requests.exceptions.RequestException as req_err:
        logger.error(f"[Azure QnA] Request exception: {req_err}")
        return {"error": f"Request failed: {req_err}"}
    except Exception as exc:
        logger.exception(f"[Azure QnA] Unexpected error: {exc}")
        return {"error": f"Delete QnA failed: {type(exc).__name__}: {exc}"}


def _wait_for_operation(project_name: str, operation_url: str, max_wait: int = 60) -> Dict[str, Any]:
    """
    Wait for async operation to complete.

    Args:
        project_name: Azure QnA project name
        operation_url: Full operation-location URL from async response
        max_wait: Maximum seconds to wait

    Returns:
        Dict with operation result
    """
    import logging
    logger = logging.getLogger(__name__)

    headers = _get_authoring_headers()

    start_time = time.time()
    while time.time() - start_time < max_wait:
        resp = requests.get(operation_url, headers=headers, timeout=10.0)

        if resp.status_code == 200:
            result = resp.json()
            status = result.get("status", "").lower()

            logger.info(f"[Azure QnA] Operation status: {status}")

            if status == "succeeded":
                return {"ok": True, "status": "succeeded", "result": result}
            elif status in ("failed", "cancelled"):
                return {"error": f"Operation {status}", "details": result.get("errors", [])}
            elif status in ("notstarted", "running"):
                # Still processing, wait and retry
                time.sleep(2)
            else:
                # Unknown status
                logger.warning(f"[Azure QnA] Unknown operation status: {status}")
                time.sleep(2)
        else:
            logger.error(f"[Azure QnA] Failed to check operation status: {resp.status_code}")
            return {"error": f"Failed to check operation status: {resp.status_code}"}

    return {"error": "Operation timeout", "details": f"Operation did not complete within {max_wait} seconds"}
