import os
import requests
from dotenv import load_dotenv

# .env load karo
load_dotenv()

# Env variables lo
AZURE_QNA_ENDPOINT = os.getenv("AZURE_QNA_ENDPOINT")
AZURE_QNA_KEY = os.getenv("AZURE_QNA_KEY")
AZURE_QNA_PROJECT = os.getenv("AZURE_QNA_PROJECT_EN")
AZURE_QNA_DEPLOYMENT = os.getenv("AZURE_QNA_DEPLOYMENT")

url = f"{AZURE_QNA_ENDPOINT}language/:query-knowledgebases?projectName={AZURE_QNA_PROJECT}&deploymentName={AZURE_QNA_DEPLOYMENT}&api-version=2021-10-01"

headers = {
    "Ocp-Apim-Subscription-Key": AZURE_QNA_KEY,
    "Content-Type": "application/json"
}

body = {
    "question": "What is leave policy?",
    "top": 3
}

print("🔄 Sending request to Azure QnA…")
response = requests.post(url, headers=headers, json=body)

print("✅ Status Code:", response.status_code)
print("📩 Response:", response.json())
