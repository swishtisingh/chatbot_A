# azure_qna.py
import os, requests
from typing import Dict, Any

class QnAError(RuntimeError): pass

def query_kb(question: str, project_name: str, top: int = 3, timeout: float = 30.0) -> Dict[str, Any]:
    # ✅ read env dynamically every call
    endpoint   = (os.getenv("AZURE_QNA_ENDPOINT","").rstrip("/"))
    key        = os.getenv("AZURE_QNA_KEY","")
    deployment = os.getenv("AZURE_QNA_DEPLOYMENT","dev")

    if not endpoint or not key:
        raise QnAError("AZURE_QNA_ENDPOINT or AZURE_QNA_KEY not set")
    if not project_name:
        raise QnAError("project_name not provided")

    url = f"{endpoint}/language/:query-knowledgebases?projectName={project_name}&deploymentName={deployment}&api-version=2021-10-01"
    headers = {"Ocp-Apim-Subscription-Key": key, "Content-Type": "application/json"}
    payload = {"question": question, "top": int(top)}

    resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
    if resp.status_code >= 300:
        raise QnAError(f"Azure QnA call failed {resp.status_code}: {resp.text}")
    return resp.json()
