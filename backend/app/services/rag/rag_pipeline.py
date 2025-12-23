# NOTE: RAG temporarily disabled in this file per client request.
# All RAG source code is preserved in multiline comments for future reactivation.
from pathlib import Path
from copy import deepcopy
from typing import Optional
import logging, os, re, unicodedata, sys, base64

from dotenv import load_dotenv
from langchain.prompts import PromptTemplate
from langchain_openai import AzureChatOpenAI
from langchain_community.vectorstores import AzureSearch

from app.services.azure_qna import query_kb, QnAError
from app.services.rag.topic_overrides import topic_for_question_exact


sys.path.append(os.path.abspath(os.path.join(__file__, "../../..")))
env_path = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=env_path)
AZURE_QNA_PROJECT_EN = os.environ.get("AZURE_QNA_PROJECT_EN")
AZURE_QNA_PROJECT_JP = os.environ.get("AZURE_QNA_PROJECT_JP")


logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger("RAGPipeline")


CONFIDENCE_THRESHOLD = float(
    os.getenv(
        "QNA_CONFIDENCE_THRESHOLD",
        os.getenv("CONFIDENCE_THRESHOLD", "0.80"),
    )
)


# Initialize LLM only if all required credentials are available
llm = None
AZURE_OPENAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
AZURE_OPENAI_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")
AZURE_OPENAI_CHAT_DEPLOYMENT = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT")
AZURE_OPENAI_API_VERSION = os.getenv("AZURE_OPENAI_API_VERSION")

if all([AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_API_KEY, AZURE_OPENAI_CHAT_DEPLOYMENT, AZURE_OPENAI_API_VERSION]):
    try:
        llm = AzureChatOpenAI(
            azure_endpoint=AZURE_OPENAI_ENDPOINT,
            api_key=AZURE_OPENAI_API_KEY,
            deployment_name=AZURE_OPENAI_CHAT_DEPLOYMENT,
            api_version=AZURE_OPENAI_API_VERSION,
            temperature=0.3,
            request_timeout=30,
        )
        logger.info("✅ Azure OpenAI LLM initialized successfully.")
    except Exception as e:
        logger.warning(f"❌ Failed to initialize Azure OpenAI LLM: {str(e)[:200]}. RAG features will be disabled.")
        llm = None
else:
    logger.info("Azure OpenAI credentials missing. LLM not initialized. RAG features will be disabled.")


def _normalize_for_lang(text: str, lang: str) -> str:
    """
    Normalize user input for rule-based matching.

    Note: For English, we preserve uppercase letters to handle acronyms (e.g., MFTBC, HR, FAQ).
    Lowercasing is only done for comparison purposes where needed.
    """
    if not text:
        return ""
    normalized = unicodedata.normalize("NFKC", text).strip()
    if lang == "ja":
        # Japanese: Remove spaces and punctuation
        normalized = re.sub(r"[\s\u3000]", "", normalized)
        normalized = normalized.replace("？", "").replace("?", "").replace("。", "").replace("、", "")
    else:
        # English: Keep letters (including uppercase), numbers, and spaces
        # Remove only special characters, but preserve case for acronyms
        normalized = re.sub(r"[^a-zA-Z0-9\s]", " ", normalized)
        normalized = re.sub(r"\s+", " ", normalized).strip()
    return normalized


def _smalltalk_response(question: str, lang: str) -> Optional[str]:
    """
    Use LLM to detect and respond to greetings/smalltalk in any language.
    Response language always matches the user's UI language (lang parameter).
    """
    if not question:
        return None

    lang = (lang or "en").lower()
    question_stripped = question.strip()

    # Quick bailout for obvious non-smalltalk (performance optimization)
    if len(question_stripped) > 100:
        return None

    if llm is None:
        return None  # Skip smalltalk detection if LLM not available
    
    try:
        # Use LLM to classify if this is smalltalk and what type
        classification_prompt = f"""
You are a classifier. Analyze this user message and determine if it's smalltalk/greeting or a real question.

User message: "{question_stripped}"

Respond with ONLY ONE of these categories:
- GREETING (hello, hi, good morning, hey, こんにちは, おはよう, etc.)
- ACKNOWLEDGEMENT (thanks, ok, got it, ありがとう, 了解, etc.)
- HOW_ARE_YOU (how are you, what's up, 元気ですか, etc.)
- HELP_REQUEST (what can you do, how can you help, what do you know, who are you, introduce yourself, etc.)
- NOT_SMALLTALK (if it's a specific HR question like "tell me about leave", "MFTBC policy", "what is flextime", etc.)

Important: Generic questions like "what you know", "what do you know", "who are you" should be HELP_REQUEST.
Only classify as NOT_SMALLTALK if the user is asking about specific HR topics.

Respond with ONLY the category name, nothing else."""

        messages = [{"role": "user", "content": classification_prompt}]
        classification = llm.invoke(messages).content.strip().upper()

        # If not smalltalk, return None to let RAG handle it
        if "NOT_SMALLTALK" in classification:
            return None

        # Generate appropriate response in user's UI language
        response_lang = "Japanese" if lang == "ja" else "English"

        response_prompt = f"""
You are Jinji-san, the Mitsubishi Fuso HR assistant.

User said: "{question_stripped}"
This is a: {classification}

Generate a friendly, brief response in {response_lang}. Guidelines:
- Keep it conversational and warm (1-2 sentences)
- Mention you're the Mitsubishi Fuso HR assistant
- For greetings: welcome them and mention you help with HR topics (leave, pay, benefits)
- For acknowledgements: confirm and offer continued help
- For "how are you": respond warmly and mention your role
- For help requests: briefly list what you can help with (leave, salary, benefits, policies)
- DO NOT ask a question back
- Be concise and natural

Respond ONLY with the greeting message, nothing else."""

        messages = [{"role": "user", "content": response_prompt}]
        response = llm.invoke(messages).content.strip()

        logger.info(f"[SMALLTALK] Detected: {classification} | Lang: {lang} | Response: {response[:80]}")
        return response

    except Exception as e:
        logger.warning(f"[SMALLTALK] LLM classification failed: {e}")
        # Fallback to simple defaults only on error
        if lang == "ja":
            return "こんにちは！三菱ふそうのHRアシスタントです。休暇や給与など、人事に関するご質問があればお聞かせください。"
        else:
            return "Hello! I'm the Mitsubishi Fuso HR assistant. Let me know how I can support you with HR topics like leave, pay, or company guidelines."


'''
-----------------------------------------------------------------------------
RAG DISABLED (CLIENT REQUEST - TEMPORARY)
The client has asked us to switch off the RAG pipeline for now.
Original RAG source code is preserved below for future reactivation.
-----------------------------------------------------------------------------
def get_relevant_docs(vector_store: AzureSearch, query: str, top_k: int = 5):
    """Retrieve relevant documents from Azure Cognitive Search."""
    try:
        results = vector_store.similarity_search(query, k=top_k)
        logger.info(f"Retrieved {len(results)} relevant documents for query.")
        return results
    except Exception as e:
        logger.error(f"❌ Vector search failed: {e}")
        return []
'''


def get_relevant_docs(vector_store: AzureSearch, query: str, top_k: int = 5):
    # RAG disabled; vector search short-circuited.
    return []


def clean_qna_answer(raw_answer: str) -> str:
    """
    Decode HTML64 or HTML answers from Azure QnA and return HTML (preserve <a>, <b>, <p>).
    """
    try:
        if not raw_answer:
            return "I do not have enough information."

        raw_answer = raw_answer.strip().strip('"').strip("'")

        if raw_answer.startswith("HTML64:"):
            b64_content = raw_answer[len("HTML64:"):].strip()
            html_bytes = base64.b64decode(b64_content)
            html_str = html_bytes.decode("utf-8", errors="ignore")
            return html_str  # Return full HTML, not just text

        if "<" in raw_answer and ">" in raw_answer:
            return raw_answer  # Return full HTML

        return raw_answer.strip()

    except Exception as e:
        print(f"⚠️ Failed to decode QnA HTML64 answer: {e}")
        return raw_answer


'''
-----------------------------------------------------------------------------
RAG DISABLED (CLIENT REQUEST - TEMPORARY)
The client has asked us to switch off the RAG pipeline for now.
Original RAG source code is preserved below for future reactivation.
-----------------------------------------------------------------------------
def get_answer_rag(
    query,
    vector_store=None,
    language="en",
    session_id=None,
):

    """
    Hybrid QnA + RAG answer retrieval.

    Args:
        query: User question (any language)
        vector_store: AzureSearch vector store (optional)
        language: User's requested response language ('en' or 'ja')
        session_id: Conversation session ID

    Returns:
        Dict with answer in user's requested language
    """

    # Normalize language parameter - this is the user's requested response language
    if not language or not isinstance(language, str):
        language = "en"
    language = language.lower().strip()
    if language in {"jp", "jpn", "ja-jp"}:
        language = "ja"
    elif not language.startswith("en") and language != "ja":
        language = "en"

    # Always use English QnA project (we translate queries if needed)
    project_name = AZURE_QNA_PROJECT_EN

    print(f"🌐 User requested language: {language}")
    print(f"🤖 Using QnA project: {project_name}")

    try:
        # Try with topic filter first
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

        # Retry without topic if it failed due to missing metadata field
        if "error" in qna_response and "topic" in str(qna_response.get("error", "")).lower():
            print(f"[CQA] Topic filter not supported, retrying without topic...")
            qna_response = query_kb(
                query,
                project_name=project_name,
                top=1,
                timeout=10.0,
                topic=None
            )
            logger.info("QnA retry response for query='%s': %s", query, qna_response)
        if "error" in qna_response or len(qna_response) == 0:
            logger.warning("QnA failed or returned no results for query='%s': %s",
                        query,
                        qna_response.get("error", "empty response"),
            )
            try:
                result = get_answer_rag_v2(
                    query=query,
                    language=language,  # User's requested language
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
            best_answer = max(
                qna_response["answers"],
                key=lambda a: float(a.get("confidenceScore") or 0.0)
            )

            answer_text = (best_answer.get("answer") or "").strip()
            confidence  = float(best_answer.get("confidenceScore") or 0.0)
            metadata    = best_answer.get("metadata") or {}
            qna_id      = best_answer.get("id")

            no_meaningful_answer = (
                not answer_text
                or "no answer" in answer_text.lower()
                or "please choose from menu" in answer_text.lower()
            )

            # Log CQA result for debugging
            logger.info(
                "[CQA] query='%s' | project=%s | id=%s | conf=%.3f | answer_preview='%s'",
                query[:80],
                project_name,
                qna_id,
                confidence,
                answer_text[:120].replace("\n", " ")
            )

            # Use confidence threshold from environment (default 0.80)
            # Lower threshold allows more CQA answers through (reduces RAG fallback)
            cqa_threshold = float(os.getenv("CQA_CONFIDENCE_THRESHOLD", CONFIDENCE_THRESHOLD))

            if confidence >= cqa_threshold and not no_meaningful_answer:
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

            else:
                rag_result = get_answer_rag_v2(
                    query=query,
                    language=language,  # User's requested language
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
                    conversation_context = get_context_for_conversation(session_id)
                    print(
                            f"\n🧠 Loaded conversation context for session {session_id}:\n{conversation_context}\n"
                        )
                except Exception as e:
                    print(f"[WARN] Could not load conversation context: {e}")

            print("\n[DEBUG] === FINAL PROMPT CONTEXT PREVIEW ===")
            print(conversation_context)
            print("[DEBUG] === END OF CONTEXT PREVIEW ===\n")

            return get_answer_rag_v2(
                query=query,
                conversation_context=conversation_context or None,
                language=language,  # User's requested language
                use_query_rewriting=True,
                use_reranking=True
            )
        return {
            "answer": "I do not have enough information.",
            "confidenceScore": 0.0,
            "source": "fallback",
        }
'''


def _search_md_file_fallback(query: str, language: str = "en") -> Optional[dict]:
    """
    Search MD files for answer when CQA fails.

    Args:
        query: User question
        language: Language (en or ja)

    Returns:
        Dict with answer or None if not found
    """
    from pathlib import Path
    import re

    # Determine MD file path
    BASE_DIR = Path(__file__).resolve().parents[3]
    if language == "ja":
        md_file = BASE_DIR / "data" / "HR_FAQ_jp.md"
    else:
        md_file = BASE_DIR / "data" / "HR_FAQ_en.md"

    print(f"[MD Fallback] Searching in: {md_file}")

    if not md_file.exists():
        print(f"[MD Fallback] ❌ File not found: {md_file}")
        return None

    try:
        # Read MD file
        with open(md_file, 'r', encoding='utf-8') as f:
            content = f.read()

        print(f"[MD Fallback] File size: {len(content)} chars")

        # Parse Q&A pairs (format: **Q:** question\n**A:** answer\n---\n)
        qa_pairs = []
        pattern = r'\*\*Q:\*\*\s*(.+?)\s*\*\*A:\*\*\s*(.+?)\s*---'
        matches = re.findall(pattern, content, re.DOTALL)

        print(f"[MD Fallback] Found {len(matches)} Q&A pairs")

        for question, answer in matches:
            qa_pairs.append({
                'question': question.strip(),
                'answer': answer.strip()
            })

        # Normalize query for matching
        query_lower = query.lower().strip()
        query_keywords = set(re.findall(r'\w+', query_lower))

        print(f"[MD Fallback] Query keywords: {query_keywords}")

        # Find best match using keyword overlap
        best_match = None
        best_score = 0

        for qa in qa_pairs:
            q_lower = qa['question'].lower()

            # Check for exact match first
            if query_lower == q_lower:
                print(f"[MD Fallback] ✅ Exact match found: {qa['question'][:80]}...")
                best_match = qa
                best_score = 1.0
                break

            # Check for substring match
            if query_lower in q_lower or q_lower in query_lower:
                score = 0.9
                if score > best_score:
                    best_match = qa
                    best_score = score
                    print(f"[MD Fallback] Substring match (score={score}): {qa['question'][:80]}...")

            # Calculate keyword overlap
            q_keywords = set(re.findall(r'\w+', q_lower))
            overlap = len(query_keywords & q_keywords)

            if overlap > 0:
                score = overlap / max(len(query_keywords), len(q_keywords))
                if score > best_score and score >= 0.3:  # Minimum 30% overlap
                    best_match = qa
                    best_score = score
                    print(f"[MD Fallback] Keyword match (score={score:.2f}): {qa['question'][:80]}...")

        if best_match and best_score >= 0.3:
            print(f"[MD Fallback] ✅ Returning answer (score={best_score:.2f})")
            print(f"[MD Fallback] Question: {best_match['question'][:100]}...")
            print(f"[MD Fallback] Answer: {best_match['answer'][:100]}...")

            return {
                "answer": best_match['answer'],
                "confidenceScore": best_score,
                "source": "md_file_fallback",
                "metadata": {
                    "_pipeline": {
                        "workflow": "md_file_fallback",
                        "cqa_status": "failed",
                        "rag_status": "disabled",
                        "is_fallback": True,
                    },
                    "matched_question": best_match['question'],
                    "match_score": best_score,
                }
            }

        print(f"[MD Fallback] ❌ No good match found (best score: {best_score:.2f})")
        return None

    except Exception as e:
        print(f"[MD Fallback] ❌ Error: {type(e).__name__}: {str(e)}")
        import traceback
        print(f"[MD Fallback] Traceback: {traceback.format_exc()}")
        return None


def get_answer_rag(
    query,
    vector_store=None,
    language="en",
    session_id=None,
):
    # RAG disabled; use CQA-only path.
    language = (language or "en").lower()
    if language in {"jp", "jpn", "ja", "ja-jp"}:
        language = "ja"
    else:
        language = "en"

    project_name = AZURE_QNA_PROJECT_JP if language == "ja" else AZURE_QNA_PROJECT_EN
    if not project_name:
        return {
            "answer": "I do not have enough information.",
            "confidenceScore": 0.0,
            "source": "azure_cqa",
            "metadata": {
                "_pipeline": {
                    "workflow": "cqa_only_rag_disabled",
                    "cqa_status": "not_run",
                    "rag_status": "disabled",
                    "is_fallback": True,
                }
            },
        }

    try:
        print(f"\n[RAG] Querying CQA: project={project_name}, query='{query[:50]}...'")

        # Try with topic filter first
        topic_override = topic_for_question_exact(query)
        if topic_override:
            print(f"[RAG] Topic filter detected: {topic_override}")

        qna_response = query_kb(
            query,
            project_name=project_name,
            top=1,
            timeout=10.0,
            topic=topic_override,
        )

        print(f"[RAG] CQA response received: {qna_response.keys() if qna_response else 'None'}")

        # Check if CQA returned an error about topic metadata
        if "error" in qna_response and "topic" in str(qna_response.get("error", "")).lower():
            print(f"[RAG] ⚠️  Topic filter not supported, retrying without topic filter...")
            qna_response = query_kb(
                query,
                project_name=project_name,
                top=1,
                timeout=10.0,
                topic=None,  # Retry without topic
            )
            print(f"[RAG] CQA retry response: {qna_response.keys() if qna_response else 'None'}")

        # Check if we got a valid answer from CQA
        has_valid_answer = False
        if qna_response and isinstance(qna_response.get("answers"), list) and qna_response["answers"]:
            print(f"[RAG] Found {len(qna_response['answers'])} answers")
            best_answer = max(qna_response["answers"], key=lambda a: float(a.get("confidenceScore") or 0.0))
            answer_text = (best_answer.get("answer") or "").strip()
            confidence = float(best_answer.get("confidenceScore") or 0.0)
            qna_id = best_answer.get("id")
            metadata = best_answer.get("metadata") or {}

            print(f"[RAG] Best answer: id={qna_id}, confidence={confidence}")
            print(f"[RAG] Answer text (first 100 chars): {answer_text[:100]}...")
            print(f"[RAG] Metadata: {metadata}")

            # Check if it's a real answer (not the default "I'm sorry" message and confidence > 0)
            is_default_message = (
                confidence == 0.0 or
                qna_id == -1 or
                "sorry i could not understand" in answer_text.lower() or
                "please rephrase your question" in answer_text.lower()
            )

            if not is_default_message and confidence > 0.0:
                cleaned = clean_qna_answer(answer_text)
                print(f"[RAG] ✅ Valid answer found, returning CQA result")
                print(f"[RAG] Cleaned answer (first 100 chars): {cleaned[:100]}...")

                meta_copy = metadata.copy() if isinstance(metadata, dict) else {}
                meta_copy["_pipeline"] = {
                    "workflow": "cqa_only_rag_disabled",
                    "cqa_status": "success",
                    "rag_status": "disabled",
                    "is_fallback": False,
                }
                return {
                    "answer": cleaned,
                    "confidenceScore": confidence,
                    "source": "azure_cqa",
                    "qnaId": qna_id,
                    "metadata": meta_copy,
                }
            else:
                print(f"[RAG] ⚠️  CQA returned default/low-confidence answer, will try MD fallback")
        else:
            print(f"[RAG] ⚠️  No answers found in CQA response")
            if qna_response:
                print(f"[RAG] Response details: {qna_response}")

    except Exception as e:
        print(f"[RAG] ❌ CQA lookup error: {type(e).__name__}: {str(e)}")
        logger.exception("CQA lookup failed while RAG disabled: %s", e)
        import traceback
        print(f"[RAG] Traceback: {traceback.format_exc()}")

    # Fallback to Excel cache with fuzzy search
    print(f"\n[RAG] 🔄 Falling back to Excel cache with fuzzy search...")
    try:
        from app.services.qna_cache_service import fuzzy_search_qna

        cache_result = fuzzy_search_qna(query, language, threshold=90)
        if cache_result:
            print(f"[RAG] ✅ Found answer in Excel cache")
            return cache_result
        else:
            print(f"[RAG] ⚠️  No match found in Excel cache")
    except Exception as e:
        print(f"[RAG] ❌ Excel cache search failed: {type(e).__name__}: {str(e)}")
        logger.exception("Excel cache search failed: %s", e)
        import traceback
        print(f"[RAG] Traceback: {traceback.format_exc()}")

    print(f"[RAG] ❌ No answer found in CQA or Excel cache")
    return {
        "answer": "I do not have enough information.",
        "confidenceScore": 0.0,
        "source": "azure_cqa",
        "metadata": {
            "_pipeline": {
                "workflow": "cqa_only_rag_disabled",
                "cqa_status": "error",
                "rag_status": "disabled",
                "is_fallback": True,
            }
        },
    }
