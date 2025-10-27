import os
import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.WARNING)
logging.getLogger("azure").setLevel(logging.WARNING)
logging.getLogger("mysql.connector").setLevel(logging.WARNING)
logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
logging.getLogger("sqlalchemy.pool").setLevel(logging.WARNING)


ENV_PATH = Path(__file__).resolve().parent / ".env"
if ENV_PATH.exists():
    load_dotenv(ENV_PATH)
else:
    load_dotenv()

RAG_DEBUG = os.getenv("RAG_DEBUG", "0") == "1"


def _truncate(obj, maxlen=1200):
    try:
        s = str(obj)
    except Exception:
        return "<unprintable>"
    return s if len(s) <= maxlen else s[:maxlen] + f"... <truncated {len(s)-maxlen} chars>"


from suggest import index as suggest_index

from langchain_openai import AzureOpenAIEmbeddings
from langchain_community.vectorstores import AzureSearch
try:
    # Load environment variables
    AZURE_OPENAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
    AZURE_OPENAI_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")
    AZURE_OPENAI_API_VERSION = os.getenv("AZURE_OPENAI_API_VERSION")
    AZURE_EMBEDDING_DEPLOYMENT = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT")
    AZURE_EMBEDDING_MODEL = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT")

    AZURE_SEARCH_ENDPOINT = os.getenv("AZURE_AI_SEARCH_ENDPOINT")
    AZURE_SEARCH_KEY = os.getenv("AZURE_AI_SEARCH_KEY")
    AZURE_INDEX_NAME = os.getenv("AZURE_SEARCH_INDEX_NAME")


    embeddings = vector_store = None
    if all([
        AZURE_OPENAI_ENDPOINT,
        AZURE_OPENAI_API_KEY,
        AZURE_OPENAI_API_VERSION,
        AZURE_EMBEDDING_DEPLOYMENT,
        AZURE_SEARCH_ENDPOINT,
        AZURE_SEARCH_KEY,
        AZURE_INDEX_NAME,
    ]):
        try:
            embeddings = AzureOpenAIEmbeddings(
                azure_endpoint=AZURE_OPENAI_ENDPOINT,
                api_key=AZURE_OPENAI_API_KEY,
                api_version=AZURE_OPENAI_API_VERSION,
                deployment=AZURE_EMBEDDING_DEPLOYMENT,
                chunk_size=1,
            )

            vector_store = AzureSearch(
                index_name=AZURE_INDEX_NAME,
                embedding_function=embeddings,
                azure_search_endpoint=AZURE_SEARCH_ENDPOINT,
                azure_search_key=AZURE_SEARCH_KEY,
            )
            logger.info("Azure Search vector store initialized successfully.")
        except Exception:
            logger.warning(
                "Failed to initialize Azure Search vector store; continuing without it.",
                exc_info=True,
            )
            embeddings = None
            vector_store = None
    else:
        logger.warning(
            "Azure Search/OpenAI credentials missing. Skipping vector store initialization."
        )

except Exception:
    logger.warning(
        "Unexpected error during Azure Search setup; continuing without vector store.",
        exc_info=True,
    )
    embeddings = None
    vector_store = None

# Routers
from app.routes.sessions import router as sessions_router
from app.routes.system import router as system_router
from app.routes.auth import router as auth_router
from app.routes.chat import router as chat_router
from app.routes.admin import router as admin_router

from app.core.settings import (
    APP_VERSION,
    ALLOWED_ORIGINS,
    AZURE_QNA_DEPLOYMENT,
    AZURE_QNA_ENDPOINT,
    AZURE_QNA_KEY,
    AZURE_QNA_PROJECT_EN,
    AZURE_QNA_PROJECT_JP,
    BASE_DIR,
    CONFIDENCE_THRESHOLD,
    DEFAULT_LANG,
    SUGGEST_TSV_EN,
    SUGGEST_TSV_JP,
    TOP_K,
)

app = FastAPI(title="HR Chatbot Backend (with Sessions)", version=APP_VERSION)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if ALLOWED_ORIGINS == "*" else [o.strip() for o in ALLOWED_ORIGINS.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(system_router)
app.include_router(sessions_router)
app.include_router(auth_router)
app.include_router(chat_router)
app.include_router(admin_router)

# Preload suggestions on startup (EN + JA)
@app.on_event("startup")
def _load_suggest():
    try:
        if SUGGEST_TSV_EN:
            suggest_index.load_tsv(SUGGEST_TSV_EN, "en")
        if SUGGEST_TSV_JP:
            suggest_index.load_tsv(SUGGEST_TSV_JP, "ja")
    except Exception as e:
        print("[startup] suggest load error:", e)

import uvicorn

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
