# azure_qna.py
import os, requests
from typing import Dict, Any

class QnAError(RuntimeError): pass

def query_kb(question: str, project_name: str, top: int = 3, timeout: float = 15.0) -> Dict[str, Any]:
    try:
        endpoint   = (os.getenv("AZURE_QNA_ENDPOINT","").rstrip("/"))
        key        = os.getenv("AZURE_QNA_KEY","")
        deployment = os.getenv("AZURE_QNA_DEPLOYMENT","dev")

        if not endpoint or not key:
            return {"error": "Missing Azure QnA credentials"}
        if not project_name:
            return {"error": "Missing project_name"}

        url = f"{endpoint}/language/:query-knowledgebases?projectName={project_name}&deploymentName={deployment}&api-version=2021-10-01"
        headers = {"Ocp-Apim-Subscription-Key": key, "Content-Type": "application/json"}
        payload = {"question": question, "top": int(top)}
        resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
        if resp.status_code == 200:
            return resp.json()
        else:
            return {"error": f"Azure QnA returned status {resp.status_code}", "details": resp.text}
    except requests.Timeout:
        return {"error": f"Request timed out after {timeout} seconds"}
    except Exception as e:
        return {"error": f"Azure QnA query failed: {str(e)}"}

