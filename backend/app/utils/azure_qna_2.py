import os
import requests

class QnAError(RuntimeError): pass

def query_kb(question: str, language: str = "en", top: int = 1, timeout: int = 30):
    # Select project based on language
    if language.lower().startswith("en"):
        project_name = os.getenv("AZURE_QNA_PROJECT_EN")
    else:
        project_name = os.getenv("AZURE_QNA_PROJECT_JP")

    deployment_name = os.getenv("AZURE_QNA_DEPLOYMENT")
    endpoint = os.getenv("AZURE_QNA_ENDPOINT")
    api_key = os.getenv("AZURE_QNA_KEY")

    if not project_name or not deployment_name or not endpoint or not api_key:
        raise ValueError("❌ Missing QnA environment variables.")

    url = f"{endpoint}/language/:query-knowledgebases?projectName={project_name}&deploymentName={deployment_name}&api-version=2021-10-01"
    headers = {"Authorization": f"EndpointKey {api_key}"}
    payload = {"question": question, "top": top}

    resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
    resp.raise_for_status()
    return resp.json()
