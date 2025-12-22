from dotenv import load_dotenv
import os, logging, time, uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

# Import Azure OpenAI/Search modules conditionally to handle missing dependencies
try:
    from langchain_openai import AzureOpenAIEmbeddings
    from langchain_community.vectorstores import AzureSearch
    AZURE_LIBS_AVAILABLE = True
except ImportError:
    AZURE_LIBS_AVAILABLE = False
    # Logger will be initialized later, just set flag for now

from app.services.suggest import index as suggest_index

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
    SUGGEST_SOURCE,
    BASE_DIR,
    CONFIDENCE_THRESHOLD,
    DEFAULT_LANG,
    SUGGEST_TSV_EN,
    SUGGEST_TSV_JP,
    TOP_K,
)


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


ENV_PATH = BASE_DIR / ".env"
if ENV_PATH.exists():
    load_dotenv(ENV_PATH)
else:
    load_dotenv()

RAG_DEBUG = os.getenv("RAG_DEBUG", "0") == "1"
USE_QNA_SUGGEST = SUGGEST_SOURCE == "qna"


def _truncate(obj, maxlen=1200):
    try:
        s = str(obj)
    except Exception:
        return "<unprintable>"
    return s if len(s) <= maxlen else s[:maxlen] + f"... <truncated {len(s)-maxlen} chars>"


# Initialize Azure OpenAI and Azure Search (optional - only if credentials are provided)
embeddings = None
vector_store = None

try:
    AZURE_OPENAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
    AZURE_OPENAI_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")
    AZURE_OPENAI_API_VERSION = os.getenv("AZURE_OPENAI_API_VERSION")

    AZURE_EMBEDDING_DEPLOYMENT = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT")
    AZURE_EMBEDDING_MODEL = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT")

    AZURE_SEARCH_ENDPOINT = os.getenv("AZURE_AI_SEARCH_ENDPOINT")
    AZURE_SEARCH_KEY = os.getenv("AZURE_AI_SEARCH_KEY")
    AZURE_INDEX_NAME = os.getenv("AZURE_SEARCH_INDEX_NAME")

    # Only initialize if libraries are available AND all required credentials are present
    if AZURE_LIBS_AVAILABLE and all(
        [
            AZURE_OPENAI_ENDPOINT,
            AZURE_OPENAI_API_KEY,
            AZURE_OPENAI_API_VERSION,
            AZURE_EMBEDDING_DEPLOYMENT,
            AZURE_SEARCH_ENDPOINT,
            AZURE_SEARCH_KEY,
            AZURE_INDEX_NAME,
        ]
    ):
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
        except Exception as e:
            logger.warning(
                f"Failed to initialize Azure Search vector store; continuing without it. Error: {str(e)[:200]}",
                exc_info=True,
            )
            embeddings = None
            vector_store = None
    elif not AZURE_LIBS_AVAILABLE:
        logger.info("Azure OpenAI/Search libraries not available. Skipping vector store initialization.")
    else:
        logger.info(
            "Azure Search/OpenAI credentials missing or incomplete. Skipping vector store initialization."
        )
except Exception as e:
    logger.warning(
        f"Unexpected error during Azure Search setup; continuing without vector store. Error: {str(e)[:200]}",
        exc_info=True,
    )
    embeddings = None
    vector_store = None


_LOG_BODY_LIMIT = 800


def create_app() -> FastAPI:
    app = FastAPI(title="HR Chatbot Backend (with Sessions)", version=APP_VERSION)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if ALLOWED_ORIGINS == "*" else [o.strip() for o in ALLOWED_ORIGINS.split(",")],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        """
        Log every API call with selected headers, optional body preview, and duration.
        """
        request_id = uuid.uuid4().hex
        request.state.request_id = request_id
        start_ts = time.perf_counter()
        path = request.url.path
        method = request.method
        query = request.url.query
        client = request.client.host if request.client else "-"

        headers_of_interest = {
            "x-user-id": request.headers.get("x-user-id"),
            "x-session-id": request.headers.get("x-session-id"),
            "x-admin-email": request.headers.get("x-admin-email"),
        }

        body_preview = ""
        if method.upper() in {"POST", "PUT", "PATCH", "DELETE"}:
            try:
                # Check if this is a file upload (multipart/form-data)
                content_type = request.headers.get("content-type", "").lower()
                is_file_upload = "multipart/form-data" in content_type
                
                if is_file_upload:
                    # For file uploads, just log metadata instead of binary content
                    # Read body to get size and filename, but we'll need to restore it
                    body_bytes = await request.body()
                    if body_bytes:
                        # Try to extract filename from multipart data (basic parsing)
                        # Only decode a small portion to find filename, not the entire binary
                        try:
                            # Read first 2KB to find filename (multipart headers are at the start)
                            preview_bytes = body_bytes[:2048]
                            body_str = preview_bytes.decode("utf-8", errors="replace")
                            filename_match = None
                            if "filename=" in body_str:
                                try:
                                    # Extract filename from multipart boundary
                                    parts = body_str.split("filename=")
                                    if len(parts) > 1:
                                        filename_part = parts[1].split("\n")[0].strip().strip('"')
                                        filename_match = filename_part
                                except Exception:
                                    pass
                        except Exception:
                            filename_match = None
                        
                        size_kb = len(body_bytes) / 1024
                        if filename_match:
                            body_preview = f"<file upload: {filename_match}, size={size_kb:.1f}KB>"
                        else:
                            body_preview = f"<file upload, size={size_kb:.1f}KB>"
                    
                    # Restore body stream so endpoint can read it
                    async def receive():
                        return {"type": "http.request", "body": body_bytes}
                    request._receive = receive
                else:
                    # For non-file uploads, log body content (truncated)
                    body_bytes = await request.body()
                    if body_bytes:
                        body_text = body_bytes.decode("utf-8", errors="replace").strip()
                        if len(body_text) > _LOG_BODY_LIMIT:
                            extra = len(body_text) - _LOG_BODY_LIMIT
                            body_text = f"{body_text[:_LOG_BODY_LIMIT]}... <truncated {extra} chars>"
                        body_preview = body_text
                    
                    # Restore body stream so endpoint can read it
                    async def receive():
                        return {"type": "http.request", "body": body_bytes}
                    request._receive = receive
            except Exception:
                body_preview = "<unavailable>"

        logger.info(
            "[API] start req_id=%s method=%s path=%s client=%s query=%s headers=%s body=%s",
            request_id,
            method,
            path,
            client,
            query,
            {k: v for k, v in headers_of_interest.items() if v},
            body_preview,
        )

        try:
            response = await call_next(request)
        except Exception as exc:
            duration_ms = (time.perf_counter() - start_ts) * 1000
            logger.exception(
                "[API] error req_id=%s method=%s path=%s duration_ms=%.1f err=%s",
                request_id,
                method,
                path,
                duration_ms,
                exc,
            )
            raise

        duration_ms = (time.perf_counter() - start_ts) * 1000
        if response.status_code >= 500:
            logger.error(
                "[API] fail  req_id=%s method=%s path=%s status=%s duration_ms=%.1f",
                request_id,
                method,
                path,
                response.status_code,
                duration_ms,
            )
        else:
            logger.info(
                "[API] done  req_id=%s method=%s path=%s status=%s duration_ms=%.1f",
                request_id,
                method,
                path,
                response.status_code,
                duration_ms,
            )
        return response

    app.include_router(system_router)
    app.include_router(sessions_router)
    app.include_router(auth_router)
    app.include_router(chat_router)
    app.include_router(admin_router)

    @app.on_event("startup")
    def _ensure_indexes():
        """Ensure performance indexes exist on startup."""
        from sqlalchemy import text
        from app.core.database import ENGINE

        try:
            with ENGINE.connect() as conn:
                # Check if our indexes exist
                check_sql = text("""
                    SELECT COUNT(*) as cnt
                    FROM information_schema.statistics
                    WHERE table_schema = DATABASE()
                      AND table_name = 'messages'
                      AND index_name = 'idx_messages_session_created_desc'
                """)
                result = conn.execute(check_sql).fetchone()

                if result and result[0] > 0:
                    print("[startup] Performance indexes already exist, skipping")
                    return

                print("[startup] Creating performance indexes...")

                # Create indexes one by one (safer than running whole file)
                indexes = [
                    "CREATE INDEX IF NOT EXISTS idx_messages_session_created_desc ON messages(session_id, created_utc DESC)",
                    "CREATE INDEX IF NOT EXISTS idx_messages_session_role_created_desc ON messages(session_id, role, created_utc DESC)",
                    "CREATE INDEX IF NOT EXISTS idx_messages_session_failed_created ON messages(session_id, is_failed, created_utc DESC)",
                    "CREATE INDEX IF NOT EXISTS idx_feedback_session_rating ON feedback(session_id, rating)",
                    "CREATE INDEX IF NOT EXISTS idx_messages_user_created_failed ON messages(user_id, created_utc DESC, is_failed)",
                    "CREATE INDEX IF NOT EXISTS idx_sessions_lang ON sessions(lang)",
                    # New optimized indexes for export operations
                    "CREATE INDEX IF NOT EXISTS idx_messages_failed_role_created ON messages(is_failed, role, created_utc)",
                    "CREATE INDEX IF NOT EXISTS idx_messages_session_role ON messages(session_id, role, created_utc, id)",
                    "CREATE INDEX IF NOT EXISTS idx_sessions_title ON sessions(title, lang, user_id)",
                ]

                for idx_sql in indexes:
                    try:
                        conn.execute(text(idx_sql))
                        conn.commit()
                    except Exception as e:
                        print(f"[startup] Index creation warning: {e}")
                        # Continue with other indexes even if one fails

                # Analyze tables
                try:
                    conn.execute(text("ANALYZE TABLE messages"))
                    conn.execute(text("ANALYZE TABLE feedback"))
                    conn.execute(text("ANALYZE TABLE sessions"))
                    conn.commit()
                    print("All Code Exectuted")
                except Exception as e:
                    print(f"[startup] ANALYZE warning: {e}")

                print("[startup] Performance indexes created successfully")

        except Exception as e:
            print(f"[startup] Index creation error: {e}")
            # Don't crash the app if index creation fails

    @app.on_event("startup")
    def _load_suggest():
        try:
            if USE_QNA_SUGGEST:
                if AZURE_QNA_PROJECT_EN:
                    suggest_index.load_qna(AZURE_QNA_PROJECT_EN, "en")
                if AZURE_QNA_PROJECT_JP:
                    suggest_index.load_qna(AZURE_QNA_PROJECT_JP, "ja")
            else:
                if SUGGEST_TSV_EN:
                    suggest_index.load_tsv(SUGGEST_TSV_EN, "en")
                if SUGGEST_TSV_JP:
                    suggest_index.load_tsv(SUGGEST_TSV_JP, "ja")
        except Exception as e:
            print("[startup] suggest load error:", e)

    @app.on_event("startup")
    async def _start_qna_cache():
        """Start QnA cache service on startup."""
        try:
            from app.services.qna_cache_service import start_cache_sync
            logger.info("[startup] Starting QnA cache service...")
            await start_cache_sync()
            logger.info("[startup] QnA cache service started successfully")
        except Exception as e:
            logger.error(f"[startup] QnA cache service failed to start: {e}", exc_info=True)
            # Don't crash the app if cache fails

    @app.on_event("shutdown")
    async def _stop_qna_cache():
        """Stop QnA cache service on shutdown."""
        try:
            from app.services.qna_cache_service import stop_cache_sync
            logger.info("[shutdown] Stopping QnA cache service...")
            await stop_cache_sync()
            logger.info("[shutdown] QnA cache service stopped")
        except Exception as e:
            logger.error(f"[shutdown] QnA cache service stop error: {e}")

    return app


__all__ = ["create_app"]
