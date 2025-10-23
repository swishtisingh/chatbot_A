# rag_pipeline.py
# ------------------------------------------------------------------
# RAG + Azure QnA Hybrid Pipeline
# Uses Azure OpenAI (LLM) + Azure Cognitive Search (Vector Store)
# with fallback to RAG if Azure QnA confidence is low.
# ------------------------------------------------------------------

import os
import logging
from pathlib import Path
from typing import Optional, List
from dotenv import load_dotenv
from langchain_community.vectorstores import AzureSearch
from langchain_openai import AzureChatOpenAI
from langchain.prompts import PromptTemplate
from .azure_search_utils import load_vectorstore
from .conversation_services import get_context_for_conversation


# ------------------------------------------------------------------
# ✅ Load environment
# ------------------------------------------------------------------
env_path = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=env_path)
AZURE_QNA_ENDPOINT = os.environ.get("AZURE_QNA_ENDPOINT")
AZURE_QNA_KEY = os.environ.get("AZURE_QNA_KEY")
AZURE_QNA_PROJECT_EN = os.environ.get("AZURE_QNA_PROJECT_EN")
AZURE_QNA_PROJECT_JP = os.environ.get("AZURE_QNA_PROJECT_JP")
AZURE_QNA_DEPLOYMENT = os.environ.get("AZURE_QNA_DEPLOYMENT")
# ------------------------------------------------------------------
# ✅ Logging setup
# ------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger("RAGPipeline")

# ------------------------------------------------------------------
# ✅ Configuration
# ------------------------------------------------------------------
CONFIDENCE_THRESHOLD = float(os.getenv("QNA_CONFIDENCE_THRESHOLD", 0.80))
PROJECT_ENGLISH = os.getenv("QNA_PROJECT_ENGLISH", "english-knowledgebase")
PROJECT_JAPANESE = os.getenv("QNA_PROJECT_JAPANESE", "japanese-knowledgebase")

# ------------------------------------------------------------------
# ✅ Azure OpenAI LLM Setup
# ------------------------------------------------------------------
try:
    llm = AzureChatOpenAI(
        azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
        api_key=os.getenv("AZURE_OPENAI_API_KEY"),
        deployment_name=os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT"),
        api_version=os.getenv("AZURE_OPENAI_API_VERSION"),
        temperature=0.3,
        request_timeout=30,
    )
    logger.info("✅ Azure OpenAI LLM initialized successfully.")
except Exception as e:
    logger.exception("❌ Failed to initialize Azure OpenAI LLM.")
    raise e

# ------------------------------------------------------------------
# ✅ Prompt Template
# ------------------------------------------------------------------
PROMPT_TEMPLATE = """
You are a highly reliable assistant. 
Answer the user's question **only** using the information from the retrieved documents.

If the answer is not found in the provided context:
- Say exactly "I do not have enough information." if {user_lang} = "en".
- Say exactly "十分な情報を持っていません。" if {user_lang} = "ja/jp".

Question:
{question}

Documents:
{context}

Answer:
"""
prompt_template = PromptTemplate(
    template=PROMPT_TEMPLATE, input_variables=["question", "context", "user_lang"]
)

# ------------------------------------------------------------------
# ✅ Utility helpers
# ------------------------------------------------------------------
def _trim_text(value: str, *, limit: int) -> str:
    """Return the last ``limit`` characters of ``value`` (stripped).

    Azure Cognitive Search as well as Azure OpenAI impose fairly strict
    limits on the size of the payloads they will accept.  During
    integration testing we observed that forwarding the full conversation
    history could easily exceed those limits (especially because bot
    answers tend to be long HTML blobs).  Once that happens the upstream
    SDK raises an exception and the FE surfaces the generic
    "An error occurred while generating the RAG response" message.

    To keep the behaviour predictable we aggressively trim the context to
    a safe window before we pass it to either retrieval or generation.
    Retaining the tail keeps the most recent turns, which are the ones we
    care about for contextualisation.
    """

    if not value:
        return ""

    value = value.strip()
    if len(value) <= limit:
        return value

    trimmed = value[-limit:]
    logger.debug(
        "[Context] Conversation snippet trimmed from %s to %s characters.",
        len(value),
        len(trimmed),
    )
    return trimmed

# ------------------------------------------------------------------
# ✅ Retrieval Logic
# ------------------------------------------------------------------
def get_relevant_docs(vector_store: AzureSearch, query: str, top_k: int = 5):
    """Retrieve relevant documents from Azure Cognitive Search."""
    try:
        results = vector_store.similarity_search(query, k=top_k)
        logger.info(f"Retrieved {len(results)} relevant documents for query.")
        return results
    except Exception as e:
        logger.error(f"❌ Vector search failed: {e}")
        return []

# ------------------------------------------------------------------
# ✅ RAG Answer Generation
# ------------------------------------------------------------------
def rag_answer(
    question: str,
    vector_store: AzureSearch,
    top_k: int = 5,
    conversation_context: str | None = None,
    language: str = "en",
):
    """Generate an answer using RAG (Azure Search + Azure OpenAI).
    Returns a dict with answer, confidence, and source for consistency with QnA responses.
    """
    logger.info(f"[RAG] Starting retrieval for query: {question} (language: {language})")

    retrieval_query = question
    trimmed_for_retrieval = _trim_text(conversation_context, limit=512) if conversation_context else ""
    if trimmed_for_retrieval:
        retrieval_query = f"{question}\n\nRecent conversation:\n{trimmed_for_retrieval}"

    # 🔍 Step 1: Retrieve relevant documents
    docs = get_relevant_docs(vector_store, retrieval_query, top_k)
    logger.info(f"[RAG] Retrieved {len(docs)} documents from vector store.")

    # 🧾 Step 2: Log document details for debugging
    print("\n================ RAG SEARCH RESULTS ================\n")
    if not docs:
        print("⚠️ No relevant documents found.\n")
    else:
        for i, doc in enumerate(docs, start=1):
            print(f"--- Document {i} ---")
            print(f"Source: {doc.metadata.get('source', 'N/A')}")
            print(f"Score: {doc.metadata.get('@search.score', 'N/A')}")
            print(f"Content preview:\n{doc.page_content[:700]}\n")  # show first 700 chars
            print("----------------------------------------------------\n")

    # 🧩 Step 3: Prepare context and prompt
    kb_context = (
        "\n".join([d.page_content for d in docs])
        if docs
        else "No relevant documents found."
    )

    context_sections = []
    trimmed_for_prompt = _trim_text(conversation_context, limit=2048) if conversation_context else ""
    if trimmed_for_prompt:
        context_sections.append(f"Conversation history:\n{trimmed_for_prompt}")
    context_sections.append(f"Knowledge base documents:\n{kb_context}")

    prompt_context = "\n\n".join(context_sections)

    language = language.lower()
    prompt = prompt_template.format(
        question=question,
        context=conversation_context or "",
        user_lang=language
    )

    # 🔒 Enforce response language based on frontend 'lang'
    if language == "en":
        enforce_lang = "Respond ONLY in English, even if the question is in another language."
    elif language in {"jp", "ja"}:
        enforce_lang = "入力が英語でも、日本語でのみ答えてください。"
    else:
        enforce_lang = f"Respond only in {language}."

    # Prepend instruction to the existing prompt
    prompt = enforce_lang + "\n\n" + prompt


    # 🧠 Step 4: Invoke LLM
    try:
        result = llm.invoke(prompt)
        content = result.content if hasattr(result, "content") else str(result)
        logger.info("✅ RAG answer generated successfully.")
        logger.debug(f"[RAG] LLM raw output: {content}")

        # Check if the response indicates no information
        no_info_messages = {
            "I do not have enough information.",
            "十分な情報がありません。",
        }

        # Return structured response for consistency with QnA
        if content.strip() in no_info_messages:
            return {
                "answer": content,
                "confidenceScore": 0.0,
                "source": "rag",
            }

        # High confidence for RAG-generated answers (since LLM generated them)
        return {
            "answer": content,
            "confidenceScore": 0.80,  # High confidence for RAG answers
            "source": "rag",
        }
    except Exception as e:
        logger.exception("❌ LLM failed to generate response.")
        return {
            "answer": "An error occurred while generating the RAG response.",
            "confidenceScore": 0.0,
            "source": "rag",
        }

# ------------------------------------------------------------------
# ✅ Hybrid QnA + RAG Answer Logic
# ------------------------------------------------------------------
import sys
import os
import base64
from bs4 import BeautifulSoup

# Add backend folder to sys.path so azure_qna can be imported
sys.path.append(os.path.abspath(os.path.join(__file__, "../../..")))

from azure_qna import query_kb, QnAError
from langdetect import detect

# Threshold for QnA confidence
CONFIDENCE_THRESHOLD = 0.80  # adjust if needed

def clean_qna_answer(raw_answer: str) -> str:
    """
    Decode HTML64 or HTML answers from Azure QnA and return HTML (preserve <a>, <b>, <p>).
    """
    try:
        if not raw_answer:
            return "I do not have enough information."

        raw_answer = raw_answer.strip().strip('"').strip("'")

        # Decode HTML64
        if raw_answer.startswith("HTML64:"):
            b64_content = raw_answer[len("HTML64:"):].strip()
            html_bytes = base64.b64decode(b64_content)
            html_str = html_bytes.decode("utf-8", errors="ignore")
            return html_str  # Return full HTML, not just text

        # Plain HTML
        if "<" in raw_answer and ">" in raw_answer:
            return raw_answer  # Return full HTML

        return raw_answer.strip()

    except Exception as e:
        print(f"⚠️ Failed to decode QnA HTML64 answer: {e}")
        return raw_answer


def get_answer_rag(
    query,
    vector_store=None,
    language="en",
    top_k_qna=3,
    top_k_rag=5,
    session_id=None,
):

    """
    Hybrid QnA + RAG answer retrieval.
    - query: user question
    - vector_store: AzureSearch vector store (optional)
    - language: manually set ('en' or 'ja')
    """

    # Normalize language - handle None and variants
    if not language or not isinstance(language, str):
        language = "en"
    language = language.lower().strip()
    # Normalize jp variants to ja
    if language in {"jp", "jpn", "ja-jp"}:
        language = "ja"
    elif not language.startswith("en") and language != "ja":
        language = "en"

    project_name = AZURE_QNA_PROJECT_JP if language == "ja" else AZURE_QNA_PROJECT_EN

    print(f"🌐 Language: {language}")
    print(f"🤖 Using QnA project: {project_name}")

    # ---------------- QnA Attempt ----------------
    try:
        qna_response = query_kb(query, project_name=project_name, top=top_k_qna)
        print(f"📥 QnA raw response: {qna_response}")

        if qna_response and isinstance(qna_response.get("answers"), list) and qna_response["answers"]:
            # pick the best candidate by confidenceScore
            best_answer = max(
                qna_response["answers"],
                key=lambda a: float(a.get("confidenceScore") or 0.0)
            )

            answer_text = (best_answer.get("answer") or "").strip()
            confidence  = float(best_answer.get("confidenceScore") or 0.0)
            metadata    = best_answer.get("metadata") or {}
            qna_id      = best_answer.get("id")

            # consider empty/placeholder answers as "not meaningful"
            no_meaningful_answer = (
                not answer_text
                or "no answer" in answer_text.lower()
                or "please choose from menu" in answer_text.lower()
            )


            # Return QnA answer if confidence is above threshold AND meaningful
            # if confidence >= CONFIDENCE_THRESHOLD and not no_meaningful_answer:
            #     # Keep your HTML64 handling, but return a STRUCTURED payload
            #     cleaned = clean_qna_answer(answer_text)
            #     return {
            #         "answer": cleaned,
            #         "confidenceScore": confidence,
            #         "source": "azure_cqa",
            #         "qnaId": qna_id,
            #         "metadata": metadata,
            #     }

            # If confidence is moderate (0.60-0.79) and answer is meaningful, still return it
            # but let main.py decide whether to use it based on its own threshold
            if confidence <= 0.80:
                from app.utils.rag_pipeline_v2 import get_answer_rag
                ans_result = get_answer_rag(
                    query=query, 
                    language=language,
                    session_id=session_id
                )
                # ans_result = clean_qna_answer(ans_result.get("answer"))
                return  {
                    "answer": ans_result.get("answer"),
                    "confidenceScore": confidence,
                    # "source": "azure_sa",
                    "qnaId": qna_id,
                    "metadata": metadata,
                }
                # cleaned = clean_qna_answer(answer_text)
                # print(f"⚠️ QnA confidence {confidence:.2f} below threshold {CONFIDENCE_THRESHOLD}, but returning anyway")
                # return {
                #     "answer": cleaned,
                #     "confidenceScore": confidence,
                #     "source": "azure_cqa",
                #     "qnaId": qna_id,
                #     "metadata": metadata,
                # }

    except QnAError as e:
        print(f"❌ QnAError: {e} → Falling back to RAG.")
    except Exception as e:
        print(f"❌ Unexpected error querying QnA: {e} → Falling back to RAG.")

    # ---------------- Fallback to RAG ----------------
    if vector_store is not None:
        print("💡 Using RAG pipeline fallback...")

        # 🧠 Step 1: Retrieve previous context (if session exists)
        conversation_context = ""
        if session_id:
            try:
                conversation_context = get_context_for_conversation(
                    session_id, user_messages=1, bot_messages=1
                )
                if conversation_context:
                    print(
                        f"\n🧠 Loaded conversation context for session {session_id}:\n{conversation_context}\n"
                    )
            except Exception as e:
                print(f"[WARN] Could not load conversation context: {e}")

        print("\n[DEBUG] === FINAL PROMPT CONTEXT PREVIEW ===")
        print(conversation_context)
        print("[DEBUG] === END OF CONTEXT PREVIEW ===\n")

        # 🧩 Step 2-4: Call RAG flow using the structured helper
        return rag_answer(
            question=query,
            vector_store=vector_store,
            top_k=top_k_rag,
            conversation_context=conversation_context or None,
            language=language,
        )


    # No vector store available - return structured response with low confidence
    return {
        "answer": "I do not have enough information.",
        "confidenceScore": 0.0,
        "source": "fallback",
    }

# ------------------------------------------------------------------
# ✅ Main Test (Standalone Mode)
# ------------------------------------------------------------------
if __name__ == "__main__":
    try:
        vector_store = load_vectorstore(
            index_name=os.getenv("AZURE_SEARCH_INDEX_NAME", "fuso-hr-documents"),
        )
        logger.info("✅ Vector store loaded successfully.")
    except Exception as e:
        logger.exception("❌ Failed to initialize vector store.")
        exit(1)

    print("\n🚀 Hybrid QnA + RAG Chatbot (type 'exit' to quit)\n")
    while True:
        query = input("You: ").strip()
        if query.lower() in {"exit", "quit"}:
            print("👋 Goodbye!")
            break

        # Ask language manually (for testing, can be automated later)
        language = input("🌐 Language? (en/ja): ").strip().lower()

        # Validate input
        if language not in {"en", "ja"}:
            print("⚠️ Invalid choice, defaulting to English.")
            language = "en"

        # Get response from hybrid QnA + RAG pipeline
        response = get_answer_rag(query, vector_store, language=language)
        print(f"\n💬 Bot: {response}\n")

