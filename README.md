# Azure KB Backend (Minimal, no UI/buttons)

This backend connects to **Azure Custom Q&A** and exposes only what's needed by your frontend:
- `/ask` returns **markdown answer + confidence + source** (no buttons/cards)
- `/suggest` for **type-ahead** suggestions from your TSV questions
- `/health` for monitoring
- `/suggest/reload` to refresh suggestions when TSVs change

## Quickstart
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill endpoint, key, project names, TSV paths
uvicorn main:app --reload --port ${PORT:-8000}
```

### ENV
- `AZURE_QNA_ENDPOINT`, `AZURE_QNA_KEY`, `AZURE_QNA_PROJECT_EN`, `AZURE_QNA_PROJECT_JP`, `AZURE_QNA_DEPLOYMENT=dev`
- `SUGGEST_TSV_EN`, `SUGGEST_TSV_JP` → 2-column TSVs with `question,answer`
