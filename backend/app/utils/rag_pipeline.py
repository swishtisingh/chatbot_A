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
        temperature=0,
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
If the answer is not found in the provided context, say exactly:
"I do not have enough information."

Question:
{question}

Documents:
{context}

Answer:
"""
prompt_template = PromptTemplate(
    template=PROMPT_TEMPLATE, input_variables=["question", "context"]
)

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
def rag_answer(question: str, vector_store: AzureSearch, top_k: int = 5) -> str:
    """Generate an answer using RAG (Azure Search + Azure OpenAI)."""
    logger.info(f"[RAG] Starting retrieval for query: {question}")

    # 🔍 Step 1: Retrieve relevant documents
    docs = get_relevant_docs(vector_store, question, top_k)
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
    context = "\n".join([d.page_content for d in docs]) if docs else "No relevant documents found."
    prompt = prompt_template.format(question=question, context=context)

    # 🧠 Step 4: Invoke LLM
    try:
        result = llm.invoke(prompt)
        content = result.content if hasattr(result, "content") else str(result)
        logger.info("✅ RAG answer generated successfully.")
        logger.debug(f"[RAG] LLM raw output: {content}")
        return content
    except Exception as e:
        logger.exception("❌ LLM failed to generate response.")
        return "An error occurred while generating the RAG response."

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


def get_answer_rag(query, vector_store=None, language="en", top_k_qna=3, top_k_rag=5, session_id=None):

    """
    Hybrid QnA + RAG answer retrieval.
    - query: user question
    - vector_store: AzureSearch vector store (optional)
    - language: manually set ('en' or 'ja')
    """

    language = language.lower().strip()
    project_name = AZURE_QNA_PROJECT_JP if language in {"ja", "jp"} else AZURE_QNA_PROJECT_EN

    print(f"🌐 Language: {language}")
    print(f"🤖 Using QnA project: {project_name}")

    # ---------------- QnA Attempt ----------------
    try:
        qna_response = query_kb(query, project_name=project_name, top=top_k_qna)
        print(f"📥 QnA raw response: {qna_response}")

        if qna_response and "answers" in qna_response:
            best_answer = qna_response["answers"][0]
            answer_text = best_answer.get("answer", "").strip()
            confidence = best_answer.get("confidenceScore", 0)
            metadata = best_answer.get("metadata", {})

            # Determine if answer is meaningful
            no_meaningful_answer = (
                not answer_text
                or "no answer" in answer_text.lower()
                or "please choose from menu" in answer_text.lower()
            )
            is_chitchat = metadata.get("editorial") == "chitchat"

            # Return QnA answer only if meaningful and high confidence
            if confidence >= CONFIDENCE_THRESHOLD and not no_meaningful_answer and not is_chitchat:
                return clean_qna_answer(answer_text)

    except QnAError as e:
        print(f"❌ QnAError: {e} → Falling back to RAG.")
    except Exception as e:
        print(f"❌ Unexpected error querying QnA: {e} → Falling back to RAG.")

    # ---------------- Fallback to RAG ----------------
    if vector_store is not None:
        print("💡 Using RAG pipeline fallback...")

        # 🧠 Step 1: Retrieve previous context (if session exists)
        if session_id:
            try:
                from app.db import get_context_for_conversation  # avoid circular import
                context = get_context_for_conversation(session_id, limit=6)
                if context:
                    print(f"\n🧠 Loaded conversation context for session {session_id}:\n{context}\n")
                    # Prepend context to the user query
                    query = f"{context}\n\nUser: {query}"
            except Exception as e:
                print(f"[WARN] Could not load conversation context: {e}")

        # 🧩 Step 2: Retrieve documents from vector store
        docs = vector_store.similarity_search(query, k=top_k_rag)

        # 🧩 Step 3: Construct prompt for RAG LLM
        prompt = f"Context:\n{docs}\n\nQuestion:\n{query}"

        print("\n[DEBUG] === FINAL PROMPT SENT TO LLM ===")
        print(prompt)
        print("[DEBUG] === END OF PROMPT ===\n")

        # 🧩 Step 4: Call your existing RAG logic
        return rag_answer(prompt, vector_store, top_k=top_k_rag)


    return "I do not have enough information."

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

