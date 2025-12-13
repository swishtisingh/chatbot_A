import os, requests, time, re, logging, base64
from typing import Any, Dict, List, Optional
from functools import lru_cache

# In-memory cache for QnAs
_qna_cache = {}
_cache_timestamp = {}
CACHE_TTL = 300  # 5 minutes


class QnAError(RuntimeError):
    pass


def _get_cached_qna(project_name: str, qna_id: int) -> Optional[Dict]:
    """Get QnA from cache (0ms if cached)"""
    key = f"{project_name}:{qna_id}"
    if key in _qna_cache:
        if time.time() - _cache_timestamp.get(key, 0) < CACHE_TTL:
            return _qna_cache[key]
        else:
            del _qna_cache[key]
            _cache_timestamp.pop(key, None)
    return None


def _cache_qna(project_name: str, qna: Dict):
    """Cache a single QnA"""
    qna_id = qna.get('id')
    if qna_id:
        key = f"{project_name}:{qna_id}"
        _qna_cache[key] = qna
        _cache_timestamp[key] = time.time()


def _cache_all_qnas(project_name: str, qnas: List[Dict]):
    """Cache all QnAs from list"""
    for qna in qnas:
        _cache_qna(project_name, qna)


def _invalidate_cache(project_name: str, qna_id: Optional[int] = None):
    """Invalidate cache after modifications"""
    if qna_id:
        key = f"{project_name}:{qna_id}"
        _qna_cache.pop(key, None)
        _cache_timestamp.pop(key, None)
    else:
        keys_to_delete = [k for k in _qna_cache.keys() if k.startswith(f"{project_name}:")]
        for k in keys_to_delete:
            del _qna_cache[k]
            _cache_timestamp.pop(k, None)


def _encode_answer_to_base64(answer: str) -> tuple[str, bool]:
    """
    Encode answer to base64 if it contains HTML, tables, or special formatting.
    Uses chunking strategy to handle very large content without truncation.

    Args:
        answer: The answer text to encode

    Returns:
        Tuple of (encoded_answer, was_encoded)
        - If answer contains HTML/tables: returns (base64_string, True)
        - If answer is plain text: returns (original_answer, False)
    """
    # Check if answer contains HTML, tables, or complex formatting
    html_indicators = ['<table', '<tr>', '<td>', '<th>', '<a href', '<div', '<span', '<p>', '<br', '&lt;', '&gt;', '&amp;']

    needs_encoding = any(indicator in answer.lower() for indicator in html_indicators)

    if needs_encoding:
        # Encode to base64 without truncation
        answer_bytes = answer.encode('utf-8')
        base64_encoded = base64.b64encode(answer_bytes).decode('ascii')
        return base64_encoded, True
    else:
        return answer, False


def _decode_answer_from_base64(answer: str, metadata: Dict) -> str:
    """
    Decode answer from base64 if it was encoded.

    Args:
        answer: The answer text (may be base64 encoded)
        metadata: Metadata dict containing 'encoded' flag

    Returns:
        Decoded answer string
    """
    # Check if answer was base64 encoded (indicated by metadata flag)
    if metadata.get('base64_encoded') == 'true':
        try:
            answer_bytes = base64.b64decode(answer.encode('ascii'))
            return answer_bytes.decode('utf-8')
        except Exception as e:
            logging.warning(f"Failed to decode base64 answer: {e}")
            return answer
    return answer


def _chunk_base64_answer(base64_str: str, chunk_size: int = 20000) -> List[str]:
    """
    Split large base64 encoded answer into chunks if needed.
    Azure has a 25,000 char limit per answer field.

    Args:
        base64_str: Base64 encoded string
        chunk_size: Maximum size per chunk (default 20,000 to leave room for metadata)

    Returns:
        List of chunks
    """
    if len(base64_str) <= chunk_size:
        return [base64_str]

    # Split into chunks
    chunks = []
    for i in range(0, len(base64_str), chunk_size):
        chunks.append(base64_str[i:i + chunk_size])

    return chunks


def _reconstruct_chunked_answer(qnas: List[Dict], base_question: str) -> str:
    """
    Reconstruct chunked base64 answer from multiple QnA entries.

    Args:
        qnas: List of all QnA pairs
        base_question: The base question to find related chunks

    Returns:
        Reconstructed and decoded answer
    """
    # Find all chunks for this question (identified by metadata chunk_id)
    chunks = []

    for qna in qnas:
        metadata = qna.get('metadata', {})
        if metadata.get('chunk_base') == base_question:
            chunk_index = int(metadata.get('chunk_index', 0))
            chunks.append((chunk_index, qna.get('answer', '')))

    if not chunks:
        return ""

    # Sort by chunk index and concatenate
    chunks.sort(key=lambda x: x[0])
    base64_str = ''.join(chunk[1] for chunk in chunks)

    # Decode from base64
    try:
        answer_bytes = base64.b64decode(base64_str.encode('ascii'))
        return answer_bytes.decode('utf-8')
    except Exception as e:
        logging.warning(f"Failed to reconstruct chunked answer: {e}")
        return base64_str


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
            result = resp.json()

            # Decode base64 answers if they were encoded
            if "answers" in result:
                for answer_obj in result["answers"]:
                    answer_text = answer_obj.get("answer", "")
                    answer_metadata = answer_obj.get("metadata", {})

                    # Decode if base64 encoded
                    decoded_answer = _decode_answer_from_base64(answer_text, answer_metadata)
                    answer_obj["answer"] = decoded_answer

            return result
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

        resp = requests.get(url, headers=headers, params=params, timeout=10.0)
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

    start_time = time.time()
    logger.info(f"[Azure QnA] UPDATE API started: qna_id={qna_id}, project={project_name}")

    try:
        # Convert qna_id to int for comparison (Azure API uses integer IDs)
        try:
            qna_id_int = int(qna_id)
        except (ValueError, TypeError):
            elapsed_time = time.time() - start_time
            logger.info(f"[Azure QnA] UPDATE API failed in {elapsed_time:.3f}s: Invalid QnA ID")
            return {"error": f"Invalid QnA ID: {qna_id}. ID must be a number."}

        # Try cache first (0ms)
        existing_qna = _get_cached_qna(project_name, qna_id_int)

        if existing_qna:
            logger.info(f"[Azure QnA] Cache HIT for QnA {qna_id_int}")
        else:
            # Cache miss - fetch from Azure
            logger.info(f"[Azure QnA] Cache MISS - Fetching all QnAs from Azure")
            list_result = list_qnas(project_name, top=10000, skip=0)

            if "error" in list_result:
                elapsed_time = time.time() - start_time
                logger.info(f"[Azure QnA] UPDATE API failed in {elapsed_time:.3f}s: Failed to fetch QnA")
                return {"error": f"Failed to fetch QnA for update: {list_result['error']}"}

            all_qnas = list_result.get("value", [])

            # Cache all QnAs for future requests
            _cache_all_qnas(project_name, all_qnas)

            # Find the QnA by ID
            for qna in all_qnas:
                if qna.get("id") == qna_id_int:
                    existing_qna = qna
                    logger.info(f"[Azure QnA] Found QnA: id={qna_id_int}")
                    break

        if not existing_qna:
            elapsed_time = time.time() - start_time
            logger.error(f"[Azure QnA] QnA with id {qna_id_int} not found in project {project_name}")
            logger.info(f"[Azure QnA] UPDATE API failed in {elapsed_time:.3f}s: QnA not found")
            return {"error": f"QnA with id {qna_id_int} not found in project {project_name}"}

        # Build update payload using JSON Patch format
        # PATCH {endpoint}/language/query-knowledgebases/projects/{project}/qnas?api-version=2021-10-01
        # Request body: [{"op": "replace", "value": {...}}]

        # Get the answer to use (new or existing)
        final_answer = answer if answer is not None else existing_qna.get("answer")
        final_metadata = metadata.copy() if metadata is not None else existing_qna.get("metadata", {}).copy()
        
        # Add lastModified timestamp to track when QnA was edited
        # This helps sort edited items to the top of the list
        # Use Unix timestamp (number as string) to avoid invalid characters (:, |) in Azure QnA metadata
        final_metadata['lastModified'] = str(int(time.time() * 1000))  # milliseconds since epoch

        # Encode answer to base64 if it contains HTML/tables
        if answer is not None:
            encoded_answer, was_encoded = _encode_answer_to_base64(final_answer)
            if was_encoded:
                final_metadata['base64_encoded'] = 'true'
                final_answer = encoded_answer
                logger.info(f"[Azure QnA] Answer contains HTML/tables, encoded to base64")

        updated_qna = {
            "id": qna_id_int,
            "answer": final_answer,
            "source": existing_qna.get("source", ""),
            "questions": questions if questions is not None else existing_qna.get("questions", []),
            "metadata": final_metadata,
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

        resp = requests.patch(url, headers=headers, json=payload, params=params, timeout=10.0)
        logger.info(f"[Azure QnA] Response status: {resp.status_code}")

        if resp.status_code in (200, 202):
            # Invalidate entire project cache to ensure list_qnas returns fresh data
            _invalidate_cache(project_name)

            elapsed_time = time.time() - start_time
            # Check for operation-location header
            operation_location = resp.headers.get("operation-location") or resp.headers.get("Operation-Location")

            if operation_location:
                logger.info(f"[Azure QnA] Async update operation started")
                logger.info(f"[Azure QnA] UPDATE API completed in {elapsed_time:.3f}s: qna_id={qna_id_int}, project={project_name}")
                # Don't wait - return immediately
                return {
                    "ok": True,
                    "status": "updated",
                    "async": True,
                    "operation_location": operation_location
                }
            else:
                # Sync operation
                logger.info(f"[Azure QnA] UPDATE API completed in {elapsed_time:.3f}s: qna_id={qna_id_int}, project={project_name}")
                return {"ok": True, "status": "updated"}

        elapsed_time = time.time() - start_time
        error_text = resp.text[:1000] if resp.text else "No error details"
        logger.error(f"[Azure QnA] Update failed: status={resp.status_code}, response={error_text}")
        logger.info(f"[Azure QnA] UPDATE API failed in {elapsed_time:.3f}s: qna_id={qna_id_int}, project={project_name}")
        return {"error": f"Failed to update QnA: {resp.status_code}", "details": error_text}
    except requests.exceptions.RequestException as req_err:
        elapsed_time = time.time() - start_time
        logger.error(f"[Azure QnA] Request exception: {req_err}")
        logger.info(f"[Azure QnA] UPDATE API failed in {elapsed_time:.3f}s: qna_id={qna_id}, project={project_name}")
        return {"error": f"Request failed: {req_err}"}
    except Exception as exc:
        elapsed_time = time.time() - start_time
        logger.exception(f"[Azure QnA] Unexpected error: {exc}")
        logger.info(f"[Azure QnA] UPDATE API failed in {elapsed_time:.3f}s: qna_id={qna_id}, project={project_name}")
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

    start_time = time.time()
    logger.info(f"[Azure QnA] DELETE API started: qna_id={qna_id}, project={project_name}")

    try:
        # Convert qna_id to int (Azure API uses integer IDs)
        try:
            qna_id_int = int(qna_id)
        except (ValueError, TypeError):
            elapsed_time = time.time() - start_time
            logger.info(f"[Azure QnA] DELETE API failed in {elapsed_time:.3f}s: Invalid QnA ID")
            return {"error": f"Invalid QnA ID: {qna_id}. ID must be a number."}

        # Try cache first (0ms)
        existing_qna = _get_cached_qna(project_name, qna_id_int)

        if existing_qna:
            logger.info(f"[Azure QnA] Cache HIT for QnA {qna_id_int}")
        else:
            # Cache miss - fetch from Azure
            logger.info(f"[Azure QnA] Cache MISS - Fetching QnA to delete: qna_id={qna_id_int}")
            list_result = list_qnas(project_name, top=10000, skip=0)

            if "error" in list_result:
                elapsed_time = time.time() - start_time
                logger.info(f"[Azure QnA] DELETE API failed in {elapsed_time:.3f}s: Failed to fetch QnA")
                return {"error": f"Failed to fetch QnA for deletion: {list_result['error']}"}

            all_qnas = list_result.get("value", [])

            # Cache all QnAs for future requests
            _cache_all_qnas(project_name, all_qnas)

            for qna in all_qnas:
                if qna.get("id") == qna_id_int:
                    existing_qna = qna
                    break

        if not existing_qna:
            elapsed_time = time.time() - start_time
            logger.info(f"[Azure QnA] DELETE API failed in {elapsed_time:.3f}s: QnA not found")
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

        resp = requests.patch(url, headers=headers, json=payload, params=params, timeout=10.0)
        logger.info(f"[Azure QnA] Response status: {resp.status_code}")

        if resp.status_code in (200, 202, 204):
            # Invalidate entire project cache to ensure list_qnas returns fresh data
            _invalidate_cache(project_name)

            elapsed_time = time.time() - start_time
            # Check for operation-location header
            operation_location = resp.headers.get("operation-location") or resp.headers.get("Operation-Location")

            if operation_location:
                logger.info(f"[Azure QnA] Async delete operation started")
                logger.info(f"[Azure QnA] DELETE API completed in {elapsed_time:.3f}s: qna_id={qna_id_int}, project={project_name}")
                # Don't wait - return immediately
                return {
                    "ok": True,
                    "status": "deleted",
                    "async": True,
                    "operation_location": operation_location
                }
            else:
                logger.info(f"[Azure QnA] DELETE API completed in {elapsed_time:.3f}s: qna_id={qna_id_int}, project={project_name}")
                return {"ok": True, "status": "deleted"}

        elapsed_time = time.time() - start_time
        error_text = resp.text[:1000] if resp.text else "No error details"
        logger.error(f"[Azure QnA] Delete failed: status={resp.status_code}, response={error_text}")
        logger.info(f"[Azure QnA] DELETE API failed in {elapsed_time:.3f}s: qna_id={qna_id_int}, project={project_name}")
        return {"error": f"Failed to delete QnA: {resp.status_code}", "details": error_text}
    except requests.exceptions.RequestException as req_err:
        elapsed_time = time.time() - start_time
        logger.error(f"[Azure QnA] Request exception: {req_err}")
        logger.info(f"[Azure QnA] DELETE API failed in {elapsed_time:.3f}s: qna_id={qna_id}, project={project_name}")
        return {"error": f"Request failed: {req_err}"}
    except Exception as exc:
        elapsed_time = time.time() - start_time
        logger.exception(f"[Azure QnA] Unexpected error: {exc}")
        logger.info(f"[Azure QnA] DELETE API failed in {elapsed_time:.3f}s: qna_id={qna_id}, project={project_name}")
        return {"error": f"Delete QnA failed: {type(exc).__name__}: {exc}"}


def add_qna(
    project_name: str,
    questions: List[str],
    answer: str,
    source: str = "Editorial",
    metadata: Optional[Dict] = None
) -> Dict[str, Any]:
    """
    Add a new QnA pair to Azure Custom QnA project.
    Automatically encodes HTML/table content to base64 and chunks if needed.

    Args:
        project_name: Azure QnA project name
        questions: List of question variations (at least 1 required)
        answer: Answer text (no length limit - will be base64 encoded and chunked)
        source: Source name for the QnA (default: "Editorial")
        metadata: Optional metadata dict

    Returns:
        Dict with operation status

    Example:
        >>> result = add_qna(
        ...     project_name="HRtest",
        ...     questions=["What is the leave policy?"],
        ...     answer="<table><tr><td>Policy</td></tr></table>",
        ...     source="HR_Policy"
        ... )
    """
    import logging
    logger = logging.getLogger(__name__)

    start_time = time.time()
    logger.info(f"[Azure QnA] ADD API started: project={project_name}, questions_count={len(questions) if questions else 0}")

    try:
        # Validate inputs
        if not questions or not isinstance(questions, list) or len(questions) == 0:
            elapsed_time = time.time() - start_time
            logger.info(f"[Azure QnA] ADD API failed in {elapsed_time:.3f}s: Missing questions")
            return {"error": "At least one question is required"}

        if not answer or not isinstance(answer, str):
            elapsed_time = time.time() - start_time
            logger.info(f"[Azure QnA] ADD API failed in {elapsed_time:.3f}s: Missing or invalid answer")
            return {"error": "Answer is required and must be a string"}

        # Truncate questions to 1,000 chars
        truncated_questions = []
        for q in questions:
            if len(q) > 1000:
                logger.warning(f"[Azure QnA] Question too long ({len(q)} chars), truncating to 1,000")
                truncated_questions.append(q[:1000])
            else:
                truncated_questions.append(q)

        # Encode answer to base64 if it contains HTML/tables
        encoded_answer, was_encoded = _encode_answer_to_base64(answer)

        if metadata is None:
            metadata = {}

        # Add lastModified timestamp to track when QnA was created/edited
        # This helps sort newly added and edited items to the top of the list
        # Use Unix timestamp (number as string) to avoid invalid characters (:, |) in Azure QnA metadata
        metadata['lastModified'] = str(int(time.time() * 1000))  # milliseconds since epoch

        # Mark if answer was base64 encoded
        if was_encoded:
            metadata['base64_encoded'] = 'true'
            logger.info(f"[Azure QnA] Answer contains HTML/tables, encoded to base64 ({len(encoded_answer)} chars)")

        # Check if we need to chunk the answer
        chunks = _chunk_base64_answer(encoded_answer, chunk_size=20000)

        if len(chunks) == 1:
            # Single QnA - no chunking needed
            qna_payload = {
                "questions": truncated_questions,
                "answer": encoded_answer,
                "source": source,
                "metadata": metadata
            }

            payload = [{"op": "add", "value": qna_payload}]

            url = _get_authoring_url(project_name, "/qnas")
            headers = _get_authoring_headers()
            params = {"api-version": "2021-10-01"}

            logger.info(f"[Azure QnA] Adding QnA: {len(truncated_questions)} questions, answer: {len(encoded_answer)} chars")

            resp = requests.patch(url, headers=headers, json=payload, params=params, timeout=10.0)
            logger.info(f"[Azure QnA] Response status: {resp.status_code}")

            if resp.status_code in (200, 202):
                elapsed_time = time.time() - start_time
                operation_location = resp.headers.get("operation-location") or resp.headers.get("Operation-Location")

                if operation_location:
                    # Wait briefly for async operation (8 seconds max) to reduce race conditions
                    # If it takes longer, operation will complete in background
                    logger.info(f"[Azure QnA] QnA add operation started (async), waiting up to 8s...")
                    wait_result = _wait_for_operation(project_name, operation_location, max_wait=8)
                    
                    if "error" in wait_result:
                        # If timeout, still return success - operation will complete in background
                        # This prevents race conditions for most cases while keeping API responsive
                        elapsed_time = time.time() - start_time
                        if "timeout" in wait_result.get("error", "").lower():
                            logger.warning(f"[Azure QnA] Add operation still processing (timeout after 8s), will complete in background")
                        else:
                            logger.warning(f"[Azure QnA] Add operation check failed, but operation may still succeed: {wait_result.get('error')}")
                        
                        logger.info(f"[Azure QnA] ADD API completed in {elapsed_time:.3f}s: project={project_name}, async=True")
                        return {
                            "ok": True,
                            "status": "added",
                            "async": True,
                            "operation_location": operation_location,
                            "warning": "Operation is processing in background"
                        }
                    
                    elapsed_time = time.time() - start_time
                    logger.info(f"[Azure QnA] QnA add operation completed successfully")
                    logger.info(f"[Azure QnA] ADD API completed in {elapsed_time:.3f}s: project={project_name}, async=True")
                    return {
                        "ok": True,
                        "status": "added",
                        "async": True,
                        "operation_location": operation_location
                    }
                else:
                    logger.info(f"[Azure QnA] QnA added successfully (sync)")
                    logger.info(f"[Azure QnA] ADD API completed in {elapsed_time:.3f}s: project={project_name}, async=False")
                    return {"ok": True, "status": "added"}

            elapsed_time = time.time() - start_time
            error_text = resp.text[:1000] if resp.text else "No error details"
            logger.error(f"[Azure QnA] Add failed: {resp.status_code}, response={error_text}")
            logger.info(f"[Azure QnA] ADD API failed in {elapsed_time:.3f}s: project={project_name}, status={resp.status_code}")
            return {"error": f"Failed to add QnA: {resp.status_code}", "details": error_text}

        else:
            # Multiple chunks needed
            logger.info(f"[Azure QnA] Answer too large ({len(encoded_answer)} chars), splitting into {len(chunks)} chunks")

            base_question = truncated_questions[0]
            url = _get_authoring_url(project_name, "/qnas")
            headers = _get_authoring_headers()
            params = {"api-version": "2021-10-01"}

            # Add each chunk as a separate QnA
            for chunk_index, chunk in enumerate(chunks):
                chunk_metadata = metadata.copy()
                chunk_metadata['chunk_index'] = str(chunk_index)
                chunk_metadata['chunk_total'] = str(len(chunks))
                chunk_metadata['chunk_base'] = base_question

                # For chunks after the first, append chunk number to question
                if chunk_index == 0:
                    chunk_questions = truncated_questions
                else:
                    chunk_questions = [f"{base_question} [part {chunk_index + 1}]"]

                qna_payload = {
                    "questions": chunk_questions,
                    "answer": chunk,
                    "source": source,
                    "metadata": chunk_metadata
                }

                payload = [{"op": "add", "value": qna_payload}]

                logger.info(f"[Azure QnA] Adding chunk {chunk_index + 1}/{len(chunks)}")

                resp = requests.patch(url, headers=headers, json=payload, params=params, timeout=10.0)

                if resp.status_code not in (200, 202):
                    elapsed_time = time.time() - start_time
                    error_text = resp.text[:1000] if resp.text else "No error details"
                    logger.error(f"[Azure QnA] Chunk {chunk_index + 1} failed: {resp.status_code}")
                    logger.info(f"[Azure QnA] ADD API failed in {elapsed_time:.3f}s: project={project_name}, chunk={chunk_index + 1}")
                    return {"error": f"Failed to add chunk {chunk_index + 1}: {resp.status_code}", "details": error_text}

                operation_location = resp.headers.get("operation-location") or resp.headers.get("Operation-Location")

                # Don't wait - continue to next chunk immediately
                if operation_location:
                    logger.info(f"[Azure QnA] Chunk {chunk_index + 1} operation started (async)")

            elapsed_time = time.time() - start_time
            logger.info(f"[Azure QnA] All {len(chunks)} chunks submitted successfully")
            logger.info(f"[Azure QnA] ADD API completed in {elapsed_time:.3f}s: project={project_name}, chunks={len(chunks)}, async=True")
            return {"ok": True, "status": "added", "chunks": len(chunks), "async": True}

    except requests.exceptions.RequestException as req_err:
        elapsed_time = time.time() - start_time
        logger.error(f"[Azure QnA] Request exception: {req_err}")
        logger.info(f"[Azure QnA] ADD API failed in {elapsed_time:.3f}s: project={project_name}, exception=RequestException")
        return {"error": f"Request failed: {req_err}"}
    except Exception as exc:
        elapsed_time = time.time() - start_time
        logger.exception(f"[Azure QnA] Unexpected error: {exc}")
        logger.info(f"[Azure QnA] ADD API failed in {elapsed_time:.3f}s: project={project_name}, exception={type(exc).__name__}")
        return {"error": f"Add QnA failed: {type(exc).__name__}: {exc}"}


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
    # Use shorter polling interval initially, then increase
    poll_interval = 1  # Start with 1 second
    last_status = None
    
    while time.time() - start_time < max_wait:
        resp = requests.get(operation_url, headers=headers, timeout=10.0)

        if resp.status_code == 200:
            result = resp.json()
            status = result.get("status", "").lower()

            # Only log status changes to reduce log noise
            if status != last_status:
                logger.info(f"[Azure QnA] Operation status: {status}")
                last_status = status

            if status == "succeeded":
                return {"ok": True, "status": "succeeded", "result": result}
            elif status in ("failed", "cancelled"):
                return {"error": f"Operation {status}", "details": result.get("errors", [])}
            elif status in ("notstarted", "running"):
                # Still processing, wait and retry with adaptive interval
                time.sleep(poll_interval)
                # Increase interval slightly over time (max 3 seconds)
                poll_interval = min(poll_interval + 0.5, 3)
            else:
                # Unknown status
                logger.warning(f"[Azure QnA] Unknown operation status: {status}")
                time.sleep(poll_interval)
        else:
            logger.error(f"[Azure QnA] Failed to check operation status: {resp.status_code}")
            return {"error": f"Failed to check operation status: {resp.status_code}"}

    return {"error": "Operation timeout", "details": f"Operation did not complete within {max_wait} seconds"}


def create_project(
    project_name: str,
    language: str = "en",
    description: Optional[str] = None,
    multilingualResource: bool = False,
    settings: Optional[Dict] = None
) -> Dict[str, Any]:
    """
    Create a new Azure Custom Question Answering project.

    Args:
        project_name: Unique project name
        language: Language code (e.g., "en", "es", "fr")
        description: Optional project description
        multilingualResource: Enable multilingual support
        settings: Optional project settings dict with:
            - defaultAnswer: Default answer when no match found

    Returns:
        Dict with creation status

    Example:
        >>> result = create_project(
        ...     project_name="HRTest",
        ...     language="en",
        ...     description="HR Knowledge Base",
        ...     settings={"defaultAnswer": "I don't have an answer for that."}
        ... )
    """
    import logging
    logger = logging.getLogger(__name__)

    try:
        endpoint = os.getenv("AZURE_QNA_ENDPOINT", "").rstrip("/")
        key = os.getenv("AZURE_LANGUAGE_KEY") or os.getenv("AZURE_QNA_KEY", "")

        if not endpoint or not key:
            return {"error": "Missing AZURE_QNA_ENDPOINT or AZURE_LANGUAGE_KEY/AZURE_QNA_KEY"}

        # PUT {endpoint}/language/query-knowledgebases/projects/{projectName}?api-version=2021-10-01
        url = f"{endpoint}/language/query-knowledgebases/projects/{project_name}"
        headers = {
            "Ocp-Apim-Subscription-Key": key,
            "Content-Type": "application/json",
        }
        params = {"api-version": "2021-10-01"}

        # Build project configuration
        project_config: Dict[str, Any] = {
            "language": language,
            "multilingualResource": multilingualResource,
        }

        if description:
            project_config["description"] = description

        if settings:
            project_config["settings"] = settings
        else:
            project_config["settings"] = {
                "defaultAnswer": "No answer found for your question."
            }

        logger.info(f"[Azure QnA] Creating project: {project_name}")
        logger.info(f"[Azure QnA] Config: {project_config}")

        resp = requests.put(url, headers=headers, json=project_config, params=params, timeout=10.0)
        logger.info(f"[Azure QnA] Response status: {resp.status_code}")

        if resp.status_code in (200, 201):
            logger.info(f"[Azure QnA] Project created successfully: {project_name}")
            return {"ok": True, "status": "created", "project_name": project_name}

        error_text = resp.text[:1000] if resp.text else "No error details"
        logger.error(f"[Azure QnA] Create project failed: {resp.status_code}, response={error_text}")
        return {"error": f"Failed to create project: {resp.status_code}", "details": error_text}

    except requests.exceptions.RequestException as req_err:
        logger.error(f"[Azure QnA] Request exception: {req_err}")
        return {"error": f"Request failed: {req_err}"}
    except Exception as exc:
        logger.exception(f"[Azure QnA] Unexpected error: {exc}")
        return {"error": f"Create project failed: {type(exc).__name__}: {exc}"}


def deploy_project(
    project_name: str,
    deployment_name: str = "production"
) -> Dict[str, Any]:
    """
    Deploy a Custom Question Answering project to production or a named deployment.

    This moves the project from the test index to the specified deployment index
    in Azure Search, making it available for querying via the runtime API.

    Args:
        project_name: Azure QnA project name
        deployment_name: Deployment slot name (default: "production")

    Returns:
        Dict with deployment status

    Example:
        >>> result = deploy_project(
        ...     project_name="HRTest",
        ...     deployment_name="production"
        ... )
    """
    import logging
    logger = logging.getLogger(__name__)

    try:
        endpoint = os.getenv("AZURE_QNA_ENDPOINT", "").rstrip("/")
        key = os.getenv("AZURE_LANGUAGE_KEY") or os.getenv("AZURE_QNA_KEY", "")

        if not endpoint or not key:
            return {"error": "Missing AZURE_QNA_ENDPOINT or AZURE_LANGUAGE_KEY/AZURE_QNA_KEY"}

        # PUT {endpoint}/language/query-knowledgebases/projects/{projectName}/deployments/{deploymentName}?api-version=2021-10-01
        url = f"{endpoint}/language/query-knowledgebases/projects/{project_name}/deployments/{deployment_name}"
        headers = {
            "Ocp-Apim-Subscription-Key": key,
            "Content-Type": "application/json",
        }
        params = {"api-version": "2021-10-01"}

        logger.info(f"[Azure QnA] Deploying project '{project_name}' to '{deployment_name}'")

        resp = requests.put(url, headers=headers, params=params, timeout=10.0)
        logger.info(f"[Azure QnA] Response status: {resp.status_code}")

        if resp.status_code in (200, 201, 202):
            # Check for operation-location header for async deployment
            operation_location = resp.headers.get("operation-location") or resp.headers.get("Operation-Location")

            if operation_location:
                # Don't wait for deployment - it can happen in background
                # Deployment is not critical for the add operation to succeed
                logger.info(f"[Azure QnA] Async deployment started (will complete in background)")
                return {
                    "ok": True,
                    "status": "deployed",
                    "async": True,
                    "deployment_name": deployment_name,
                    "operation_location": operation_location
                }
            else:
                # Sync deployment completed
                logger.info(f"[Azure QnA] Project deployed successfully to '{deployment_name}' (sync)")
                return {"ok": True, "status": "deployed", "deployment_name": deployment_name}

        error_text = resp.text[:1000] if resp.text else "No error details"
        logger.error(f"[Azure QnA] Deploy failed: {resp.status_code}, response={error_text}")
        return {"error": f"Failed to deploy project: {resp.status_code}", "details": error_text}

    except requests.exceptions.RequestException as req_err:
        logger.error(f"[Azure QnA] Request exception: {req_err}")
        return {"error": f"Request failed: {req_err}"}
    except Exception as exc:
        logger.exception(f"[Azure QnA] Unexpected error: {exc}")
        return {"error": f"Deploy project failed: {type(exc).__name__}: {exc}"}


def get_project_details(project_name: str) -> Dict[str, Any]:
    """
    Get details of an Azure Custom Question Answering project.

    Args:
        project_name: Azure QnA project name

    Returns:
        Dict with project details or error

    Example:
        >>> result = get_project_details("HRTest")
        >>> print(result)
    """
    import logging
    logger = logging.getLogger(__name__)

    try:
        endpoint = os.getenv("AZURE_QNA_ENDPOINT", "").rstrip("/")
        key = os.getenv("AZURE_LANGUAGE_KEY") or os.getenv("AZURE_QNA_KEY", "")

        if not endpoint or not key:
            return {"error": "Missing AZURE_QNA_ENDPOINT or AZURE_LANGUAGE_KEY/AZURE_QNA_KEY"}

        # GET {endpoint}/language/query-knowledgebases/projects/{projectName}?api-version=2021-10-01
        url = f"{endpoint}/language/query-knowledgebases/projects/{project_name}"
        headers = {
            "Ocp-Apim-Subscription-Key": key,
            "Content-Type": "application/json",
        }
        params = {"api-version": "2021-10-01"}

        logger.info(f"[Azure QnA] Getting project details: {project_name}")

        resp = requests.get(url, headers=headers, params=params, timeout=10.0)
        logger.info(f"[Azure QnA] Response status: {resp.status_code}")

        if resp.status_code == 200:
            project_info = resp.json()
            logger.info(f"[Azure QnA] Project details retrieved successfully")
            return {"ok": True, "project": project_info}

        if resp.status_code == 404:
            return {"error": f"Project '{project_name}' not found"}

        error_text = resp.text[:1000] if resp.text else "No error details"
        logger.error(f"[Azure QnA] Get project failed: {resp.status_code}, response={error_text}")
        return {"error": f"Failed to get project details: {resp.status_code}", "details": error_text}

    except requests.exceptions.RequestException as req_err:
        logger.error(f"[Azure QnA] Request exception: {req_err}")
        return {"error": f"Request failed: {req_err}"}
    except Exception as exc:
        logger.exception(f"[Azure QnA] Unexpected error: {exc}")
        return {"error": f"Get project details failed: {type(exc).__name__}: {exc}"}


def deploy_qna_workflow(
    project_name: str,
    create_if_not_exists: bool = True,
    language: str = "en",
    description: Optional[str] = None,
    qna_pairs: Optional[List[Dict]] = None,
    deployment_name: str = "production"
) -> Dict[str, Any]:
    """
    Complete workflow to deploy an Azure Custom Question Answering project.

    This function:
    1. Checks if project exists (creates if needed)
    2. Adds QnA pairs if provided
    3. Deploys to specified deployment slot

    Args:
        project_name: Azure QnA project name
        create_if_not_exists: Create project if it doesn't exist
        language: Language code (e.g., "en", "es", "fr")
        description: Optional project description
        qna_pairs: Optional list of QnA pairs to add, each with:
            - questions: List[str] - Question variations
            - answer: str - Answer text
            - source: str (optional) - Source name
            - metadata: Dict (optional) - Metadata
        deployment_name: Deployment slot name (default: "production")

    Returns:
        Dict with deployment status and details

    Example:
        >>> result = deploy_qna_workflow(
        ...     project_name="HRTest",
        ...     description="HR Knowledge Base",
        ...     qna_pairs=[
        ...         {
        ...             "questions": ["What is the leave policy?"],
        ...             "answer": "Employees get 20 days of annual leave.",
        ...             "source": "HR_Policy"
        ...         }
        ...     ],
        ...     deployment_name="production"
        ... )
    """
    import logging
    logger = logging.getLogger(__name__)

    workflow_steps = []

    try:
        # Step 1: Check if project exists
        logger.info(f"[Deploy Workflow] Step 1: Checking if project '{project_name}' exists")
        project_details = get_project_details(project_name)

        if "error" in project_details:
            if "not found" in project_details.get("error", "").lower():
                if create_if_not_exists:
                    # Create project
                    logger.info(f"[Deploy Workflow] Project not found, creating new project")
                    create_result = create_project(
                        project_name=project_name,
                        language=language,
                        description=description
                    )

                    if "error" in create_result:
                        return {"error": "Failed to create project", "details": create_result}

                    workflow_steps.append({"step": "create_project", "status": "success"})
                else:
                    return {"error": f"Project '{project_name}' does not exist and create_if_not_exists=False"}
            else:
                return {"error": "Failed to check project", "details": project_details}
        else:
            workflow_steps.append({"step": "check_project", "status": "exists"})
            logger.info(f"[Deploy Workflow] Project '{project_name}' already exists")

        # Step 2: Add QnA pairs if provided
        if qna_pairs:
            logger.info(f"[Deploy Workflow] Step 2: Adding {len(qna_pairs)} QnA pairs")
            added_count = 0
            failed_count = 0

            for idx, qna in enumerate(qna_pairs):
                questions = qna.get("questions", [])
                answer = qna.get("answer", "")
                source = qna.get("source", "Editorial")
                metadata = qna.get("metadata")

                if not questions or not answer:
                    logger.warning(f"[Deploy Workflow] Skipping QnA {idx + 1}: missing questions or answer")
                    failed_count += 1
                    continue

                add_result = add_qna(
                    project_name=project_name,
                    questions=questions,
                    answer=answer,
                    source=source,
                    metadata=metadata
                )

                if "error" in add_result:
                    logger.error(f"[Deploy Workflow] Failed to add QnA {idx + 1}: {add_result['error']}")
                    failed_count += 1
                else:
                    added_count += 1

            workflow_steps.append({
                "step": "add_qnas",
                "status": "completed",
                "added": added_count,
                "failed": failed_count
            })
            logger.info(f"[Deploy Workflow] Added {added_count} QnA pairs, {failed_count} failed")

        # Step 3: Deploy to production
        logger.info(f"[Deploy Workflow] Step 3: Deploying to '{deployment_name}'")
        deploy_result = deploy_project(
            project_name=project_name,
            deployment_name=deployment_name
        )

        if "error" in deploy_result:
            workflow_steps.append({"step": "deploy", "status": "failed"})
            return {
                "error": "Deployment failed",
                "details": deploy_result,
                "workflow_steps": workflow_steps
            }

        workflow_steps.append({"step": "deploy", "status": "success"})

        logger.info(f"[Deploy Workflow] Workflow completed successfully")

        return {
            "ok": True,
            "status": "deployed",
            "project_name": project_name,
            "deployment_name": deployment_name,
            "workflow_steps": workflow_steps
        }

    except Exception as exc:
        logger.exception(f"[Deploy Workflow] Unexpected error: {exc}")
        return {
            "error": f"Workflow failed: {type(exc).__name__}: {exc}",
            "workflow_steps": workflow_steps
        }


def update_and_deploy(
    project_name: str,
    add_qnas: Optional[List[Dict]] = None,
    update_qnas: Optional[List[Dict]] = None,
    deployment_name: str = "production",
    auto_deploy: bool = True
) -> Dict[str, Any]:
    """
    Simple function to add/update QnA pairs and automatically deploy.
    Project must already exist - does not create new projects.

    Args:
        project_name: Azure QnA project name (must exist)
        add_qnas: List of new QnA pairs to add, each with:
            - questions: List[str] - Question variations
            - answer: str - Answer text
            - source: str (optional) - Source name
            - metadata: Dict (optional) - Metadata
        update_qnas: List of QnA pairs to update, each with:
            - id: str/int - QnA ID to update
            - questions: List[str] (optional) - New questions
            - answer: str (optional) - New answer
            - metadata: Dict (optional) - New metadata
        deployment_name: Deployment slot name (default: "production")
        auto_deploy: Automatically deploy after changes (default: True)

    Returns:
        Dict with operation status

    Example:
        >>> result = update_and_deploy(
        ...     project_name="HRtest",
        ...     add_qnas=[
        ...         {
        ...             "questions": ["What is the sick leave policy?"],
        ...             "answer": "10 days per year.",
        ...             "source": "HR_Policy"
        ...         }
        ...     ],
        ...     update_qnas=[
        ...         {
        ...             "id": 1003,
        ...             "answer": "Updated answer text"
        ...         }
        ...     ]
        ... )
    """
    import logging
    logger = logging.getLogger(__name__)

    results = {
        "project_name": project_name,
        "added": 0,
        "updated": 0,
        "failed": 0,
        "deployed": False,
        "errors": []
    }

    try:
        # Step 1: Add new QnA pairs
        if add_qnas:
            logger.info(f"[Update & Deploy] Adding {len(add_qnas)} new QnA pairs")
            for idx, qna in enumerate(add_qnas):
                questions = qna.get("questions", [])
                answer = qna.get("answer", "")
                source = qna.get("source", "Editorial")
                metadata = qna.get("metadata")

                if not questions or not answer:
                    logger.warning(f"[Update & Deploy] Skipping add {idx + 1}: missing questions or answer")
                    results["failed"] += 1
                    results["errors"].append(f"Add {idx + 1}: Missing questions or answer")
                    continue

                add_result = add_qna(
                    project_name=project_name,
                    questions=questions,
                    answer=answer,
                    source=source,
                    metadata=metadata
                )

                if "error" in add_result:
                    logger.error(f"[Update & Deploy] Failed to add QnA {idx + 1}: {add_result['error']}")
                    results["failed"] += 1
                    results["errors"].append(f"Add {idx + 1}: {add_result['error']}")
                else:
                    results["added"] += 1
                    logger.info(f"[Update & Deploy] Added QnA {idx + 1}")

        # Step 2: Update existing QnA pairs
        if update_qnas:
            logger.info(f"[Update & Deploy] Updating {len(update_qnas)} QnA pairs")
            for idx, qna in enumerate(update_qnas):
                qna_id = qna.get("id")
                questions = qna.get("questions")
                answer = qna.get("answer")
                metadata = qna.get("metadata")

                if not qna_id:
                    logger.warning(f"[Update & Deploy] Skipping update {idx + 1}: missing ID")
                    results["failed"] += 1
                    results["errors"].append(f"Update {idx + 1}: Missing QnA ID")
                    continue

                update_result = update_qna(
                    project_name=project_name,
                    qna_id=str(qna_id),
                    questions=questions,
                    answer=answer,
                    metadata=metadata
                )

                if "error" in update_result:
                    logger.error(f"[Update & Deploy] Failed to update QnA {qna_id}: {update_result['error']}")
                    results["failed"] += 1
                    results["errors"].append(f"Update {qna_id}: {update_result['error']}")
                else:
                    results["updated"] += 1
                    logger.info(f"[Update & Deploy] Updated QnA {qna_id}")

        # Step 3: Deploy if auto_deploy is enabled and changes were made
        if auto_deploy and (results["added"] > 0 or results["updated"] > 0):
            logger.info(f"[Update & Deploy] Deploying to '{deployment_name}'")
            deploy_result = deploy_project(
                project_name=project_name,
                deployment_name=deployment_name
            )

            if "error" in deploy_result:
                logger.error(f"[Update & Deploy] Deployment failed: {deploy_result['error']}")
                results["errors"].append(f"Deployment failed: {deploy_result['error']}")
                results["deployed"] = False
            else:
                results["deployed"] = True
                logger.info(f"[Update & Deploy] Deployed successfully to '{deployment_name}'")
        elif not auto_deploy:
            logger.info("[Update & Deploy] Auto-deploy disabled, skipping deployment")
        else:
            logger.info("[Update & Deploy] No changes made, skipping deployment")

        # Determine overall status
        if results["failed"] > 0 and (results["added"] == 0 and results["updated"] == 0):
            return {"error": "All operations failed", "details": results}
        else:
            return {"ok": True, "status": "completed", "details": results}

    except Exception as exc:
        logger.exception(f"[Update & Deploy] Unexpected error: {exc}")
        results["errors"].append(f"Exception: {type(exc).__name__}: {exc}")
        return {"error": "Operation failed", "details": results}
