# Azure QnA Connectivity Tester

This repo contains two scripts (`check_cqa.py` and `check_cqa.ps1`) to quickly test
whether your Azure Custom Question Answering deployment is reachable.

## Setup
Export the following environment variables (or edit the script):
- AZURE_QNA_ENDPOINT = your Language resource endpoint (e.g. https://xxx.cognitiveservices.azure.com)
- AZURE_QNA_KEY = key from the Language resource (Keys and Endpoint page)
- AZURE_QNA_PROJECT_EN = project name in Language Studio
- AZURE_QNA_DEPLOYMENT = deployment name (e.g. production)

## Run (Python)
```bash
python check_cqa.py
```

## Run (PowerShell)
```powershell
.\check_cqa.ps1
```

## Expected
- If everything is correct: 200 + an answer JSON
- If wrong key/project/deployment: 401/403/404
- If throttled/unavailable: 429/503
