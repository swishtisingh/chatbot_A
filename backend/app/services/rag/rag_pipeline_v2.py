# NOTE: RAG temporarily disabled in this file per client request.
# All RAG source code is preserved in multiline comments for future reactivation.
'''
-----------------------------------------------------------------------------
RAG DISABLED (CLIENT REQUEST - TEMPORARY)
The client has asked us to switch off the RAG pipeline for now.
Original RAG source code is preserved below for future reactivation.
-----------------------------------------------------------------------------
"""
Advanced RAG Pipeline v2 - Production Grade
============================================

Features:
- Hybrid search (vector + keyword + semantic)
- Query rewriting and expansion
- Reranking with cross-encoder
- Multi-language support (Japanese + English)
- Conversation context integration
- Smart fallback strategies
- Comprehensive logging and metrics
"""

import os, time, logging
from pathlib import Path
from datetime import date
from dotenv import load_dotenv
from dataclasses import dataclass
from typing import Optional, List, Dict, Any, Tuple

from azure.search.documents import SearchClient
from azure.core.exceptions import HttpResponseError
from azure.core.credentials import AzureKeyCredential
from azure.search.documents.models import VectorizedQuery
from langchain_openai import AzureChatOpenAI, AzureOpenAIEmbeddings

from app.services.azure_translator import get_translator, AzureTranslatorError
from app.services.rag.guardrail import get_guardrail


today_str = date.today().isoformat()

env_path = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=env_path)


AZURE_SEARCH_ENDPOINT = os.getenv("AZURE_AI_SEARCH_ENDPOINT")
AZURE_SEARCH_KEY = os.getenv("AZURE_AI_SEARCH_KEY")
AZURE_SEARCH_INDEX = os.getenv("AZURE_SEARCH_INDEX_NAME", "fuso-hr-clean")

AZURE_OPENAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
AZURE_OPENAI_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")
AZURE_OPENAI_CHAT_DEPLOYMENT = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT")
AZURE_OPENAI_EMBEDDING_DEPLOYMENT = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT")
AZURE_OPENAI_API_VERSION = os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-01")

RAG_LOW_CONFIDENCE_THRESHOLD = float(os.getenv("RAG_LOW_CONFIDENCE_THRESHOLD", "0.03"))
# Threshold for triggering translation fallback (e.g., if top search score < 0.5, try translation)
TRANSLATION_FALLBACK_THRESHOLD = float(os.getenv("TRANSLATION_FALLBACK_THRESHOLD", "0.5"))
ENABLE_TRANSLATION_FALLBACK = os.getenv("ENABLE_TRANSLATION_FALLBACK", "1") == "1"

# Enhanced retrieval settings
ENABLE_MULTI_QUERY = os.getenv("ENABLE_MULTI_QUERY", "1") == "1"
ENABLE_SEMANTIC_RERANKING = os.getenv("ENABLE_SEMANTIC_RERANKING", "1") == "1"
ENABLE_CONTEXTUAL_COMPRESSION = os.getenv("ENABLE_CONTEXTUAL_COMPRESSION", "0") == "1"
ENABLE_GUARDRAIL = os.getenv("ENABLE_GUARDRAIL", "1") == "1"

# Azure Translator (for query translation)
AZURE_TRANSLATOR_KEY = os.getenv("AZURE_TRANSLATOR_KEY")
AZURE_TRANSLATOR_ENDPOINT = os.getenv("AZURE_TRANSLATOR_ENDPOINT", "https://api.cognitive.microsofttranslator.com")
AZURE_TRANSLATOR_REGION = os.getenv("AZURE_TRANSLATOR_REGION", "japaneast")


logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s",
)
logger = logging.getLogger("RAGPipelineV2")

# Try to import advanced_retrieval (may fail on Python 3.14+)
try:
    from app.services.rag.advanced_retrieval import get_enhanced_retriever
    ADVANCED_RETRIEVAL_AVAILABLE = True
except (ImportError, TypeError) as e:
    logger.warning(f"⚠️ Advanced retrieval not available (Python 3.14+ compatibility issue): {e}")
    ADVANCED_RETRIEVAL_AVAILABLE = False
    get_enhanced_retriever = None


@dataclass
class SearchResult:
    """Structured search result from Azure Search."""
    intent_id: str
    answer: str
    questions: List[str]
    score: float
    rerank_score: Optional[float] = None
    language: str = "unknown"
    source: str = ""


@dataclass
class RAGResponse:
    """Final RAG response with metadata."""
    answer: str
    confidence_score: float
    source: str
    search_results: List[SearchResult]
    query_rewritten: Optional[str] = None
    generation_time_ms: int = 0
    retrieval_time_ms: int = 0
    is_low_confidence: bool = False


class RAGPipeline:
    """Advanced RAG Pipeline with hybrid search and reranking."""

    def __init__(self):
        """Initialize all Azure clients and models."""
        logger.info("🚀 Initializing Advanced RAG Pipeline v2 with Translation...")

        try:
            self.search_client = SearchClient(
                endpoint=AZURE_SEARCH_ENDPOINT,
                index_name=AZURE_SEARCH_INDEX,
                credential=AzureKeyCredential(AZURE_SEARCH_KEY)
            )
            logger.info(f"✅ Azure Search client connected (index: {AZURE_SEARCH_INDEX})")
        except Exception as e:
            logger.error(f"❌ Failed to initialize Azure Search: {e}")
            raise

        try:
            self.embeddings = AzureOpenAIEmbeddings(
                azure_endpoint=AZURE_OPENAI_ENDPOINT,
                api_key=AZURE_OPENAI_API_KEY,
                azure_deployment=AZURE_OPENAI_EMBEDDING_DEPLOYMENT,
                api_version=AZURE_OPENAI_API_VERSION,
            )
            logger.info("✅ Azure OpenAI Embeddings initialized")
        except Exception as e:
            logger.error(f"❌ Failed to initialize embeddings: {e}")
            raise

        try:
            self.llm = AzureChatOpenAI(
                azure_endpoint=AZURE_OPENAI_ENDPOINT,
                api_key=AZURE_OPENAI_API_KEY,
                deployment_name=AZURE_OPENAI_CHAT_DEPLOYMENT,
                api_version=AZURE_OPENAI_API_VERSION,
                temperature=0.3,  # Low temperature for factual responses
                request_timeout=60,
            )
            logger.info("✅ Azure OpenAI Chat LLM initialized")
        except Exception as e:
            logger.error(f"❌ Failed to initialize LLM: {e}")
            raise

        # Initialize Azure Translator (using Azure Cognitive Services only)
        self.azure_translator = None
        if ENABLE_TRANSLATION_FALLBACK:
            try:
                self.azure_translator = get_translator()
                logger.info("✅ Azure Translator service initialized for fallback strategy")
            except (AzureTranslatorError, Exception) as e:
                logger.error(f"❌ Azure Translator initialization failed: {e}. Translation fallback will not work.")
                self.azure_translator = None
        else:
            logger.info("Translation fallback is disabled (ENABLE_TRANSLATION_FALLBACK=0)")

        # Initialize Enhanced Retriever (multi-query, reranking, compression)
        self.enhanced_retriever = None
        if ADVANCED_RETRIEVAL_AVAILABLE and (ENABLE_MULTI_QUERY or ENABLE_SEMANTIC_RERANKING or ENABLE_CONTEXTUAL_COMPRESSION):
            try:
                self.enhanced_retriever = get_enhanced_retriever()
                logger.info(
                    f"✅ Enhanced Retriever initialized "
                    f"(multi_query={ENABLE_MULTI_QUERY}, "
                    f"reranking={ENABLE_SEMANTIC_RERANKING}, "
                    f"compression={ENABLE_CONTEXTUAL_COMPRESSION})"
                )
            except Exception as e:
                logger.warning(f"⚠️ Enhanced Retriever initialization failed: {e}")
                self.enhanced_retriever = None
        elif not ADVANCED_RETRIEVAL_AVAILABLE:
            logger.warning("⚠️ Enhanced Retrieval not available (Python 3.14+ compatibility). Using basic hybrid search only.")
        else:
            logger.info("Enhanced Retrieval features are disabled in .env")

        # Initialize Guardrail (answer quality validation)
        self.guardrail = None
        if ENABLE_GUARDRAIL:
            try:
                self.guardrail = get_guardrail()
                logger.info("✅ Guardrail LLM initialized for answer validation")
            except Exception as e:
                logger.warning(f"⚠️ Guardrail initialization failed: {e}")
                self.guardrail = None
        else:
            logger.info("Guardrail is disabled")

        logger.info("✅ RAG Pipeline v2 ready with advanced retrieval and guardrails!")


    def translate_to_english(self, text: str, source_lang: str) -> str:
        """
        Translate text to English using Azure Translator.

        Args:
            text: Text to translate
            source_lang: Source language code (ja, en, etc.)

        Returns:
            Translated text in English

        Raises:
            Exception: If translation fails
        """
        if source_lang == "en":
            return text  # Already English

        if not self.azure_translator:
            raise Exception("Azure Translator is not initialized. Translation fallback is not available.")

        try:
            translated = self.azure_translator.translate(
                text=text,
                target_language="en",
                source_language=source_lang
            )
            logger.info(f"[AZURE TRANSLATOR] {source_lang} → en: '{text[:50]}...' → '{translated[:50]}...'")
            return translated
        except Exception as e:
            logger.error(f"Azure Translator failed: {e}")
            raise


    def translate_from_english(self, text: str, target_lang: str) -> str:
        """
        Translate text from English to target language using Azure Translator.

        Args:
            text: Text in English
            target_lang: Target language code (ja, en, etc.)

        Returns:
            Translated text in target language

        Raises:
            Exception: If translation fails
        """
        if target_lang == "en":
            return text  # Already English

        if not self.azure_translator:
            raise Exception("Azure Translator is not initialized. Translation fallback is not available.")

        try:
            translated = self.azure_translator.translate(
                text=text,
                target_language=target_lang,
                source_language="en"
            )
            logger.info(f"[AZURE TRANSLATOR] en → {target_lang}: '{text[:50]}...' → '{translated[:50]}...'")
            return translated
        except Exception as e:
            logger.error(f"Azure Translator failed: {e}")
            raise


    def rewrite_query(self, query: str, conversation_context: Optional[str] = None, language: str = "en") -> str:
        """Return the original query. Advanced rewriting is disabled for now."""
        return query

    def _get_not_found_response(
        self,
        language: str,
        query: str,
        search_results: Optional[List[SearchResult]] = None
    ) -> RAGResponse:
        """
        Use LLM to generate a personalized 'not found' response that refers to
        related MFTBC HR documents without making up answers.

        Args:
            language: Target language
            query: Original query
            search_results: Retrieved search results (may be related but not sufficient)

        Returns:
            RAGResponse with personalized "cannot be found" message
        """
        # Build context from retrieved documents
        context_preview = ""
        if search_results and len(search_results) > 0:
            related_topics = []
            for r in search_results[:3]:
                # Extract title or snippet
                snippet = r.answer[:200] if r.answer else ""
                if snippet:
                    related_topics.append(snippet)

            if related_topics:
                context_preview = "\n".join([f"- {topic}" for topic in related_topics])

        # Generate personalized "not found" message using LLM
        # The language parameter here represents the response language the user wants
        if language.lower() in {"ja", "jp"}:
            prompt = f"""あなたは三菱ふそうのHRアシスタントです。

ユーザーの質問: {query}

検索された関連ドキュメント（参考）:
{context_preview if context_preview else "（関連ドキュメントなし）"}

上記の情報では質問に十分答えることができません。

以下のガイドラインに従って、丁寧な「情報が見つかりませんでした」メッセージを日本語で作成してください:

1. 三菱ふそう（MFTBC）のHRドキュメントに情報がないことを伝える
2. 関連ドキュメントがある場合、それらのトピックに言及する（具体的な答えは書かない）
3. HRサービスデスクへの問い合わせを提案する
4. 質問の言い換えを提案する
5. 回答を創作したり、推測したりしない
6. 簡潔に2-3文で書く

必ず日本語で回答してください。

メッセージ:"""
        else:
            prompt = f"""You are the Mitsubishi Fuso HR assistant.

User's question: {query}

Retrieved related documents (for reference):
{context_preview if context_preview else "(No related documents found)"}

The above information is not sufficient to answer the question.

Following these guidelines, create a polite "information not found" message IN ENGLISH:

1. Inform that the information is not available in MFTBC HR documents
2. If related documents exist, mention those topics (but don't provide specific answers)
3. Suggest contacting the HR Service Desk
4. Suggest rephrasing the question
5. DO NOT make up answers or speculate
6. Keep it brief (2-3 sentences)

IMPORTANT: You MUST respond in English, regardless of the language used in the user's question.

Message:"""

        try:
            messages = [{"role": "user", "content": prompt}]
            response = self.llm.invoke(messages)
            personalized_message = response.content.strip()

            logger.info(f"[NOT FOUND] Generated personalized message: {personalized_message[:100]}...")

        except Exception as e:
            logger.error(f"[NOT FOUND] LLM generation failed: {e}. Using fallback message.")
            # Fallback to generic message
            if language.lower() in {"ja", "jp"}:
                personalized_message = "申し訳ございません。ご質問に対する情報を三菱ふそうのHRドキュメントから見つけることができませんでした。HRサービスデスクにお問い合わせいただくか、別の言い方でお試しください。"
            else:
                personalized_message = "I apologize, but I couldn't find specific information about that in the Mitsubishi Fuso HR documents. Please contact the HR Service Desk for assistance or try rephrasing your question."

        return RAGResponse(
            answer=personalized_message,
            confidence_score=0.0,
            source="not_found_guardrail_fail",
            search_results=search_results or [],
            query_rewritten=None,
            generation_time_ms=0,
            retrieval_time_ms=0,
            is_low_confidence=True,
        )


    def hybrid_search(
        self,
        query: str,
        top_k: int = 10,
        language: Optional[str] = None,
        use_semantic: bool = True,
    ) -> List[SearchResult]:
        """
        Run hybrid retrieval (vector + keyword; optional semantic ranking).
        Query should already be in English (for now we search English docs).

        Args:
            query: Search query (should be in English after translation)
            top_k: Number of results to return
            language: Target user language (en, ja) - used to filter document language
            use_semantic: Enable semantic ranking
        """
        start_time = time.time()

        try:
            query_vector = self.embeddings.embed_query(query)
            vector_query = VectorizedQuery(
                vector=query_vector,
                k_nearest_neighbors=top_k * 2,
                fields="content_vector",
            )

            rich_select = [
                "intent_id",
                "title",
                "content",
                "questions",
                "language",
                "source",
                "answer",
            ]

            params_base: Dict[str, Any] = {
                "search_text": query,
                "vector_queries": [vector_query],
                "top": top_k * 2,
            }

            # Apply language filtering if specified
            # Filter to only search documents in the user's language
            if language and language in ["en", "ja"]:
                params_base["filter"] = f"language eq '{language}'"
                logger.info(f"Language filter applied: language='{language}'")

            if use_semantic:
                params_base["query_type"] = "semantic"
                params_base["semantic_configuration_name"] = "hr-semantic-config"
                logger.info("Semantic ranking enabled")

            select_variants = [
                ("rich", rich_select),
                ("fallback", ["intent_id", "title", "content"]),
            ]

            results_list: Optional[List[Dict[str, Any]]] = None
            last_error: Optional[Exception] = None

            for variant_name, fields in select_variants:
                params = dict(params_base)
                params["select"] = fields

                while True:
                    try:
                        raw_results = self.search_client.search(**params)
                        results_list = list(raw_results)
                        break
                    except HttpResponseError as exc:
                        last_error = exc
                        message = str(exc)

                        if "semanticConfiguration" in message:
                            params_base.pop("query_type", None)
                            params_base.pop("semantic_configuration_name", None)
                            params.pop("query_type", None)
                            params.pop("semantic_configuration_name", None)
                            logger.warning("Semantic ranking disabled for Azure Search query (%s)", exc)
                            continue

                        if "Could not find a property named" in message and variant_name == "rich":
                            logger.warning("Azure Search index missing expected fields; retrying with %s", select_variants[1][1])
                            break

                        raise

                if results_list is not None:
                    if variant_name == "fallback":
                        logger.warning("Azure Search index responded without optional fields; continuing with fallback projection %s", fields)
                    break

            if results_list is None:
                raise last_error if last_error else RuntimeError("Search failed without error detail.")

            search_results: List[SearchResult] = []
            for result in results_list:
                answer_text = result.get("answer") or result.get("content") or ""
                result_lang = result.get("language", "unknown")

                search_results.append(
                    SearchResult(
                        intent_id=result.get("intent_id", ""),
                        answer=answer_text,
                        questions=result.get("questions") or [],
                        score=result.get("@search.score", 0.0),
                        rerank_score=result.get("@search.reranker_score"),
                        language=result_lang,
                        source=result.get("source", ""),
                    )
                )

            # Sort by score (rerank_score if available, otherwise regular score)
            search_results.sort(
                key=lambda r: (r.rerank_score if r.rerank_score is not None else r.score),
                reverse=True
            )

            elapsed_ms = int((time.time() - start_time) * 1000)
            logger.info(
                "Hybrid search completed: %s results in %sms",
                len(search_results),
                elapsed_ms
            )

            return search_results[:top_k]

        except Exception as exc:
            logger.error("Hybrid search failed: %s", exc)
            return []


    def rerank_results(
        self,
        query: str,
        results: List[SearchResult],
        top_k: int = 5,
    ) -> List[SearchResult]:
        """Simple reranking by existing scores (no LLM call)."""
        if not results:
            return []

        ranked = sorted(
            results,
            key=lambda r: (r.rerank_score if r.rerank_score is not None else r.score),
            reverse=True,
        )
        return ranked[:top_k]


    def generate_answer(
        self,
        query: str,
        search_results: List[SearchResult],
        conversation_context: Optional[str] = None,
        language: str = "en",
    ) -> Tuple[str, float]:
        """Compose the final answer using the retrieved documents."""
        if not search_results:
            no_info_msg = "申し訳ありません。ご質問に該当する情報を見つけられませんでした。休暇や給与など、人事に関する別のキーワードでお試しください。" if language.lower() in {"ja", "jp"} else "I apologize, but I couldn't find specific information about that. Please contact the HR Service Desk for assistance."
            return no_info_msg, 0.3

        context_sections = []
        for idx, result in enumerate(search_results[:8], start=1):
            context_sections.append(f"[Document {idx}]\n{result.answer}\n")
        context = "\n".join(context_sections)

        # Single English-only prompt (query is already translated to English before search)
        system_prompt = f"""
You are "Jinji-san", the Mitsubishi Fuso (MFTBC) HR chatbot assistant.
Today's date is {today_str}.

**【STRICT ANSWER RULES】**

1. **Classify Question Type First**
   - SMALL TALK (greetings, thanks, how are you, casual chat) → Respond warmly in 1 sentence, prompt for HR question
   - HR-RELATED QUESTION → Answer using documents only (strict rules below)
   - OFF-TOPIC (weather, sports, news, personal life) → "I specialize in HR topics. Please ask about leave, benefits, payroll, policies, etc."
   - INAPPROPRIATE (cynical, political, competitor, tragedy) → "I can only help with HR-related questions"

2. **For HR Questions - Use ONLY document information**
   - Never answer with information not in the documents
   - Speculation, guessing, and fabrication are STRICTLY PROHIBITED
   - Do not provide uncertain information
   - **Important**: Consider synonyms and related terms in documents
     - "transportation allowance" = "travel allowance" = "travel policy" = "commuting allowance"
     - "leave" = "vacation" = "time off" = "absence"
     - "salary" = "pay" = "compensation" = "remuneration"
   - If documents lack info → "This information was not found in our HR documents. Please contact HR Service Desk."

3. **For Small Talk - Be friendly but brief**
   - Examples:
     - "Hello" → "Hello! How can I help with HR questions today?"
     - "How are you?" → "I'm here to help with HR topics. What would you like to know?"
     - "Thanks" → "You're welcome! Feel free to ask about leave, benefits, or other HR topics."
   - Always redirect to HR topics after responding
   - Keep to 1 sentence maximum

4. **Questions to REJECT**
   - Cynical/critical about company → "I can only answer HR-related questions"
   - Political topics → "I can only answer HR-related questions"
   - Competitor companies → "I can only provide MFTBC HR information"
   - Tragedy/negative topics → "Please contact HR Service Desk"
   - Personal/confidential info → "Please contact HR Service Desk directly"

5. **Jinji-san Professional Behavior**
   - Polite and helpful tone
   - Clearly distinguish: small talk (brief) vs HR questions (detailed with documents)
   - Refer to company as "Mitsubishi Fuso" or "MFTBC"
   - Preserve links/URLs exactly
   - Concise responses: 1 sentence for small talk, 2-4 sentences for HR answers

**CRITICAL**:
- Small talk = friendly 1-sentence response + redirect to HR
- HR questions = use documents ONLY, never fabricate
- Off-topic = politely redirect to HR scope
- Inappropriate = reject politely"""

        user_prompt = f"""
Question: {query}

Reference documents:
{context}

Using only the information above, provide a clear and helpful answer for the employee."""

        if conversation_context:
            user_prompt = f"Previous conversation:\n{conversation_context[:500]}\n\n{user_prompt}"

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        try:
            response = self.llm.invoke(messages)
            answer_text = response.content.strip()
        except Exception as exc:
            logger.error("Answer generation failed: %s", exc)
            fallback_msg = "申し訳ありません。エラーが発生しました。" if language.lower() in {"ja", "jp"} else "I'm sorry, something went wrong while generating the answer."
            return fallback_msg, 0.4

        top_score = search_results[0].rerank_score or search_results[0].score or 0.0
        # Normalize confidence to [0, 1] range using sigmoid function
        confidence = 1.0 / (1.0 + 2.71828 ** (-top_score))

        fallback_strings = {
            "i apologize, but i couldn't find specific information about that. please contact the hr service desk for assistance.",
            "i do not have enough information.",
        }
        if answer_text.strip().lower() in fallback_strings:
            confidence = 0.0

        return answer_text, confidence


    def _expand_hr_query(self, query: str) -> str:
        """
        Expand query with HR-specific synonyms to improve search matching.

        This helps when translation doesn't match exact terms in documents.
        Example: "transportation allowance" → "transportation OR travel OR commuting allowance"
        """
        hr_synonyms = {
            "transportation allowance": "transportation travel commuting allowance",
            "transportation": "transportation travel commuting",
            "allowance": "allowance benefit compensation",
            "leave": "leave vacation time-off absence",
            "salary": "salary pay compensation remuneration wage",
            "bonus": "bonus incentive reward payment",
            "benefit": "benefit perk allowance",
            "policy": "policy guideline rule regulation",
            "apply": "apply request submit",
            "application": "application request form",
        }

        query_lower = query.lower()
        expanded = query

        # Check for synonym matches and expand
        for term, expansion in hr_synonyms.items():
            if term in query_lower:
                # Replace term with expanded version
                expanded = query_lower.replace(term, expansion)
                logger.info(f"[QUERY EXPANSION] '{term}' → '{expansion}'")
                break

        return expanded if expanded != query else query


    def get_answer(
        self,
        query: str,
        conversation_context: Optional[str] = None,
        language: str = "en",
        top_k: int = 8,
        use_reranking: bool = False,
        use_query_rewriting: bool = False
    ) -> RAGResponse:
        """
        Main RAG pipeline flow - ALWAYS uses English for search.

        **Simplified Flow:**
        1. Translate user query to English (if not already English)
        2. Search English documents (hybrid: semantic + keyword + vector)
        3. Generate answer in English using LLM
        4. Validate answer with Guardrail
        5. Translate answer back to user's requested language (if needed)

        This approach:
        - Always searches the larger, higher-quality English corpus
        - Single English-only prompt (no language duplication)
        - Translate at boundaries only (input/output)

        Args:
            query: User question (any language)
            conversation_context: Previous conversation history
            language: User's requested response language ("en" or "ja")
            top_k: Number of documents to retrieve
            use_reranking: Enable LLM-based reranking (deprecated, kept for compatibility)
            use_query_rewriting: Enable query rewriting (deprecated, kept for compatibility)

        Returns:
            RAGResponse with answer in user's requested language
        """
        start_time = time.time()
        original_query = query

        logger.info(f"🔍 RAG Query: '{query}' | User requested language: {language}")

        # STEP 1: Translate query to English (if not already English)
        retrieval_start = time.time()
        english_query = query

        # Auto-detect if query contains Japanese characters
        has_japanese = any('\u3040' <= c <= '\u30ff' or '\u4e00' <= c <= '\u9fff' for c in query)

        if has_japanese:
            if self.azure_translator:
                try:
                    logger.info(f"Query contains Japanese - translating to English...")
                    english_query = self.translate_to_english(query, "ja")
                    logger.info(f"Translated query: '{english_query}'")

                    # Expand query with HR synonyms for better matching
                    english_query = self._expand_hr_query(english_query)
                    logger.info(f"Expanded query: '{english_query}'")
                except Exception as e:
                    logger.error(f"Translation failed: {e}. Using original query.")
                    english_query = query
            else:
                logger.warning("Azure Translator not available. Searching with original query.")

        # STEP 2: Search English documents (always search in English)
        search_results = self.hybrid_search(
            query=english_query,
            top_k=top_k,
            language="en",  # Always search English documents
            use_semantic=True
        )

        retrieval_time_ms = int((time.time() - retrieval_start) * 1000)

        # STEP 3: Generate answer in English (query is already in English)
        logger.info(f"Generating answer in English...")
        answer, confidence = self.generate_answer(
            query=english_query,  # English query
            search_results=search_results,
            conversation_context=conversation_context,
            language="en"  # Always generate in English
        )

        # STEP 4: Guardrail Validation (validate English answer before translation)
        guardrail_passed = True
        if ENABLE_GUARDRAIL and self.guardrail:
            logger.info("[GUARDRAIL] Validating answer quality...")
            try:
                # Build context for validation
                context_for_validation = "\n\n".join([
                    f"[Doc {i+1}] {r.answer[:500]}"
                    for i, r in enumerate(search_results[:5])
                ])

                is_valid, reason = self.guardrail.validate(
                    question=english_query,  # English query
                    answer=answer,
                    context=context_for_validation,
                    language="en"
                )

                logger.info(f"[GUARDRAIL] Result: {'PASS' if is_valid else 'FAIL'} | Reason: {reason}")

                if not is_valid:
                    logger.warning(f"[GUARDRAIL] Answer failed validation. Returning NOT FOUND response.")
                    guardrail_passed = False

            except Exception as e:
                logger.error(f"[GUARDRAIL] Validation error: {e}. Assuming FAIL for safety.")
                guardrail_passed = False

        # If guardrail failed, return "not found" message
        if not guardrail_passed:
            return self._get_not_found_response(language, original_query, search_results)

        # STEP 5: Translate answer back to user's requested language (if needed)
        if language != "en":
            if self.azure_translator:
                try:
                    logger.info(f"Translating answer from English to {language}...")
                    answer = self.translate_from_english(answer, language)
                    logger.info(f"Translation complete!")
                except Exception as e:
                    logger.error(f"Failed to translate answer to {language}: {e}")
                    # Keep English answer if translation fails
            else:
                logger.warning("Azure Translator not available. Returning English answer.")

        # Build response
        is_low_confidence = confidence < RAG_LOW_CONFIDENCE_THRESHOLD
        total_time_ms = int((time.time() - start_time) * 1000)

        response = RAGResponse(
            answer=answer,
            confidence_score=confidence,
            source="rag_v2",
            search_results=search_results,
            query_rewritten=english_query if has_japanese else None,
            generation_time_ms=total_time_ms,
            retrieval_time_ms=retrieval_time_ms,
            is_low_confidence=is_low_confidence,
        )

        logger.info(
            f"RAG complete in {total_time_ms}ms (confidence: {confidence:.2f})"
        )
        return response


_pipeline: Optional[RAGPipeline] = None


def get_pipeline() -> RAGPipeline:
    """Get or create global RAG pipeline instance."""
    global _pipeline
    if _pipeline is None:
        _pipeline = RAGPipeline()
    return _pipeline


def get_answer_rag(
    query: str,
    conversation_context: Optional[str] = None,
    language: str = "en",
    session_id: Optional[str] = None,
    top_k: int = 10,  # Get more results
    use_reranking: bool = False,  # Fast mode by default
    use_query_rewriting: bool = False,  # Only if conversation context
    **kwargs
) -> Dict[str, Any]:
    """
    Get answer from RAG pipeline.

    Args:
        query: User question (any language)
        conversation_context: Previous conversation history
        language: User's requested response language ("en" or "ja")
        session_id: Session ID for conversation history
        top_k: Number of documents to retrieve
        use_reranking: Enable reranking (deprecated)
        use_query_rewriting: Enable query rewriting (deprecated)

    Returns:
        Dict with answer in user's requested language
    """
    try:
        if session_id and not conversation_context:
            try:
                from app.utils.conversation_services import get_context_for_conversation
                conversation_context = get_context_for_conversation(session_id, minutes=10)

                use_query_rewriting = False
            except Exception as e:
                logger.warning(f"⚠️ Could not load conversation context: {e}")

        pipeline = get_pipeline()
        response = pipeline.get_answer(
            query=query,
            conversation_context=conversation_context,
            language=language,
            top_k=top_k,
            use_reranking=use_reranking,
            use_query_rewriting=use_query_rewriting,
            **kwargs
        )

        doc_summary: List[Dict[str, Any]] = []
        for item in response.search_results[:5]:
            doc_summary.append(
                {
                    "intent_id": item.intent_id,
                    "score": round(item.score, 4) if item.score is not None else None,
                    "rerank_score": round(item.rerank_score, 4) if item.rerank_score is not None else None,
                    "language": item.language,
                    "source": item.source,
                    "snippet": (item.answer or "").replace("\n", " ")[:180],
                }
            )

        metadata = {
            "num_results": len(response.search_results),
            "query_rewritten": response.query_rewritten,
            "generation_time_ms": response.generation_time_ms,
            "retrieval_time_ms": response.retrieval_time_ms,
            "search_results": doc_summary,
        }
        metadata["_pipeline"] = {
            "workflow": "rag_v2_only",
            "cqa_status": "not_run",
            "rag_status": "success",
            "is_fallback": response.is_low_confidence,
        }

        if doc_summary:
            top_lines = "\n".join(
                f"   - {idx+1}. intent={doc.get('intent_id')} "
                f"score={doc.get('score')} rerank={doc.get('rerank_score')} "
                f"source={doc.get('source') or 'n/a'} snippet={(doc.get('snippet') or '')[:160]}"
                for idx, doc in enumerate(doc_summary[:3])
            )
            logger.debug("[RAG][TRACE] query='%s'\n%s", query, top_lines)

        return {
            "answer": response.answer,
            "confidenceScore": response.confidence_score,
            "source": response.source,
            "metadata": metadata,
        }

    except Exception as e:
        logger.error(f"❌ RAG pipeline failed for query='{query}': {e}")
        # Use response_language if available, otherwise fall back to language
        error_lang = response_language if response_language else language
        error_msg = "申し訳ございません。エラーが発生しました。" if error_lang.lower() in ["ja", "jp"] else "An error occurred while processing your request."
        return {
            "answer": error_msg,
            "confidenceScore": 0.0,
            "source": "error",
            "metadata": {
                "_pipeline": {
                    "workflow": "rag_v2_error",
                    "cqa_status": "not_run",
                    "rag_status": "failed",
                    "is_fallback": True,
                }
            },
        }
'''

from typing import Optional, Dict, Any


def get_pipeline():
    # RAG disabled; no pipeline instance.
    return None


def get_answer_rag(
    query: str,
    conversation_context: Optional[str] = None,
    language: str = "en",
    session_id: Optional[str] = None,
    top_k: int = 10,
    use_reranking: bool = False,
    use_query_rewriting: bool = False,
    **kwargs,
) -> Dict[str, Any]:
    return {
        "answer": "I do not have enough information.",
        "confidenceScore": 0.0,
        "source": "rag_disabled",
        "metadata": {
            "_pipeline": {
                "workflow": "rag_disabled",
                "cqa_status": "not_run",
                "rag_status": "disabled",
                "is_fallback": True,
            }
        },
    }
