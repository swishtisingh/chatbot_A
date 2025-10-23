# Azure KB Backend (Minimal, no UI/buttons)

This backend connects to **Azure Custom Q&A** and exposes only what's needed by your frontend:
- `/ask` returns **markdown answer + confidence + source** (no buttons/cards)
- `/suggest` for **type-ahead** suggestions from your TSV questions
- `/health` for monitoring
- `/suggest/reload` to refresh suggestions when TSVs change

## Quickstart
``` bash

# activate environment: ./venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill endpoint, key, project names, TSV paths
# to rum main.py: python -m uvicorn main:app --host 0.0.0.0 --port 8080 --reload
```

### ENV
- `AZURE_QNA_ENDPOINT`, `AZURE_QNA_KEY`, `AZURE_QNA_PROJECT_EN`, `AZURE_QNA_PROJECT_JP`, `AZURE_QNA_DEPLOYMENT=dev`
- `SUGGEST_TSV_EN`, `SUGGEST_TSV_JP` → 2-column TSVs with `question,answer`

## Overview

A Retrieval-Augmented Generation (RAG) chatbot using Azure OpenAI and Cognitive Search.
Answers user queries strictly from a predefined English/Japanese Q&A database, preserves formatting (tables, links, lists), and provides fallback responses. Supports generic conversation (greetings, help queries).

## Features

1. English & Japanese queries
2. Strict knowledge-base answers
3. HTML formatting preserved
4. Fallback responses
5. Exposed via FastAPI for frontend integration





