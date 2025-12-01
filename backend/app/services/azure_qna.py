import os, requests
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
