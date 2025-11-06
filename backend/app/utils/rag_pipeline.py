# rag_pipeline.py
# ------------------------------------------------------------------
# RAG + Azure QnA Hybrid Pipeline
# Uses Azure OpenAI (LLM) + Azure Cognitive Search (Vector Store)
# with fallback to RAG if Azure QnA confidence is low.
# ------------------------------------------------------------------

import os
import logging
import re
import unicodedata
from pathlib import Path
from typing import Optional, List, Dict, Any
from copy import deepcopy
from dotenv import load_dotenv
from langchain_community.vectorstores import AzureSearch
from langchain_openai import AzureChatOpenAI
from langchain.prompts import PromptTemplate
from .azure_search_utils import load_vectorstore
from .conversation_services import get_context_for_conversation
from app.utils.rag_pipeline_v2 import get_answer_rag as get_answer_rag_v2
import traceback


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


def _normalize_for_lang(text: str, lang: str) -> str:
    """Normalize user input for rule-based matching."""
    if not text:
        return ""
    normalized = unicodedata.normalize("NFKC", text).strip()
    if lang == "ja":
        # Drop common punctuation and whitespace for easier matching.
        normalized = re.sub(r"[\s\u3000]", "", normalized)
        normalized = normalized.replace("？", "").replace("?", "").replace("。", "").replace("、", "")
    else:
        normalized = normalized.lower()
        normalized = re.sub(r"[^a-z0-9\s]", " ", normalized)
        normalized = re.sub(r"\s+", " ", normalized).strip()
    return normalized


def _is_acknowledgement(norm_text: str, lang: str) -> bool:
    """Return True if the normalized text is just an acknowledgement/closure."""
    if not norm_text:
        return False

    norm_text = norm_text.strip().strip("!！。｡？?")

    if lang == "ja":
        ack_phrases = {
            "わかりました",
            "了解",
            "了解です",
            "ありがとうございます",
            "ありがとう",
            "感謝します",
            "はい",
            "了解しました",
            "助かりました",
            "大丈夫です",
        }
        return norm_text in ack_phrases

    # English (default)
    ack_phrases = {
        "ok",
        "okay",
        "okey",
        "thanks",
        "thank you",
        "thx",
        "understood",
        "got it",
        "alright",
        "all right",
        "cool",
        "fine",
        "sure",
        "ok thanks",
        "ok thank you",
        "ok understood",
        "got it thanks",
        "thanks a lot",
        "sounds good",
    }
    return norm_text in ack_phrases


def _smalltalk_response(question: str, lang: str) -> Optional[str]:
    """Return a canned response for small-talk style prompts."""
    if not question:
        return None

    lang = (lang or "en").lower()
    norm = _normalize_for_lang(question, lang)

    if lang == "ja":
        if _is_acknowledgement(norm, lang):
            return "了解しました。また必要であればいつでもお知らせください。"
        if any(norm.startswith(prefix) for prefix in ("こんにちは", "こんには", "こんにちわ", "こんちは")):
            return "こんにちは！三菱ふそうのHRアシスタントです。休暇や給与など、人事に関するご質問があればお聞かせください。"
        if norm.startswith("おはよう"):
            return "おはようございます！三菱ふそうのHRアシスタントです。人事に関することで知りたいことがあれば、いつでもお知らせください。"
        if norm.startswith("こんばんは"):
            return "こんばんは！三菱ふそうのHRアシスタントです。休暇、給与、福利厚生など人事に関するご相談があればお伝えください。"
        if "元気ですか" in norm:
            return "おかげさまで元気です。三菱ふそうのHRアシスタントとして、休暇や給与など人事に関するご質問にお答えします。"
        if "どうすれば助けてもらえますか" in norm or ("助け" in norm and "どうすれ" in norm):
            return "私は休暇、給与、福利厚生など人事に関する情報をご案内できます。知りたい内容を教えていただければ、順番にサポートいたします。"
        if "どうすれば支援してもらえますか" in norm or "どうすれば手伝ってもらえますか" in norm:
            return "休暇や福利厚生など人事に関する内容について、ご質問を具体的にお知らせください。必要な情報をご案内いたします。"
        return None

    # English defaults
    if _is_acknowledgement(norm, lang):
        return "Glad I could help! Just let me know if you need anything else."
    if any(norm.startswith(prefix) for prefix in ("hi", "hello", "hey")):
        return "Hello! I'm the Mitsubishi Fuso HR assistant. Let me know how I can support you with HR topics like leave, pay, or company guidelines."
    if norm.startswith("good morning"):
        return "Good morning! I'm the Mitsubishi Fuso HR assistant. Tell me how I can help with HR questions about leave, pay, or benefits today."
    if norm.startswith("good afternoon"):
        return "Good afternoon! I'm the Mitsubishi Fuso HR assistant. I'm ready to help with HR questions about leave, pay, or company policies."
    if norm.startswith("good evening"):
        return "Good evening! I'm the Mitsubishi Fuso HR assistant. Let me know if you need any HR information about leave, pay, or benefits."
    if "how are you" in norm or "how r you" in norm:
        return "I'm doing well, thanks for checking! I'm the Mitsubishi Fuso HR assistant, ready to help with HR questions about leave, salary, or benefits."
    if "how can you help" in norm or "how could you help" in norm or "what can you do" in norm or "how do you help" in norm:
        return "I can assist with HR topics such as leave, salary, benefits, working hours, and company policies. Ask me anything HR-related and I'll guide you to the right information."
    if norm.startswith("help me") or "need help" in norm:
        return "Tell me the HR topic you're curious about—leave, salary, benefits, policies—and I'll provide the information or next steps you need."

    return None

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
from app.utils.topic_overrides import topic_for_question_exact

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

    # Small-talk handling (short greetings / help requests)
    canned = _smalltalk_response(query, language)
    if canned:
        return {
            "answer": canned,
            "confidenceScore": 0.8,
            "source": "smalltalk",
            "metadata": {"matched": "smalltalk"},
        }

    project_name = AZURE_QNA_PROJECT_JP if language == "ja" else AZURE_QNA_PROJECT_EN

    print(f"🌐 Language: {language}")
    print(f"🤖 Using QnA project: {project_name}")

    # ---------------- QnA Attempt ----------------
    try:
        topic_override = topic_for_question_exact(query)  # "hours" for listed 19; else None
        if topic_override:
            print(f"[CQA] topic filter applied: {topic_override}")
        qna_response = query_kb(
            query,
            project_name=project_name,
            top=1,
            timeout=10.0,          # keep bounded; your A/B showed ~2s with topic
            topic=topic_override    # << only set for the 19 questions
        )
        print("**********************")
        print(qna_response)
        print("**********************")
        if "error" in qna_response or len(qna_response) == 0:
            print(f"�s��,? QnA failed or returned no results: {qna_response.get('error', 'empty response')}")
            try:
                result = get_answer_rag_v2(
                    query=query,
                    language=language,
                )
            except Exception as e:
                print(e)
                traceback.print_exc()
                result = {
                    "answer": "I do not have enough information.",
                    "confidenceScore": 0.0,
                    "source": "rag_v2",
                    "metadata": {},
                }
            if not isinstance(result, dict):
                result = {
                    "answer": result,
                    "confidenceScore": 0.0,
                    "source": "rag_v2",
                    "metadata": {},
                }
            rag_meta = deepcopy(result.get("metadata") or {})
            rag_meta["_pipeline"] = {
                "workflow": "cqa_unavailable_fallback",
                "cqa_status": "empty",
                "rag_status": "success",
            }
            result["metadata"] = rag_meta
            print(result)
            return result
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

            # soften confidence when user question does not match KB entries
            try:
                norm_query = _normalize_for_lang(query, language)
                kb_questions = best_answer.get("questions") or []
                exact_match = any(_normalize_for_lang(q, language) == norm_query for q in kb_questions)
                if not exact_match:
                    confidence = min(confidence, 0.3)
            except Exception:
                pass

            # If confidence is high (>0.80), return QnA answer directly
            if confidence > 0.80 and not no_meaningful_answer:
                cleaned = clean_qna_answer(answer_text)
                meta_copy = metadata.copy() if isinstance(metadata, dict) else {}
                meta_copy["_pipeline"] = {
                    "workflow": "cqa_confident",
                    "cqa_status": "success",
                    "rag_status": "skipped",
                }
                return {
                    "answer": cleaned,
                    "confidenceScore": confidence,
                    "source": "azure_cqa",
                    "qnaId": qna_id,
                    "metadata": meta_copy,
                }

            # If confidence is low (<=0.80), fallback to RAG v2
            else:
                from app.utils.rag_pipeline_v2 import get_answer_rag
                rag_result = get_answer_rag(
                    query=query,
                    language=language,
                    session_id=session_id
                )
                if not isinstance(rag_result, dict):
                    rag_result = {
                        "answer": rag_result,
                        "confidenceScore": 0.0,
                        "source": "rag_v2",
                        "metadata": {},
                    }
                rag_conf = float(rag_result.get("confidenceScore") or rag_result.get("confidence") or 0.0)
                rag_source = rag_result.get("source") or "rag_v2"
                rag_meta = deepcopy(rag_result.get("metadata") or {})
                rag_meta["_pipeline"] = {
                    "workflow": "cqa_low_confidence_fallback",
                    "cqa_status": "low_confidence",
                    "rag_status": "success",
                }
                rag_meta["cqa"] = {
                    "id": qna_id,
                    "confidence": confidence,
                    "metadata": metadata,
                }
                return {
                    "answer": rag_result.get("answer"),
                    "confidenceScore": rag_conf,
                    "source": rag_source,
                    "metadata": rag_meta,
                }
            
    except Exception as e:
        if vector_store is not None:
            print("💡 Using RAG pipeline fallback...")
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
            from app.utils.rag_pipeline_v2 import get_answer_rag
            return get_answer_rag(
                query=query,
                conversation_context=conversation_context or None,
                language=language,
                use_query_rewriting=True,
                use_reranking=True
            )
        return {
            "answer": "I do not have enough information.",
            "confidenceScore": 0.0,
            "source": "fallback",
        }


