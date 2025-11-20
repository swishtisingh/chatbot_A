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

from copy import deepcopy
from dotenv import load_dotenv
from langchain_community.vectorstores import AzureSearch
from langchain_openai import AzureChatOpenAI
from langchain.prompts import PromptTemplate
from .conversation_services import get_context_for_conversation
from app.utils.rag_pipeline_v2 import get_answer_rag as get_answer_rag_v2


# ------------------------------------------------------------------
# ✅ Load environment
# ------------------------------------------------------------------
env_path = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=env_path)
AZURE_QNA_PROJECT_EN = os.environ.get("AZURE_QNA_PROJECT_EN")
AZURE_QNA_PROJECT_JP = os.environ.get("AZURE_QNA_PROJECT_JP")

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
# ✅ Utility helpers
# ------------------------------------------------------------------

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
# ✅ Hybrid QnA + RAG Answer Logic
# ------------------------------------------------------------------
import sys
import base64

# Add backend folder to sys.path so azure_qna can be imported
sys.path.append(os.path.abspath(os.path.join(__file__, "../../..")))

from azure_qna import query_kb, QnAError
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
        logger.info("QnA raw response for query='%s': %s", query, qna_response)
        if "error" in qna_response or len(qna_response) == 0:
            logger.warning("QnA failed or returned no results for query='%s': %s",
                           query,
                           qna_response.get("error", "empty response"),
            )
            try:
                result = get_answer_rag_v2(
                    query=query,
                    language=language,
                )
            except Exception:
                logger.exception("Fallback RAG call failed for query='%s'", query)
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
            pipeline_state = deepcopy(rag_meta.get("_pipeline") or {})
            pipeline_state.update({
                "workflow": "cqa_unavailable_fallback",
                "cqa_status": "empty",
                "rag_status": "success",
            })
            pipeline_state.setdefault("is_fallback", False)
            rag_meta["_pipeline"] = pipeline_state
            result["metadata"] = rag_meta
            logger.info("Fallback RAG response for query='%s': %s", query, result)
            return result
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
                pipeline_state = deepcopy(rag_meta.get("_pipeline") or {})
                pipeline_state.update({
                    "workflow": "cqa_low_confidence_fallback",
                    "cqa_status": "low_confidence",
                    "rag_status": "success",
                })
                pipeline_state.setdefault("is_fallback", False)
                rag_meta["_pipeline"] = pipeline_state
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


