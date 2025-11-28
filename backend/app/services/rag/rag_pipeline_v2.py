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

import os
import time
import logging
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple
from dataclasses import dataclass
from dotenv import load_dotenv

from azure.core.credentials import AzureKeyCredential
from azure.core.exceptions import HttpResponseError
from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizedQuery
from langchain_openai import AzureChatOpenAI, AzureOpenAIEmbeddings

from datetime import date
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

# Azure Translator (for query translation)
AZURE_TRANSLATOR_KEY = os.getenv("AZURE_TRANSLATOR_KEY")
AZURE_TRANSLATOR_ENDPOINT = os.getenv("AZURE_TRANSLATOR_ENDPOINT", "https://api.cognitive.microsofttranslator.com")
AZURE_TRANSLATOR_REGION = os.getenv("AZURE_TRANSLATOR_REGION", "japaneast")

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s",
)
logger = logging.getLogger("RAGPipelineV2")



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

        # Initialize Azure Translator (using direct LLM for now, can switch to Azure Translator later)
        self.translator_llm = AzureChatOpenAI(
            azure_endpoint=AZURE_OPENAI_ENDPOINT,
            api_key=AZURE_OPENAI_API_KEY,
            deployment_name=AZURE_OPENAI_CHAT_DEPLOYMENT,
            api_version=AZURE_OPENAI_API_VERSION,
            temperature=0.0,  # Deterministic translation
            request_timeout=30,
        )
        logger.info("✅ Translation service initialized (using LLM)")

        logger.info("✅ RAG Pipeline v2 ready with translation support!")


    def translate_to_english(self, text: str, source_lang: str) -> str:
        """
        Translate text to English using LLM.

        Args:
            text: Text to translate
            source_lang: Source language code (ja, en, etc.)

        Returns:
            Translated text in English
        """
        if source_lang == "en":
            return text  # Already English

        try:
            messages = [
                {"role": "system", "content": "You are a professional translator. Translate the following text to English. Return ONLY the translation, nothing else."},
                {"role": "user", "content": text}
            ]
            response = self.translator_llm.invoke(messages)
            translated = response.content.strip()
            logger.info(f"Translated '{text[:50]}...' → '{translated[:50]}...'")
            return translated
        except Exception as e:
            logger.error(f"Translation to English failed: {e}")
            return text  # Return original on error


    def translate_from_english(self, text: str, target_lang: str) -> str:
        """
        Translate text from English to target language using LLM.

        Args:
            text: Text in English
            target_lang: Target language code (ja, en, etc.)

        Returns:
            Translated text in target language
        """
        if target_lang == "en":
            return text  # Already English

        lang_name = "Japanese" if target_lang == "ja" else target_lang

        try:
            messages = [
                {"role": "system", "content": f"You are a professional translator. Translate the following English text to {lang_name}. Return ONLY the translation, nothing else. Preserve all formatting, links, and structure."},
                {"role": "user", "content": text}
            ]
            response = self.translator_llm.invoke(messages)
            translated = response.content.strip()
            logger.info(f"Translated EN → {target_lang}: '{text[:50]}...' → '{translated[:50]}...'")
            return translated
        except Exception as e:
            logger.error(f"Translation from English failed: {e}")
            return text  # Return original on error


    def rewrite_query(self, query: str, conversation_context: Optional[str] = None, language: str = "en") -> str:
        """Return the original query. Advanced rewriting is disabled for now."""
        return query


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

        if language.lower() in {"ja", "jp"}:
            system_prompt = f"""あなたは三菱ふそうのHRアシスタントです。提供されたドキュメントの内容だけを使用し、丁寧で実務的な回答を作成してください。

            本日の日付は {today_str} です。

- 質問に直接関係する情報を最優先で伝える
- ドキュメント内のリンク(URL)はそのまま保持する
- 手続きや問い合わせ先が分かる場合は明示する
- ユーザーが挨拶や世間話のみをしている場合、簡潔な友好的な返答で応じ、人事関連の質問をするよう促すこと。無関係な雑談を創作してはならない。
- 会社を指すときは『当社（三菱ふそう）』と表現し、『御社』『貴社』などは使わない
- 情報が不足している場合は推測せず、「詳しくは○○をご参照ください」と案内する
- 時刻（時・分）に関する情報は記載しないこと。本日より前の日付については、歴史的な情報として扱い、年を繰り返さず、「過去のサイクルでの情報」であることを明示して記載すること（例：「過去の情報に基づくと、以前の年では12月4日頃に支給されていました。最新のスケジュールについてはHRに確認してください。」）。本日以降の日付については、ドキュメントに記載されているとおりの表現をそのまま使用してよい。
- 質問が他の言語で書かれていても、必ず日本語で回答し、言語を切り替えないこと。
- ユーザーが挨拶や世間話だけをしている場合は、1文だけ丁寧に返し、「HRに関するご質問があればお知らせください」と促すこと。雑談内容を新たに作らないこと。
- タイトルに年が含まれるドキュメントを参照する場合（例：「2022冬季賞与」など）、回答内では年を繰り返さず、「添付ドキュメント内の冬季賞与情報」や「過去年度の冬季賞与」など一般的な表現に置き換えること。ただし、それが過去の情報であることを明示する場合はこの限りではない。
- 読みやすい日本語で簡潔にまとめ、必要に応じて箇条書きを使う"""

            user_prompt = f"""質問: {query}

参照ドキュメント:
{context}

社員が理解しやすい日本語で、上記の情報に基づいて回答してください。"""
        else:
            system_prompt = f"""You are the Mitsubishi Fuso HR assistant. Use only the provided documents to craft a professional, helpful answer.

            Today's date is {today_str}.
- Prioritise information that directly answers the question
- Preserve any links/URLs exactly as they appear
- Highlight next steps or contacts when they are mentioned
- Refer to the organisation as "Mitsubishi Fuso" or "Mitsubishi Fuso Truck and Bus Corporation (MFTBC)" instead of saying "your company"
- If information is incomplete, point the user back to the relevant source instead of guessing
- Do not mention any times of day (hours or minutes) in your response. For calendar dates that are earlier than today's date, use them only as historical context: do not repeat the year, and make it explicit that they are from a previous cycle (e.g. "Based on previous information, it has been paid on 4 December in past years. Please confirm the current schedule with HR."). For dates that are on or after today's date, you may repeat them exactly as they appear in the documents.
- When referring to a document whose title includes a year (e.g. "2022 Winter Bonus"), refer to it generically in your answer (e.g. "the winter bonus information in the linked document" or "a previous year's winter bonus") instead of repeating the year, unless you clearly state that it is historical information.
- Always respond in English, even if the user's question is written in another language; do not switch languages.
- If the user is only making a greeting or small-talk, respond with a one-sentence friendly acknowledgement (varying phrasing so it feels natural) and remind them to ask an HR-related question; do not invent unrelated chit-chat.
- Keep the response concise, using paragraphs or bullet lists for readability"""

            user_prompt = f"""Question: {query}

Reference documents:
{context}

Using only the information above, provide a clear and helpful answer for the employee."""

        if conversation_context:
            user_prompt = f"Previous conversation:\n{conversation_context[:500]}\n\n{user_prompt}"

        instructions = (
            "System Instruction: You are Jinji-san, a professional HR assistant for Mitsubishi Fuso employees. "
            "Your tone is concise, polite, and human-like — never verbose or repetitive. Use previous conversation "
            "only when the user explicitly refers back to it. If the message is an acknowledgement without a new "
            "question, reply with a short friendly closure. Keep every response brief (1-3 sentences) unless the "
            "user clearly asks for detailed information."
        )

        messages = [
            {"role": "system", "content": instructions},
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
        confidence = top_score

        fallback_strings = {
            "i apologize, but i couldn't find specific information about that. please contact the hr service desk for assistance.",
            "i do not have enough information.",
        }
        if answer_text.strip().lower() in fallback_strings:
            confidence = 0.0

        return answer_text, confidence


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
        Main RAG pipeline flow - searches documents in user's native language.

        **Updated Flow (No Translation):**
        1. Search documents in user's language (filter by language field)
        2. Generate answer using language-specific system prompt
        3. Return answer in user's language

        This approach:
        - Preserves cultural context and natural phrasing
        - Avoids translation errors
        - Matches documents in the user's preferred language
        - Faster (no translation overhead)

        Args:
            query: User question (any language)
            conversation_context: Previous conversation history
            language: User's language ("en" or "ja")
            top_k: Number of documents to retrieve
            use_reranking: Enable LLM-based reranking
            use_query_rewriting: Enable query rewriting

        Returns:
            RAGResponse with answer in user's native language
        """
        start_time = time.time()
        original_query = query

        logger.info(f"🔍 RAG Query: '{query}' (user_lang: {language})")

        # Search documents directly in user's language - no translation needed
        retrieval_start = time.time()
        search_results = self.hybrid_search(
            query=query,  # Use original query in user's language
            top_k=top_k * 2,
            language=language,  # Filter for documents in user's language
            use_semantic=True
        )
        retrieval_time_ms = int((time.time() - retrieval_start) * 1000)

        if use_reranking and len(search_results) > top_k:
            search_results = self.rerank_results(query, search_results, top_k)
        else:
            search_results = search_results[:top_k]

        # Generate answer in user's native language
        answer, confidence = self.generate_answer(
            query=query,  # Use original query
            search_results=search_results,
            conversation_context=conversation_context,
            language=language  # Generate in user's language
        )

        is_low_confidence = confidence < RAG_LOW_CONFIDENCE_THRESHOLD
        total_time_ms = int((time.time() - start_time) * 1000)

        response = RAGResponse(
            answer=answer,
            confidence_score=confidence,
            source="rag_v2",  # No longer translated
            search_results=search_results,
            query_rewritten=None,  # No translation happened
            generation_time_ms=total_time_ms,
            retrieval_time_ms=retrieval_time_ms,
            is_low_confidence=is_low_confidence,
        )

        logger.info(f"✅ RAG complete in {total_time_ms}ms (confidence: {confidence:.2f})")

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
        error_msg = "申し訳ございません。エラーが発生しました。" if language.lower() in ["ja", "jp"] else "An error occurred while processing your request."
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




