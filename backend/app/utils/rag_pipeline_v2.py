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
from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizedQuery
from langchain_openai import AzureChatOpenAI, AzureOpenAIEmbeddings
from langchain.prompts import PromptTemplate

# ============================================================================
# CONFIGURATION
# ============================================================================

env_path = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=env_path)

# Azure Search
AZURE_SEARCH_ENDPOINT = os.getenv("AZURE_AI_SEARCH_ENDPOINT")
AZURE_SEARCH_KEY = os.getenv("AZURE_AI_SEARCH_KEY")
AZURE_SEARCH_INDEX = os.getenv("AZURE_SEARCH_INDEX_NAME", "fuso-hr-clean")

# Azure OpenAI
AZURE_OPENAI_ENDPOINT = os.getenv("AZURE_OPENAI_ENDPOINT")
AZURE_OPENAI_API_KEY = os.getenv("AZURE_OPENAI_API_KEY")
AZURE_OPENAI_CHAT_DEPLOYMENT = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT")
AZURE_OPENAI_EMBEDDING_DEPLOYMENT = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT")
AZURE_OPENAI_API_VERSION = os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-01")

# Logging
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s",
)
logger = logging.getLogger("RAGPipelineV2")


# ============================================================================
# DATA CLASSES
# ============================================================================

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


# ============================================================================
# AZURE CLIENTS INITIALIZATION
# ============================================================================

class RAGPipeline:
    """Advanced RAG Pipeline with hybrid search and reranking."""

    def __init__(self):
        """Initialize all Azure clients and models."""
        logger.info("🚀 Initializing Advanced RAG Pipeline v2...")

        # Initialize Search Client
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

        # Initialize Embeddings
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

        # Initialize Chat LLM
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

        logger.info("✅ RAG Pipeline v2 ready!")

    # ========================================================================
    # QUERY PROCESSING
    # ========================================================================

    def rewrite_query(self, query: str, conversation_context: Optional[str] = None, language: str = "en") -> str:
        """
        Rewrite query for better retrieval using LLM.

        Improves search by:
        - Expanding abbreviations
        - Adding context from conversation
        - Normalizing language
        """
        if not conversation_context:
            # Simple case: no rewriting needed for standalone queries
            return query

        # Skip rewriting for very short or gibberish queries
        if len(query.strip()) < 5:
            return query

        # Check if query is mostly gibberish (no vowels or too many repeated chars)
        cleaned = query.lower().strip()
        vowels = sum(1 for c in cleaned if c in 'aeiouあいうえお')
        if len(cleaned) > 10 and vowels < len(cleaned) * 0.2:
            logger.info(f"⏭️ Skipping query rewrite for likely gibberish: '{query}'")
            return query

        try:
            if language.lower() in ["ja", "jp"]:
                rewrite_prompt = f"""前の会話の内容を考慮して、以下の質問を検索に適した形式に書き直してください。
完全な文脈を含めた、明確で具体的な質問にしてください。

会話履歴:
{conversation_context[:500]}

質問: {query}

書き直した質問:"""
            else:
                rewrite_prompt = f"""Given the conversation context, rewrite the following query to be more effective for search.
Make it clear, specific, and include full context.

Conversation history:
{conversation_context[:500]}

Query: {query}

Rewritten query:"""

            result = self.llm.invoke(rewrite_prompt)
            rewritten = result.content.strip()

            if rewritten and len(rewritten) > 10:
                logger.info(f"🔄 Query rewritten: '{query}' → '{rewritten}'")
                return rewritten

            return query

        except Exception as e:
            logger.warning(f"⚠️ Query rewriting failed: {e}")
            return query

    # ========================================================================
    # HYBRID SEARCH
    # ========================================================================

    def hybrid_search(
        self,
        query: str,
        top_k: int = 10,
        language: Optional[str] = None,
        use_semantic: bool = True
    ) -> List[SearchResult]:
        """
        Perform hybrid search combining:
        1. Vector similarity search
        2. Keyword/full-text search
        3. Semantic ranking (if available)

        Returns merged and deduplicated results.
        """
        start_time = time.time()

        try:
            # Generate query embedding
            query_vector = self.embeddings.embed_query(query)

            # Prepare vector query - MORE LENIENT
            vector_query = VectorizedQuery(
                vector=query_vector,
                k_nearest_neighbors=top_k * 2,  # Get more candidates
                fields="content_vector"
            )

            # Build search parameters
            search_params = {
                "search_text": query,
                "vector_queries": [vector_query],
                "select": ["intent_id", "answer", "questions", "language", "source", "title"],
                "top": top_k * 2,  # Get more results initially
            }

            # Add language filter if specified - but make it optional
            if language and language.lower() in ["ja", "jp", "en"]:
                lang_code = "ja" if language.lower() in ["ja", "jp"] else "en"
                # Don't filter too strictly - language mismatch is okay if content is relevant
                # search_params["filter"] = f"language eq '{lang_code}'"
                logger.info(f"🔍 Preferred language: {lang_code}")

            # Add semantic ranking if enabled
            if use_semantic:
                try:
                    search_params["query_type"] = "semantic"
                    search_params["semantic_configuration_name"] = "hr-semantic-config"
                    logger.info("🧠 Semantic ranking enabled")
                except Exception as e:
                    logger.warning(f"⚠️ Semantic search not available: {e}")

            # Execute search
            results = self.search_client.search(**search_params)

            # Parse results
            search_results = []
            for result in results:
                search_result = SearchResult(
                    intent_id=result.get("intent_id", ""),
                    answer=result.get("answer", ""),
                    questions=result.get("questions", []),
                    score=result.get("@search.score", 0.0),
                    rerank_score=result.get("@search.reranker_score"),  # Semantic score
                    language=result.get("language", "unknown"),
                    source=result.get("source", "")
                )
                search_results.append(search_result)

            # If we got results, prioritize by language but don't exclude
            if language and search_results:
                lang_code = "ja" if language.lower() in ["ja", "jp"] else "en"
                # Boost scores for matching language
                for result in search_results:
                    if result.language == lang_code:
                        result.score *= 1.2  # 20% boost for matching language

                # Re-sort by boosted scores
                search_results.sort(key=lambda r: r.score, reverse=True)

            elapsed_ms = int((time.time() - start_time) * 1000)
            logger.info(f"✅ Hybrid search completed: {len(search_results)} results in {elapsed_ms}ms")

            # Return top_k results after boosting
            return search_results[:top_k]

        except Exception as e:
            logger.error(f"❌ Hybrid search failed: {e}")
            return []

    # ========================================================================
    # RERANKING
    # ========================================================================

    def rerank_results(
        self,
        query: str,
        results: List[SearchResult],
        top_k: int = 5
    ) -> List[SearchResult]:
        """
        Rerank search results using LLM-based relevance scoring.

        For each result, asks LLM: "How relevant is this answer to the query?"
        Then sorts by relevance score.
        """
        if not results:
            return []

        logger.info(f"🔄 Reranking {len(results)} results...")

        try:
            scored_results = []

            for result in results[:10]:  # Only rerank top 10 for efficiency
                # Create relevance check prompt
                relevance_prompt = f"""Rate the relevance of this answer to the query on a scale of 0-10.
Consider:
- Does it directly answer the question?
- Is it factually aligned?
- Does it contain the right information?

Query: {query}

Answer: {result.answer[:500]}

Respond with ONLY a number from 0-10:"""

                try:
                    response = self.llm.invoke(relevance_prompt)
                    relevance_score = float(response.content.strip())

                    # Validate score
                    if 0 <= relevance_score <= 10:
                        result.rerank_score = relevance_score
                    else:
                        result.rerank_score = result.score * 10  # Fallback to search score

                except Exception as e:
                    logger.warning(f"⚠️ Reranking failed for result: {e}")
                    result.rerank_score = result.score * 10  # Fallback

                scored_results.append(result)

            # Sort by rerank score (descending)
            scored_results.sort(key=lambda r: r.rerank_score or 0, reverse=True)

            logger.info(f"✅ Reranking complete, returning top {top_k}")
            return scored_results[:top_k]

        except Exception as e:
            logger.error(f"❌ Reranking failed: {e}")
            return results[:top_k]

    # ========================================================================
    # ANSWER GENERATION
    # ========================================================================

    def generate_answer(
        self,
        query: str,
        search_results: List[SearchResult],
        conversation_context: Optional[str] = None,
        language: str = "en"
    ) -> Tuple[str, float]:
        """
        Generate final answer using LLM with retrieved context.

        Returns:
            (answer_text, confidence_score)
        """
        if not search_results:
            # Still try to provide a helpful response even without results
            no_info_msg = "申し訳ございませんが、その質問に関する具体的な情報が見つかりませんでした。HRサービスデスクにお問い合わせください。" if language.lower() in ["ja", "jp"] else "I apologize, but I couldn't find specific information about that. Please contact the HR Service Desk for assistance."
            return no_info_msg, 0.3

        try:
            # Build context from search results - use more results for better coverage
            context_parts = []
            for i, result in enumerate(search_results[:8], 1):
                context_parts.append(f"[Document {i}]\n{result.answer}\n")

            context = "\n".join(context_parts)

            # Language-specific prompts - MORE AGGRESSIVE
            if language.lower() in ["ja", "jp"]:
                system_prompt = """あなたは三菱ふそうトラック・バスの親切なHRアシスタントです。
提供された文書の情報を使用して、必ず質問に答えてください。

重要なルール:
1. 文書の情報から最も関連性の高い回答を提供してください
2. 完全に一致する情報がなくても、関連する情報があれば提供してください
3. 簡潔で明確な日本語で答えてください
4. リンクやURLがある場合は必ず保持してください
5. 「情報がありません」とは言わないでください。代わりに、利用可能な情報から最善の回答を提供してください

特別な対応:
6. 挨拶（「こんにちは」「おはよう」「元気ですか」など）:
   - 例: 「こんにちは」→「こんにちは！元気です。三菱ふそうのHRアシスタントです。人事関連のご質問がございましたら、お気軽にお尋ねください。」
   - 例: 「おはよう」→「おはようございます！三菱ふそうのHRアシスタントです。人事関連のご質問がございましたら、お気軽にお尋ねください。」
   - 例: 「元気？」→「はい、元気です！三菱ふそうのHRアシスタントです。人事関連のご質問がございましたら、お気軽にお尋ねください。」
   必ず同じトーンで挨拶を返してから自己紹介してください
7. HR以外のトピック（天気、料理、スポーツなど）には、「申し訳ございませんが、私は人事関連の質問にのみ対応できます。給与、福利厚生、休暇、勤務時間などのHRトピックについてお尋ねください。」と答えてください
8. 政治、宗教、論争的なトピックには、「申し訳ございませんが、そのトピックには対応できません。人事関連のご質問がございましたら、お答えいたします。」と答えてください
9. 侮辱や不適切な言葉には、「プロフェッショナルな対応を心がけております。人事関連のご質問がございましたら、丁寧にお答えいたします。」と答えてください
10. 意味不明な文字列やランダムな文字には、「申し訳ございませんが、質問の内容が理解できません。具体的な人事関連の質問をお願いします。」と答えてください"""

                user_prompt = f"""質問: {query}

参考文書:
{context}

上記の文書を参考に、質問に対して具体的で役立つ回答を提供してください:"""
            else:
                system_prompt = """You are a helpful HR assistant for Mitsubishi Fuso Truck and Bus Corporation.
Use the provided documents to answer the question confidently.

Important rules:
1. Always provide the most relevant answer from the documents
2. Even if there's no perfect match, provide related information that helps
3. Be concise and clear
4. Preserve any links or URLs in your response
5. Never say "I don't have information". Instead, provide the best available answer from the documents

Special handling:
6. For greetings (like "hello", "hi", "good morning", "how are you", "hello bro"):
   - Example: "hello bro how are you" → "Hello! I'm doing great, thanks for asking! I'm the Mitsubishi Fuso HR assistant. How can I help you with HR-related questions today?"
   - Example: "hi" → "Hi there! I'm the Mitsubishi Fuso HR assistant. How can I help you with HR-related questions today?"
   - Example: "good morning" → "Good morning! I'm the Mitsubishi Fuso HR assistant. How can I help you with HR-related questions today?"
   - Example: "how are you" → "I'm doing well, thank you! I'm the Mitsubishi Fuso HR assistant. How can I help you with HR-related questions today?"
   ALWAYS mirror their greeting warmly before introducing yourself
7. For off-topic questions (weather, cooking, sports, etc.), respond with: "I'm sorry, but I can only help with HR-related questions. Please ask about topics like salary, benefits, leave policies, working hours, or other HR matters."
8. For political, religious, or controversial topics, respond with: "I'm sorry, but I cannot discuss that topic. I'm here to help with HR-related questions."
9. For insults or inappropriate language, respond with: "I maintain a professional approach. If you have HR-related questions, I'll be happy to help you respectfully."
10. For gibberish, random characters, or nonsensical input, respond with: "I'm sorry, but I don't understand your question. Please provide a clear question about HR topics." """

                user_prompt = f"""Question: {query}

Reference Documents:
{context}

Based on the documents above, provide a specific and helpful answer to the question:"""

            # Add conversation context if available
            if conversation_context:
                user_prompt = f"Previous conversation:\n{conversation_context[:500]}\n\n{user_prompt}"

            # Generate answer
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ]

            response = self.llm.invoke(messages)
            answer = response.content.strip()

            # Calculate confidence based on search scores - MORE GENEROUS
            if search_results:
                # Use top result's score + average of top 3
                top_score = search_results[0].rerank_score or search_results[0].score
                avg_top3 = sum(r.rerank_score or r.score for r in search_results[:3]) / min(3, len(search_results))

                # Boost confidence significantly
                raw_confidence = (top_score * 0.6 + avg_top3 * 0.4) / 10
                confidence = min(0.95, max(0.65, raw_confidence))  # Minimum 0.65 confidence
            else:
                confidence = 0.5

            # Don't penalize for length - longer answers can be good
            if len(answer) > 50:
                confidence = min(0.95, confidence + 0.05)

            logger.info(f"✅ Answer generated (confidence: {confidence:.2f})")
            return answer, confidence

        except Exception as e:
            logger.error(f"❌ Answer generation failed: {e}")
            error_msg = "申し訳ございません。エラーが発生しました。もう一度お試しください。" if language.lower() in ["ja", "jp"] else "I apologize, but an error occurred. Please try again."
            return error_msg, 0.4

    # ========================================================================
    # MAIN RAG FLOW
    # ========================================================================

    def get_answer(
        self,
        query: str,
        conversation_context: Optional[str] = None,
        language: str = "en",
        top_k: int = 8,  # More results by default
        use_reranking: bool = False,  # Disable by default for speed
        use_query_rewriting: bool = False  # Disable by default, only useful with context
    ) -> RAGResponse:
        """
        Main RAG pipeline flow.

        Steps:
        1. Query rewriting (optional)
        2. Hybrid search (vector + keyword + semantic)
        3. Reranking (optional)
        4. Answer generation with LLM

        Args:
            query: User question
            conversation_context: Previous conversation history
            language: Response language ("en" or "ja")
            top_k: Number of documents to retrieve
            use_reranking: Enable LLM-based reranking
            use_query_rewriting: Enable query rewriting

        Returns:
            RAGResponse with answer and metadata
        """
        start_time = time.time()

        logger.info(f"🔍 RAG Query: '{query}' (lang: {language})")

        # Step 1: Query rewriting
        rewritten_query = query
        if use_query_rewriting and conversation_context:
            rewritten_query = self.rewrite_query(query, conversation_context, language)

        # Step 2: Hybrid search
        retrieval_start = time.time()
        search_results = self.hybrid_search(
            query=rewritten_query,
            top_k=top_k * 2,  # Get more results for reranking
            language=language,
            use_semantic=True
        )
        retrieval_time_ms = int((time.time() - retrieval_start) * 1000)

        # Step 3: Reranking
        if use_reranking and len(search_results) > top_k:
            search_results = self.rerank_results(rewritten_query, search_results, top_k)
        else:
            search_results = search_results[:top_k]

        # Step 4: Generate answer
        answer, confidence = self.generate_answer(
            query=query,
            search_results=search_results,
            conversation_context=conversation_context,
            language=language
        )

        # Calculate total time
        total_time_ms = int((time.time() - start_time) * 1000)

        # Build response
        response = RAGResponse(
            answer=answer,
            confidence_score=confidence,
            source="rag_v2",
            search_results=search_results,
            query_rewritten=rewritten_query if rewritten_query != query else None,
            generation_time_ms=total_time_ms,
            retrieval_time_ms=retrieval_time_ms
        )

        logger.info(f"✅ RAG complete in {total_time_ms}ms (confidence: {confidence:.2f})")

        return response


# ============================================================================
# CONVENIENCE FUNCTIONS
# ============================================================================

# Global pipeline instance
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
        # Get conversation context if session_id provided
        if session_id and not conversation_context:
            try:
                from .conversation_services import get_context_for_conversation
                conversation_context = get_context_for_conversation(
                    session_id, user_messages=2, bot_messages=2
                )
                # Enable query rewriting only for reasonable queries
                # cleaned = query.lower().strip()
                # vowels = sum(1 for c in cleaned if c in 'aeiouあいうえお')
                # is_gibberish = len(cleaned) > 10 and vowels < len(cleaned) * 0.2

                # if not is_gibberish and len(query.strip()) >= 5:
                #     use_query_rewriting = True
                use_query_rewriting = False
            except Exception as e:
                logger.warning(f"⚠️ Could not load conversation context: {e}")

        # Get pipeline and generate response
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

        # Return in legacy format
        return {
            "answer": response.answer,
            "confidenceScore": response.confidence_score,
            "source": response.source,
            "metadata": {
                "num_results": len(response.search_results),
                "query_rewritten": response.query_rewritten,
                "generation_time_ms": response.generation_time_ms,
                "retrieval_time_ms": response.retrieval_time_ms
            }
        }

    except Exception as e:
        logger.error(f"❌ RAG pipeline failed: {e}")
        error_msg = "申し訳ございません。エラーが発生しました。" if language.lower() in ["ja", "jp"] else "An error occurred while processing your request."
        return {
            "answer": error_msg,
            "confidenceScore": 0.0,
            "source": "error"
        }


